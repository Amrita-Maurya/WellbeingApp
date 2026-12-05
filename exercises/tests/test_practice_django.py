"""Django tests for the practice garden (view, template tag, queries, safety, privacy).

NOT EXECUTED by the author: Django and pytest-django were not installable in the build environment.
Run them with ``python -m pytest exercises/tests/test_practice_django.py`` and report any failure.
The pure rules are tested in test_practice.py (which was executed).
"""

import re
from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

import pytest

pytest.importorskip("django")

from django.apps import apps  # noqa: E402
from django.conf import settings  # noqa: E402
from django.db import connection  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402
from django.urls import resolve, reverse  # noqa: E402
from django.utils import timezone  # noqa: E402
from django.utils.html import escape  # noqa: E402

from accounts.models import ConsentRecord  # noqa: E402
from exercises import practice, services, views  # noqa: E402
from exercises.models import ExerciseSession  # noqa: E402
from exercises.templatetags.practice_tags import load_practice  # noqa: E402
from safety.models import SafetyEvent  # noqa: E402

pytestmark = pytest.mark.django_db

CARD = 'id="practice-heading"'              # appears only in the garden card
HIDDEN_MESSAGE = "There is nothing to show here right now."
FORBIDDEN_COLUMNS = ("payload", "mood_before", "mood_after", "helpful")


# --- helpers ---------------------------------------------------------------------------------

def make_user(django_user_model, name="gardener"):
    user = django_user_model.objects.create_user(username=name, password="a-long-unusual-passphrase-42",
                                                 is_adult_confirmed=True)
    ConsentRecord.objects.create(user=user, version=settings.CONSENT_VERSION, research_use=False)
    return user


def add_session(user, slug="grounding", when=None, **extra):
    session = ExerciseSession.objects.create(user=user, exercise_slug=slug, **extra)
    if when is not None:                                   # created_at is auto_now_add: set it afterwards
        ExerciseSession.objects.filter(pk=session.pk).update(created_at=when)
    return session


def days_ago(n):
    return timezone.now() - timedelta(days=n)


@pytest.fixture
def user(django_user_model):
    return make_user(django_user_model)


@pytest.fixture
def other_user(django_user_model):
    return make_user(django_user_model, "someone_else")


@pytest.fixture
def logged_in(client, user):
    client.force_login(user)
    return client


class _Exploding:
    @property
    def objects(self):
        raise RuntimeError("database is down")


# --- routing and access -------------------------------------------------------------------------

def test_practice_url_is_reserved_and_not_treated_as_an_exercise_slug():
    assert reverse("exercises:practice") == "/exercises/practice/"
    assert resolve("/exercises/practice/").func is views.practice


def test_practice_page_needs_login_and_only_allows_get(client, logged_in):
    anonymous = type(client)()
    assert anonymous.get(reverse("exercises:practice")).status_code == 302
    assert logged_in.post(reverse("exercises:practice")).status_code == 405


# --- what the pages show -----------------------------------------------------------------------------

def test_today_page_shows_the_garden_card_with_a_link(logged_in, user):
    add_session(user, when=days_ago(2))
    add_session(user, "paced-breathing", when=days_ago(1))
    html = logged_in.get(reverse("home")).content.decode()
    assert CARD in html and "Your garden has 2 plants." in html
    assert f'href="{reverse("exercises:practice")}"' in html
    assert '<svg class="garden" viewBox="0 0 240 130" aria-hidden="true"' in html   # decorative; the sentence carries the meaning


def test_a_new_user_sees_a_gentle_empty_garden(logged_in):
    html = logged_in.get(reverse("home")).content.decode()
    assert "Your garden is ready for its first plant." in html


