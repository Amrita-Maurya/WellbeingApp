from datetime import date, timedelta
from unittest.mock import patch

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from tracking import stats
from tracking.models import CheckIn

URL = reverse("tracking:check_in")
GOOD = {"mood": 3, "energy": 3, "stress": 2, "sleep_hours": "7.5", "tags": ["exam"], "note": ""}


def make(user, day, **kw):
    vals = dict(mood=3, energy=3, stress=3, sleep_hours=7)
    vals.update(kw)
    return CheckIn.objects.create(user=user, date=day, **vals)


# --- one entry per day -------------------------------------------------------
def test_db_rejects_second_entry_same_day(user):
    make(user, date(2026, 1, 1))
    with pytest.raises(IntegrityError), transaction.atomic():
        make(user, date(2026, 1, 1))


def test_second_submit_edits_todays_entry(client_in, user):
    client_in.post(URL, GOOD)
    client_in.post(URL, {**GOOD, "mood": 5})
    assert CheckIn.objects.filter(user=user).count() == 1
    assert CheckIn.objects.get(user=user).mood == 5


def test_form_prefilled_when_entry_exists(client_in, user):
    make(user, timezone.localdate(), mood=4)
    resp = client_in.get(URL)
    assert resp.context["editing"] is True
    assert resp.context["form"].initial["mood"] == 4


def test_requires_login(client):
    assert client.get(URL).status_code == 302


# --- crisis note not stored --------------------------------------------------
@patch("tracking.views.SAFETY_AVAILABLE", True)
@patch("tracking.views.handle_crisis")
@patch("tracking.views.is_crisis_text", return_value=True)
def test_crisis_note_not_stored(_chk, handle, client_in, user):
    from django.http import HttpResponse

    handle.return_value = HttpResponse("crisis")
    resp = client_in.post(URL, {**GOOD, "note": "SECRET-CRISIS-TEXT"})
    handle.assert_called_once()
    assert handle.call_args.args[1] == "keyword"
    assert resp.content == b"crisis"
    assert not CheckIn.objects.filter(note__contains="SECRET-CRISIS-TEXT").exists()


@patch("tracking.views.SAFETY_AVAILABLE", True)
@patch("tracking.views.handle_crisis")
@patch("tracking.views.is_crisis_text", return_value=True)
def test_crisis_note_does_not_overwrite_existing_note(_chk, handle, client_in, user):
    from django.http import HttpResponse

    handle.return_value = HttpResponse("crisis")
    make(user, timezone.localdate(), note="earlier fine note")
    client_in.post(URL, {**GOOD, "note": "SECRET-CRISIS-TEXT"})
    assert CheckIn.objects.get(user=user).note == "earlier fine note"


@patch("tracking.views.SAFETY_AVAILABLE", True)
@patch("tracking.views.is_crisis_text", return_value=False)
def test_normal_note_is_stored(_chk, client_in, user):
    client_in.post(URL, {**GOOD, "note": "busy day"})
    assert CheckIn.objects.get(user=user).note == "busy day"


@patch("tracking.views.SAFETY_AVAILABLE", False)
def test_note_dropped_when_safety_module_missing(client_in, user):
    client_in.post(URL, {**GOOD, "note": "unscreened"})
    assert CheckIn.objects.get(user=user).note == ""


def test_invalid_scale_rejected(client_in, user):
    resp = client_in.post(URL, {**GOOD, "mood": 9})
    assert resp.status_code == 200 and not CheckIn.objects.exists()


# --- streak ------------------------------------------------------------------
T = date(2026, 12, 2)


def d(n):
    return T - timedelta(days=n)


def test_streak_empty():
    assert stats.compute_streak([], T) == 0


def test_streak_includes_today():
    assert stats.compute_streak([d(0), d(1), d(2)], T) == 3


def test_streak_kept_if_only_yesterday_so_far():
    assert stats.compute_streak([d(1), d(2)], T) == 2


def test_streak_broken_by_gap():
    assert stats.compute_streak([d(0), d(1), d(3)], T) == 2


def test_streak_zero_if_last_entry_two_days_ago():
    assert stats.compute_streak([d(2), d(3)], T) == 0


# --- weekly averages ---------------------------------------------------------
def test_weekly_windows_and_averages(user):
    make(user, d(0), mood=4, stress=2)
    make(user, d(6), mood=2, stress=4)      # last day of this week window
    make(user, d(7), mood=5, stress=1)      # first day of last week window
    make(user, d(13), mood=3, stress=1)     # last day of last week window
    make(user, d(14), mood=1, stress=5)     # outside both
    this_week, last_week = stats.weekly_averages(user, T)
    assert this_week["mood"] == 3.0 and this_week["count"] == 2
    assert last_week["mood"] == 4.0 and last_week["count"] == 2


def test_weekly_empty_gives_none(user):
    this_week, _ = stats.weekly_averages(user, T)
    assert this_week["mood"] is None and this_week["count"] == 0


def test_summary_wording():
    mk = lambda mood, stress, n=3: {"mood": mood, "stress": stress, "count": n}
    assert "harder" in stats.week_summary(mk(2, 4), mk(4, 2))
    assert "lighter" in stats.week_summary(mk(4, 2), mk(2, 4))
    assert "much like" in stats.week_summary(mk(3, 3), mk(3, 3))
    assert "No check-ins" in stats.week_summary(mk(None, None, 0), mk(3, 3))


# --- dashboard ---------------------------------------------------------------
def test_dashboard_renders_with_no_data_and_no_other_apps(client_in):
    resp = client_in.get(reverse("tracking:dashboard"))
    assert resp.status_code == 200
    assert b"Suggested for you" not in resp.content


def test_chart_series_30_days_with_gaps(user):
    make(user, timezone.localdate(), mood=4)
    s = stats.chart_series(user, timezone.localdate())
    assert len(s["labels"]) == 30 and s["mood"][-1] == 4.0 and s["mood"][0] is None


def test_dashboard_shows_latest_assessment_total_when_model_exists(client_in, user):
    from research import sources

    if sources.source("assessment") is None:
        pytest.skip("assessments.Assessment not merged yet")
    sources.create_row("assessment", user, kind="PHQ9", score=12, when=timezone.now())
    resp = client_in.get(reverse("tracking:dashboard"))
    assert resp.context["assessments"]["PHQ-9"]["score"] == 12
