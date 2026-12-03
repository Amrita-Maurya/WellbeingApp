"""Integration checks across the three apps (accounts/research by Amrita, safety by Harshita).

These need the full project, so they live apart from the pure exercises tests.
"""
import csv
import io
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.export import build_export
from accounts.models import ConsentRecord
from exercises.models import ExerciseSession
from research import sources
from research.exports import build_csv

pytestmark = pytest.mark.django_db

User = get_user_model()
SECRET = "PRIVATE-REFLECTION-TEXT-7731"
REFLECTION_PAYLOAD = {"situation": SECRET, "thought": SECRET, "planned_activity": SECRET}


def _opted_in_user(name):
    user = User.objects.create_user(name, password="a-long-unusual-passphrase-42", is_adult_confirmed=True)
    ConsentRecord.objects.create(user=user, version="v1", research_use=True)
    return user


def _make_sessions(n_users=5):
    users = [_opted_in_user(f"ex_user_{i}") for i in range(n_users)]
    for user in users:
        for slug in ("thought-record", "behavioural-activation"):
            ExerciseSession.objects.create(
                user=user, exercise_slug=slug, mood_before=2, mood_after=4, helpful=4,
                payload=dict(REFLECTION_PAYLOAD),
            )
    return users


def test_research_source_contract_matches_exercise_session():
    """research/sources.py finds ExerciseSession and every field it reads."""
    assert sources.source("session") is not None
    assert sources.problems(("session",)) == []


def test_research_csv_never_contains_reflection_text():
    _make_sessions()
    text = build_csv("exercise_sessions")
    assert SECRET not in text
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["participant", "is_simulated", "date", "exercise", "mood_before", "mood_after"]
    assert len(rows) == 1 + 10  # header + 5 users x 2 sessions
    assert "Thought record" in {r[3] for r in rows[1:]}  # labels come from the exercise library


def test_research_dashboard_never_contains_reflection_text():
    _make_sessions()
    staff = User.objects.create_user("staffer", password="a-long-unusual-passphrase-42",
                                     is_staff=True, is_adult_confirmed=True)
    ConsentRecord.objects.create(user=staff, version="v1", research_use=False)
    client = Client()
    client.force_login(staff)
    response = client.get(reverse("research:dashboard"))
    assert response.status_code == 200
    assert SECRET not in response.content.decode()
    for name in ("exercise_sessions", "checkins"):
        csv_response = client.get(reverse("research:export_csv", kwargs={"dataset": name}))
        assert csv_response.status_code == 200
        assert SECRET not in csv_response.content.decode()


def test_personal_export_includes_own_sessions_only():
    mine, other = _opted_in_user("me"), _opted_in_user("someone_else")
    ExerciseSession.objects.create(user=mine, exercise_slug="thought-record", payload={"situation": SECRET})
    ExerciseSession.objects.create(user=other, exercise_slug="grounding", payload={"finished": True})
    data = build_export(mine)
    sessions = data["exercises.exercisesession"]
    assert len(sessions) == 1
    assert sessions[0]["exercise_slug"] == "thought-record"
    assert sessions[0]["payload"]["situation"] == SECRET
    assert "grounding" not in str(data)


def test_deleting_a_user_deletes_their_sessions():
    user = _opted_in_user("leaving")
    ExerciseSession.objects.create(user=user, exercise_slug="grounding", payload={})
    user.delete()
    assert ExerciseSession.objects.count() == 0


def test_dashboard_suggestions_use_the_real_recommender():
    from tracking.integrations import suggested_exercises
    from tracking.models import CheckIn

    user = _opted_in_user("checker")
    CheckIn.objects.create(user=user, date=timezone.localdate(), mood=2, energy=2, stress=5,
                           sleep_hours=6, tags=[], note="")
    cards = suggested_exercises(user)
    assert 1 <= len(cards) <= 3
    assert all(card["title"] and card["reason"] for card in cards)


def test_recommender_stays_empty_after_a_recent_safety_event():
    from exercises.services import recommend
    from safety.models import SafetyEvent
    from tracking.models import CheckIn

    user = _opted_in_user("recent_event")
    CheckIn.objects.create(user=user, date=timezone.localdate(), mood=2, energy=2, stress=5,
                           sleep_hours=6, tags=[], note="")
    SafetyEvent.objects.create(user=user, trigger_type="keyword")
    assert recommend(user) == []


def test_all_six_slugs_open_for_a_consented_user(client):
    from exercises.services import list_exercises

    user = _opted_in_user("slugs")
    client.force_login(user)
    slugs = [e["slug"] for e in list_exercises()]
    assert len(slugs) == 6
    for slug in slugs:
        response = client.get(reverse("exercises:detail", args=[slug]))
        assert response.status_code == 200, slug
        assert "Need help now?" in response.content.decode()