def test_practice_page_shows_garden_week_total_and_earned_milestones(logged_in, user):
    for n in range(3):
        add_session(user, ["grounding", "paced-breathing", "sleep-wind-down"][n], when=days_ago(n + 20))
    html = logged_in.get(reverse("exercises:practice")).content.decode()
    assert "Your garden has 3 plants." in html
    assert escape(practice.week_text(0)) in html                       # no sessions this week: gentle line, no zero
    assert "First step" in html and "Tried 3 different exercises" in html and "Made time on 3 different days" in html
    assert "Made time on 7 different days" not in html and "A full garden" not in html


def test_done_page_shows_the_card_without_celebration(logged_in, user):
    add_session(user)
    html = logged_in.get(reverse("exercises:done")).content.decode()
    assert CARD in html
    assert not re.search(r"congratulations|achievement|you earned|unlocked|new badge|streak", html.lower())


# --- counting: distinct local days, monotonic ------------------------------------------------------------------

def test_several_sessions_on_one_day_are_one_practice_day(user):
    for _ in range(4):
        add_session(user, when=days_ago(3))
    assert load_practice(user).practice_days == 1


def test_sessions_either_side_of_local_midnight_are_two_days(user):
    assert settings.TIME_ZONE == "Asia/Kolkata"
    add_session(user, when=datetime(2026, 12, 6, 18, 29, tzinfo=dt_timezone.utc))     # 23:59 on 6 Dec in Kolkata
    add_session(user, when=datetime(2026, 12, 6, 18, 31, tzinfo=dt_timezone.utc))     # 00:01 on 7 Dec in Kolkata
    assert load_practice(user).practice_days == 2


def test_the_garden_only_grows_as_sessions_are_added(user):
    previous = None
    for n in range(30):
        add_session(user, when=days_ago(100 - n))
        current = load_practice(user)
        if previous is not None:
            kept = len(previous.plants)
            assert [(p.index, p.x, p.base_y, p.top_y) for p in current.plants[:kept]] == \
                   [(p.index, p.x, p.base_y, p.top_y) for p in previous.plants]      # same plants, same places
            assert {p.index for p in previous.plants if p.bloom} <= {p.index for p in current.plants if p.bloom}
            assert {b.id for b in current.badges} >= {b.id for b in previous.badges}
            assert current.practice_days >= previous.practice_days
        previous = current
    assert previous.stage == "full"


def test_a_long_gap_never_makes_the_garden_shrink(user):
    for n in range(5):
        add_session(user, when=days_ago(300 + n))
    s = load_practice(user)
    assert s.practice_days == 5 and len(s.plants) == 5 and s.this_week_days == 0
    assert s.week_text == "A new week. Whenever you're ready."


# --- user isolation ----------------------------------------------------------------------------------------------

def test_another_users_sessions_never_count(user, other_user):
    for n in range(5):
        add_session(other_user, when=days_ago(n + 1))
    assert load_practice(user).practice_days == 0
    add_session(user, when=days_ago(1))
    assert load_practice(user).practice_days == 1 and load_practice(other_user).practice_days == 5


def test_anonymous_visitors_get_nothing():
    from django.contrib.auth.models import AnonymousUser
    assert load_practice(AnonymousUser()) is None and load_practice(None) is None


# --- privacy: the database is asked for slug and date only -------------------------------------------------------------

def _session_queries(captured):
    return [q["sql"] for q in captured.captured_queries if "exercises_exercisesession" in q["sql"]]


def test_the_loader_reads_only_slug_and_created_at_for_the_users_own_rows(user):
    add_session(user, "thought-record", payload={"situation": "private words"}, mood_before=2, mood_after=4, helpful=5)
    with CaptureQueriesContext(connection) as captured:
        load_practice(user)
    sql = _session_queries(captured)
    assert len(sql) == 1
    assert '"exercise_slug"' in sql[0] and '"created_at"' in sql[0] and f'"user_id" = {user.pk}' in sql[0]
    assert not any(col in sql[0] for col in FORBIDDEN_COLUMNS)


