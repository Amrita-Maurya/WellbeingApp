"""A4: staff-only aggregates, small-group suppression, CSV de-identification, demo data.

Tests that need Person B's / C's models (assessments, exercise sessions, safety events)
skip themselves until those models exist with the field names in research/sources.py.
"""
import csv
import hashlib
import io
import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import ConsentRecord
from research import sources
from research.aggregates import MIN_GROUP, cell
from research.exports import safe_cell
from research.models import ResearchSubject
from tracking.models import CheckIn

User = get_user_model()
NOTE = "SECRET-FREE-TEXT-9921"
PASSWORD = "a-long-unusual-passphrase-42"
TODAY = timezone.localdate()


def need(*names):
    missing = [n for n in names if sources.source(n) is None]
    if missing:
        pytest.skip(f"{missing} not available yet (see research/sources.py)")


def person(name, research=True, staff=False, checkins=3):
    u = User.objects.create_user(name, password=PASSWORD, is_staff=staff, is_adult_confirmed=True)
    ConsentRecord.objects.create(user=u, version="v1", research_use=research)
    for i in range(checkins):
        CheckIn.objects.create(user=u, date=TODAY - timedelta(days=i), mood=3, energy=3, stress=3,
                               sleep_hours=7, tags=["exam"], note=NOTE)
    return u


def people(n, prefix="p", **kw):
    return [person(f"{prefix}{i}", **kw) for i in range(n)]


def at(day=0, hour=12):
    return timezone.make_aware(timezone.datetime.combine(TODAY - timedelta(days=day), timezone.datetime.min.time())) + timedelta(hours=hour)


@pytest.fixture
def staff(db):
    u = person("staffer", staff=True, research=False, checkins=0)
    c = Client()
    c.force_login(u)
    return c


def dash(client, **params):
    return client.get(reverse("research:dashboard"), params)


# --- access ------------------------------------------------------------------------
def test_staff_only(db):
    urls = [reverse("research:dashboard"), reverse("research:export"),
            reverse("research:export_csv", kwargs={"dataset": "checkins"})]
    for url in urls:
        assert Client().get(url).status_code == 302  # anonymous -> login
    normal = person("normal", staff=False)
    c = Client()
    c.force_login(normal)
    assert all(c.get(u).status_code == 403 for u in urls)


def test_staff_can_open_everything(staff):
    assert dash(staff).status_code == 200
    assert staff.get(reverse("research:export")).status_code == 200
    assert staff.get(reverse("research:export_csv", kwargs={"dataset": "checkins"})).status_code == 200
    assert staff.get(reverse("research:export_csv", kwargs={"dataset": "nope"})).status_code == 404


# --- small-group suppression ---------------------------------------------------------
def test_cell_suppresses_below_threshold():
    assert MIN_GROUP == 5
    c = cell(123.456, 4, digits=1)
    assert c == {"value": None, "n": None, "suppressed": True}
    assert cell(123.456, 5, digits=1)["value"] == 123.5
    assert cell(0, 0)["suppressed"] is False  # empty group: nothing to hide, nothing to show


def test_four_users_show_nothing_five_show_numbers(staff):
    people(4)
    ctx = dash(staff).context
    assert ctx["users"]["suppressed"] and ctx["users"]["value"] is None
    assert ctx["completion"]["overall"]["value"] is None
    assert all(d["users"]["value"] is None for d in ctx["daily_active"])
    person("p4")  # fifth person
    ctx = dash(staff).context
    assert ctx["users"]["value"] == 5
    today_row = [d for d in ctx["daily_active"] if d["date"] == TODAY][0]
    assert today_row["users"]["value"] == 5


def test_suppressed_values_never_reach_the_html(staff):
    people(4)
    html = dash(staff).content.decode()
    assert "&lt;5 users" in html
    assert "Users who opted in: <strong>4" not in html


def test_opted_out_users_are_not_counted(staff):
    people(5)
    people(3, prefix="out", research=False)
    assert dash(staff).context["users"]["value"] == 5


def test_latest_consent_record_decides(staff):
    people(5)
    changed = User.objects.get(username="p0")
    ConsentRecord.objects.create(user=changed, version="v2", research_use=False)
    assert dash(staff).context["users"]["suppressed"]  # only 4 left


def test_completion_rate_is_a_share_of_eligible_days(staff):
    users = people(5, checkins=0)
    for u in users:
        for i in range(28):
            CheckIn.objects.create(user=u, date=TODAY - timedelta(days=i), mood=3, energy=3, stress=3)
        User.objects.filter(pk=u.pk).update(date_joined=at(40))
    assert dash(staff).context["completion"]["overall"]["value"] == 100.0


