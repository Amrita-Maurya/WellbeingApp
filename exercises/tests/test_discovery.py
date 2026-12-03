"""Exercise discovery and the shared navigation: nav links, library page, Today dashboard.

Uses the real project (consent middleware, base.html, tracking and safety apps).
"""
import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from accounts.models import ConsentRecord
from exercises.models import ExerciseSession
from exercises.services import list_exercises, recommend
from tracking.models import CheckIn

pytestmark = pytest.mark.django_db
User = get_user_model()
SECRET = "PRIVATE-REFLECTION-TEXT-5520"


@pytest.fixture
def user():
    u = User.objects.create_user("browser", password="a-long-unusual-passphrase-42", is_adult_confirmed=True)
    ConsentRecord.objects.create(user=u, version="v1", research_use=False)
    return u


@pytest.fixture
def auth_client(client, user):
    client.force_login(user)
    return client


def _checkin(user, days_ago=0, stress=5):
    return CheckIn.objects.create(
        user=user, date=timezone.localdate() - timedelta(days=days_ago),
        mood=2, energy=2, stress=stress, sleep_hours=6, tags=[], note="",
    )


def _nav_hrefs(html):
    nav = re.search(r'<nav class="site-nav".*?</nav>', html, re.S).group(0)
    return re.findall(r'<a href="([^"]+)"', nav)


# --- routing and navigation -------------------------------------------------------------

def test_index_url_name_and_login_required(client):
    assert reverse("exercises:index") == "/exercises/"
    response = client.get(reverse("exercises:index"))
    assert response.status_code == 302 and "login" in response["Location"]


def test_nav_has_exercises_between_check_in_and_progress(auth_client):
    html = auth_client.get(reverse("home")).content.decode()
    hrefs = _nav_hrefs(html)
    assert reverse("exercises:index") in hrefs
    assert hrefs.index(reverse("tracking:check_in")) < hrefs.index(reverse("exercises:index")) \
        < hrefs.index(reverse("tracking:dashboard"))


@pytest.mark.parametrize("url_name", ["home", "exercises:index", "tracking:check_in", "tracking:dashboard", "accounts:data"])
def test_exercises_link_is_in_the_nav_on_every_signed_in_page(auth_client, url_name):
    html = auth_client.get(reverse(url_name)).content.decode()
    assert reverse("exercises:index") in _nav_hrefs(html)
    assert "Need help now?" in html and "This is a self-help tool, not a substitute for professional care." in html


def test_every_nav_link_works(auth_client):
    html = auth_client.get(reverse("home")).content.decode()
    for href in _nav_hrefs(html):
        assert auth_client.get(href).status_code == 200, href


def test_current_page_is_marked_in_the_nav(auth_client):
    html = auth_client.get(reverse("exercises:index")).content.decode()
    assert re.search(r'href="/exercises/" aria-current="page">Exercises</a>', html)
    detail = auth_client.get(reverse("exercises:detail", args=["grounding"])).content.decode()
    assert re.search(r'href="/exercises/" aria-current="page">Exercises</a>', detail)


def test_signed_out_home_has_no_exercise_sections_or_nav_link(client):
    html = client.get(reverse("home")).content.decode()
    assert "Recommended for you" not in html
    assert reverse("exercises:index") not in html


def test_crisis_page_is_prominent_and_public(client):
    html = client.get(reverse("safety:crisis")).content.decode()
    assert 'href="tel:112"' in html and "14416" in html and "Need help now?" in html


# --- library page ------------------------------------------------------------------------

def test_library_page_lists_all_six_with_correct_links(auth_client):
    html = auth_client.get(reverse("exercises:index")).content.decode()
    exercises = list_exercises()
    assert len(exercises) == 6
    for ex in exercises:
        assert escape(ex["title"]) in html
        assert escape(ex["purpose"]) in html
        assert f'href="{reverse("exercises:detail", args=[ex["slug"]])}"' in html
        assert f"About {ex['duration_minutes']} min" in html
    assert html.count("Start exercise") >= 6