def test_the_practice_page_never_selects_private_session_columns(logged_in, user):
    add_session(user, "behavioural-activation", payload={"planned_activity": "private words"}, mood_before=1)
    with CaptureQueriesContext(connection) as captured:
        html = logged_in.get(reverse("exercises:practice")).content.decode()
    assert "private words" not in html
    for sql in _session_queries(captured):
        assert not any(col in sql for col in FORBIDDEN_COLUMNS), sql


def test_no_models_migrations_or_stored_data_were_added():
    assert [m.__name__ for m in apps.get_app_config("exercises").get_models()] == ["ExerciseSession"]
    assert {f.name for f in ExerciseSession._meta.get_fields()} == {
        "id", "user", "exercise_slug", "mood_before", "mood_after", "helpful", "payload", "created_at"}


# --- safety: hidden for 24 h after a SafetyEvent and when anything fails; nothing else is hidden ---------------------------

def _event(user, hours_ago):
    event = SafetyEvent.objects.create(user=user, trigger_type="keyword")
    SafetyEvent.objects.filter(pk=event.pk).update(created_at=timezone.now() - timedelta(hours=hours_ago))


def test_garden_is_hidden_on_every_page_within_24_hours_of_a_safety_event(logged_in, user):
    add_session(user, when=days_ago(1))
    _event(user, hours_ago=3)
    assert load_practice(user) is None
    assert CARD not in logged_in.get(reverse("home")).content.decode()
    assert CARD not in logged_in.get(reverse("exercises:done")).content.decode()
    practice_page = logged_in.get(reverse("exercises:practice"))
    assert practice_page.status_code == 200 and HIDDEN_MESSAGE in practice_page.content.decode()
    assert "Milestones" not in practice_page.content.decode()


def test_garden_returns_after_24_hours(logged_in, user):
    add_session(user, when=days_ago(1))
    _event(user, hours_ago=25)
    assert CARD in logged_in.get(reverse("home")).content.decode()


def test_another_users_safety_event_does_not_hide_my_garden(user, other_user):
    add_session(user, when=days_ago(1))
    _event(other_user, hours_ago=1)
    assert load_practice(user) is not None


def test_exercises_and_crisis_support_stay_available_during_the_quiet_period(logged_in, user):
    add_session(user, when=days_ago(1))
    _event(user, hours_ago=1)
    index = logged_in.get(reverse("exercises:index"))
    assert index.status_code == 200
    for slug in ("paced-breathing", "grounding", "three-good-things", "sleep-wind-down"):
        assert logged_in.get(reverse("exercises:detail", args=[slug])).status_code == 200
        assert reverse("exercises:detail", args=[slug]) in index.content.decode()
    for page in (reverse("home"), reverse("exercises:practice"), reverse("exercises:index")):
        assert "Need help now?" in logged_in.get(page).content.decode()
    assert logged_in.get(reverse("safety:crisis")).status_code == 200


def test_fails_closed_when_the_safety_model_cannot_be_found(logged_in, user):
    add_session(user, when=days_ago(1))
    with patch.object(services, "_get_model", lambda app, name: None):
        assert load_practice(user) is None
        assert CARD not in logged_in.get(reverse("home")).content.decode()


def test_fails_closed_when_the_safety_lookup_raises(logged_in, user):
    add_session(user, when=days_ago(1))
    with patch.object(services, "_get_model", lambda app, name: _Exploding()):
        assert load_practice(user) is None
        page = logged_in.get(reverse("exercises:practice"))
    assert page.status_code == 200 and HIDDEN_MESSAGE in page.content.decode()


def test_a_failing_session_read_hides_the_card_instead_of_breaking_the_page(logged_in, user):
    add_session(user, when=days_ago(1))
    with patch("exercises.templatetags.practice_tags.practice.summarize", side_effect=RuntimeError("boom")):
        response = logged_in.get(reverse("home"))
    assert response.status_code == 200 and CARD not in response.content.decode()