@pytest.mark.parametrize("n_users,visible", [(4, False), (5, True)])
def test_exercise_groups_are_suppressed(staff, n_users, visible):
    need("session")
    from exercises.models import Exercise

    ex = Exercise.objects.create(title="Box breathing")
    for u in people(n_users):
        sources.create_row("session", u, exercise=ex, before=2, after=4, when=at(1))
    row = dash(staff).context["exercises"][0]
    assert row["label"] == "Box breathing"
    assert (row["sessions"]["value"] is not None) is visible
    assert (row["mood_before"]["value"] is not None) is visible
    if visible:
        assert (row["mood_before"]["value"], row["mood_after"]["value"], row["mood_delta"]) == (2.0, 4.0, 2.0)
    else:
        assert row["mood_delta"] is None


def test_mood_is_averaged_per_user_not_per_session(staff):
    need("session")
    from exercises.models import Exercise

    ex = Exercise.objects.create(title="Walk")
    users = people(5)
    for _ in range(10):  # one heavy user must not dominate
        sources.create_row("session", users[0], exercise=ex, before=1, after=1, when=at(1))
    for u in users[1:]:
        sources.create_row("session", u, exercise=ex, before=3, after=5, when=at(1))
    row = dash(staff).context["exercises"][0]
    assert row["mood_before"]["value"] == 2.6  # (1+3+3+3+3)/5, not session-weighted


@pytest.mark.parametrize("n_users,visible", [(4, False), (5, True)])
def test_assessment_first_vs_latest_suppressed(staff, n_users, visible):
    need("assessment")
    for u in people(n_users):
        sources.create_row("assessment", u, kind="PHQ9", score=15, when=at(20))
        sources.create_row("assessment", u, kind="PHQ9", score=9, when=at(1))
    phq = [a for a in dash(staff).context["assessments"] if a["label"] == "PHQ-9"][0]
    assert (phq["first"]["value"] is not None) is visible
    if visible:
        assert (phq["first"]["value"], phq["latest"]["value"]) == (15.0, 9.0)


def test_assessment_needs_two_time_points(staff):
    need("assessment")
    for u in people(5):
        sources.create_row("assessment", u, kind="GAD7", score=10, when=at(5))  # only one each
    gad = [a for a in dash(staff).context["assessments"] if a["label"] == "GAD-7"][0]
    assert gad["first"]["value"] is None


@pytest.mark.parametrize("n_users,visible", [(4, False), (5, True)])
def test_safety_events_per_day_and_type_suppressed(staff, n_users, visible):
    need("event")
    for u in people(n_users):
        sources.create_row("event", u, trigger="keyword", when=at(2))
    sources.create_row("event", User.objects.get(username="p0"), trigger="phq9_item9", when=at(2))
    safety = dash(staff).context["safety"]
    day = [d for d in safety["days"] if d["date"] == TODAY - timedelta(days=2)][0]
    by_type = dict(zip(safety["triggers"], day["cells"]))
    assert (by_type["keyword"]["value"] is not None) is visible
    assert by_type["phq9_item9"]["value"] is None  # a single user: always hidden


# --- never free text / individual rows ----------------------------------------------------
def test_no_free_text_anywhere(staff):
    people(6)
    pages = [dash(staff).content.decode(), staff.get(reverse("research:export")).content.decode()]
    for ds in ("checkins",):
        pages.append(staff.get(reverse("research:export_csv", kwargs={"dataset": ds})).content.decode())
    assert all(NOTE not in p for p in pages)


def test_no_usernames_in_dashboard(staff):
    people(6)
    html = dash(staff).content.decode()
    assert not re.search(r"\bp[0-5]\b", html)


# --- CSV de-identification -----------------------------------------------------------------
def csv_rows(client, ds="checkins", **params):
    resp = client.get(reverse("research:export_csv", kwargs={"dataset": ds}), params)
    assert resp.status_code == 200
    assert resp["Content-Disposition"].startswith("attachment;") and resp["Cache-Control"] == "no-store"
    return list(csv.DictReader(io.StringIO(resp.content.decode())))


def test_csv_columns_are_a_whitelist(staff):
    people(2)
    rows = csv_rows(staff)
    assert list(rows[0]) == ["participant", "is_simulated", "date", "mood", "energy", "stress",
                             "sleep_hours", "tags"]


def test_csv_replaces_user_with_random_hash(staff):
    users = people(3)
    resp = staff.get(reverse("research:export_csv", kwargs={"dataset": "checkins"}))
    body = resp.content.decode()
    rows = csv_rows(staff)
    codes = {r["participant"] for r in rows}
    assert len(codes) == 3 and all(re.fullmatch(r"[0-9a-f]{32}", c) for c in codes)
    for u in users:
        assert u.username not in body.replace("participant", "")
        for h in (hashlib.md5, hashlib.sha1, hashlib.sha256):
            for seed in (str(u.pk), u.username):
                assert h(seed.encode()).hexdigest()[:32] not in codes
        assert str(u.pk) not in codes
    assert NOTE not in body


def test_csv_codes_are_stable_between_downloads_and_tables(staff):
    people(3)
    first = {r["participant"] for r in csv_rows(staff)}
    assert first == {r["participant"] for r in csv_rows(staff)}
    assert ResearchSubject.objects.count() == 3