def test_suggested_label_only_on_recommended_exercises(auth_client, user):
    html = auth_client.get(reverse("exercises:index")).content.decode()
    assert "Suggested for you" not in html            # no check-in: nothing is suggested

    _checkin(user, stress=5)
    expected = recommend(user)
    assert 1 <= len(expected) <= 2
    html = auth_client.get(reverse("exercises:index")).content.decode()
    assert html.count("Suggested for you") == len(expected)
    assert html.count('class="exc-card') == 6


def test_pages_do_not_show_internal_library_fields(auth_client):
    pages = [auth_client.get(reverse("exercises:index")), auth_client.get(reverse("home"))]
    for response in pages:
        html = response.content.decode()
        for ex in list_exercises():
            assert escape(ex["evidence_note"]) not in html
        assert "evidence" not in html.lower()


def test_library_failure_shows_message_not_a_broken_page(auth_client):
    with patch("exercises.templatetags.exercise_tags.services.list_exercises", side_effect=ValueError("bad")):
        response = auth_client.get(reverse("exercises:index"))
        assert response.status_code == 200
        assert "can't be shown right now" in response.content.decode()
        assert auth_client.get(reverse("home")).status_code == 200


def test_every_card_opens_its_exercise(auth_client):
    for ex in list_exercises():
        assert auth_client.get(reverse("exercises:detail", args=[ex["slug"]])).status_code == 200


# --- Today dashboard ---------------------------------------------------------------------

def test_home_without_checkin_encourages_one_and_links_to_the_library(auth_client):
    html = auth_client.get(reverse("home")).content.decode()
    assert "How are you today?" in html
    assert "Recommended for you" in html and "Complete a check-in" in html
    assert f'href="{reverse("exercises:index")}"' in html


def test_home_shows_checked_in_state(auth_client, user):
    _checkin(user, stress=2)
    html = auth_client.get(reverse("home")).content.decode()
    assert "You've checked in today" in html


def test_home_shows_real_recommender_results(auth_client, user):
    _checkin(user, stress=5)
    expected = recommend(user)
    assert 1 <= len(expected) <= 2
    html = auth_client.get(reverse("home")).content.decode()
    assert "Complete a check-in" not in html
    for item in expected:
        assert escape(item["reason"]) in html
        assert f'href="{reverse("exercises:detail", args=[item["slug"]])}"' in html


def test_home_shows_at_most_two_recommendations(auth_client):
    many = [{"slug": s, "title": f"T{i}", "reason": f"reason number {i}"}
            for i, s in enumerate(["paced-breathing", "grounding", "thought-record"])]
    with patch("exercises.templatetags.exercise_tags.services.recommend", return_value=many):
        html = auth_client.get(reverse("home")).content.decode()
    assert "reason number 0" in html and "reason number 1" in html
    assert "reason number 2" not in html


def test_home_empty_recommendations_with_old_checkin_shows_friendly_message(auth_client, user):
    _checkin(user, days_ago=10)
    assert recommend(user) == []
    response = auth_client.get(reverse("home"))
    html = response.content.decode()
    assert response.status_code == 200
    assert "no suggestions for you right now" in html
    assert "Explore exercises" in html


def test_recommender_failure_does_not_break_home(auth_client):
    with patch("exercises.templatetags.exercise_tags.services.recommend", side_effect=RuntimeError("boom")):
        response = auth_client.get(reverse("home"))
    assert response.status_code == 200
    assert "Recommended for you" in response.content.decode()


def test_recent_activity_shows_titles_and_dates_but_never_exercise_text(auth_client, user):
    ExerciseSession.objects.create(user=user, exercise_slug="thought-record", payload={"situation": SECRET})
    html = auth_client.get(reverse("home")).content.decode()
    assert "Recent activity" in html and "Thought record" in html
    assert SECRET not in html


def test_home_has_a_visible_but_gentle_reminder_with_crisis_link(auth_client):
    html = auth_client.get(reverse("home")).content.decode()
    assert 'class="reminder"' in html
    assert html.count(f'href="{reverse("safety:crisis")}"') >= 2