def test_csv_only_includes_opted_in_users(staff):
    people(3)
    people(2, prefix="out", research=False)
    assert len(csv_rows(staff)) == 9  # 3 users x 3 check-ins
    assert ResearchSubject.objects.count() == 3  # no code is even created for opted-out users


def test_deleting_a_user_deletes_the_link_to_exported_codes(staff):
    users = people(2)
    code = csv_rows(staff)[0]["participant"]
    owner = ResearchSubject.objects.get(pseudonym=code).user
    owner.delete()
    assert not ResearchSubject.objects.filter(pseudonym=code).exists()
    assert code not in {r["participant"] for r in csv_rows(staff)}


def test_csv_formula_injection_is_neutralised():
    for bad in ("=HYPERLINK(\"http://x\")", "+1+1", "-2", "@SUM(A1)"):
        assert safe_cell(bad).startswith("'")
    assert safe_cell("Box breathing") == "Box breathing" and safe_cell(5) == 5


def test_other_tables_use_same_code_and_dates_only(staff):
    need("session", "assessment", "event")
    from exercises.models import Exercise

    ex = Exercise.objects.create(title="=EVIL()")
    u = person("solo")
    sources.create_row("session", u, exercise=ex, before=2, after=3, when=at(1, 15))
    sources.create_row("assessment", u, kind="PHQ9", score=8, when=at(1, 15))
    sources.create_row("event", u, trigger="keyword", when=at(1, 15))
    code = csv_rows(staff)[0]["participant"]
    for ds in ("exercise_sessions", "assessments", "safety_events"):
        rows = csv_rows(staff, ds)
        assert {r["participant"] for r in rows} == {code}
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", rows[0]["date"])  # no time of day
    assert csv_rows(staff, "exercise_sessions")[0]["exercise"] == "'=EVIL()"
    assert "answers" not in csv_rows(staff, "assessments")[0]


# --- demo data ------------------------------------------------------------------------------
def seed():
    call_command("seed_demo_data", stdout=io.StringIO(), stderr=io.StringIO())


def snapshot():
    return sorted(
        (c.user.username, c.date, c.mood, c.energy, c.stress, str(c.sleep_hours), tuple(c.tags))
        for c in CheckIn.objects.select_related("user").filter(user__username__startswith="demo_")
    )


def test_seed_creates_30_clearly_simulated_users(db):
    seed()
    demo = User.objects.filter(research_subject__is_demo=True)
    assert demo.count() == 30
    assert all(u.username.startswith("demo_") for u in demo)
    assert all(not u.has_usable_password() for u in demo)  # nobody can log in as them
    assert ConsentRecord.objects.filter(user__in=demo, research_use=True).count() == 30
    assert CheckIn.objects.filter(user__in=demo).count() > 300
    assert not CheckIn.objects.filter(user__in=demo).exclude(note="").exists()  # no free text


def test_seed_is_deterministic_and_refuses_to_run_twice(db):
    seed()
    first = snapshot()
    with pytest.raises(Exception, match="already exists"):
        call_command("seed_demo_data", stdout=io.StringIO(), stderr=io.StringIO())
    call_command("remove_demo_data", stdout=io.StringIO())
    seed()
    assert snapshot() == first


def test_banner_shows_when_demo_users_included(staff):
    seed()
    html = dash(staff).content.decode()
    assert "DEMO DATA: SIMULATED, NOT REAL PARTICIPANTS" in html
    assert dash(staff).context["users"]["value"] == 30
    hidden = dash(staff, demo="0")
    assert "DEMO DATA: SIMULATED" not in hidden.content.decode()
    assert hidden.context["has_demo"] is False and hidden.context["users"]["value"] is None  # simulated users really excluded


def test_no_banner_without_demo_users(staff):
    people(6)
    assert "DEMO DATA" not in dash(staff).content.decode()


def test_csv_marks_simulated_rows_and_can_exclude_them(staff):
    seed()
    person("real")
    all_rows = csv_rows(staff)
    assert {r["is_simulated"] for r in all_rows} == {"True", "False"}
    assert {r["is_simulated"] for r in csv_rows(staff, demo="0")} == {"False"}


def test_remove_deletes_only_marked_demo_users(db):
    seed()
    lookalike = person("demo_real")  # a real person whose name starts with demo_
    call_command("remove_demo_data", stdout=io.StringIO())
    assert not User.objects.filter(research_subject__is_demo=True).exists()
    assert not CheckIn.objects.filter(user__username__regex=r"^demo_\d{3}$").exists()
    assert User.objects.filter(pk=lookalike.pk).exists()
    assert CheckIn.objects.filter(user=lookalike).count() == 3


def test_seed_fills_other_apps_when_available(db):
    need("session", "assessment", "event")
    from exercises.models import Exercise

    Exercise.objects.create(title="Breathing")
    seed()
    for name in ("session", "assessment", "event"):
        src = sources.source(name)
        assert src.model.objects.filter(**{f"{src.cfg['user']}__username__startswith": "demo_"}).exists()
