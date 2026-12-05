"""Tests for the practice garden's pure logic (exercises/practice.py) and its safety wrapper.

No Django and no database needed. Covers date boundaries, distinct-day counting, monotonicity,
badge thresholds, gentle wording, field access (privacy), template/model agreement, and the
fail-closed safety rule.
"""

import ast
import random
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from exercises import practice as pr
from exercises import services

IST = ZoneInfo("Asia/Kolkata")
APP = Path(pr.__file__).resolve().parent
D0 = date(2026, 12, 1)          # a Tuesday


def days(n, start=D0):
    """n different consecutive dates, one 'grounding' session each."""
    return [("grounding", start + timedelta(days=i)) for i in range(n)]


def summarize(rows, today=date(2026, 12, 31)):
    return pr.summarize(rows, today)


# --- distinct calendar days ----------------------------------------------------------------

def test_several_sessions_on_one_day_count_as_one_practice_day():
    s = summarize([("grounding", D0)] * 5)
    assert (s.total_sessions, s.practice_days) == (5, 1)


def test_different_exercises_on_the_same_day_are_still_one_day():
    s = summarize([("grounding", D0), ("paced-breathing", D0), ("thought-record", D0)])
    assert (s.practice_days, s.exercises_tried) == (1, 3)


def test_any_exercise_type_counts_toward_a_practice_day():
    slugs = ["paced-breathing", "grounding", "thought-record", "behavioural-activation", "three-good-things", "sleep-wind-down"]
    s = summarize([(slug, D0 + timedelta(days=i)) for i, slug in enumerate(slugs)])
    assert s.practice_days == 6


def test_no_sessions_gives_an_empty_garden():
    s = summarize([])
    assert (s.practice_days, s.total_sessions, s.stage, s.plants, s.badges) == (0, 0, "empty", (), ())


def test_rows_without_a_usable_date_are_ignored():
    s = summarize([("grounding", None), ("grounding", "not a date"), ("grounding", D0)])
    assert (s.total_sessions, s.practice_days) == (1, 1)


# --- local-day boundaries (timezone) ----------------------------------------------------------

def test_a_session_near_midnight_lands_on_the_local_day():
    just_before = datetime(2026, 12, 6, 18, 29, tzinfo=timezone.utc)   # 23:59 in Kolkata on 6 Dec
    just_after = datetime(2026, 12, 6, 18, 31, tzinfo=timezone.utc)    # 00:01 in Kolkata on 7 Dec
    assert pr.to_local_date(just_before, IST) == date(2026, 12, 6)
    assert pr.to_local_date(just_after, IST) == date(2026, 12, 7)
    assert just_before.date() == just_after.date()                     # same UTC day, different local days


def test_two_sessions_either_side_of_local_midnight_are_two_days():
    rows = [("grounding", pr.to_local_date(datetime(2026, 12, 6, h, m, tzinfo=timezone.utc), IST))
            for h, m in ((18, 29), (18, 31))]
    assert summarize(rows).practice_days == 2


def test_to_local_date_handles_naive_dates_and_junk():
    assert pr.to_local_date(datetime(2026, 12, 6, 23, 59), IST) == date(2026, 12, 6)
    assert pr.to_local_date(date(2026, 12, 6)) == date(2026, 12, 6)
    assert pr.to_local_date("2026-12-06") is None and pr.to_local_date(None) is None


# --- this-week boundaries (Monday to Sunday) -----------------------------------------------------

def test_week_starts_on_monday():
    assert pr.week_start(date(2026, 12, 7)) == date(2026, 12, 7)     # Monday
    assert pr.week_start(date(2026, 12, 13)) == date(2026, 12, 7)    # Sunday
    assert pr.week_start(date(2026, 12, 9)) == date(2026, 12, 7)     # Wednesday


def test_sunday_belongs_to_the_old_week_and_monday_to_the_new_one():
    rows = [("grounding", date(2026, 12, 6)), ("grounding", date(2026, 12, 7))]
    assert summarize(rows, today=date(2026, 12, 7)).this_week_days == 1      # Monday: only Monday
    assert summarize(rows, today=date(2026, 12, 6)).this_week_days == 1      # Sunday: that week
    assert summarize(rows, today=date(2026, 12, 8)).this_week_days == 1


def test_this_week_counts_distinct_days_only():
    rows = [("grounding", date(2026, 12, 7))] * 3 + [("paced-breathing", date(2026, 12, 9))]
    assert summarize(rows, today=date(2026, 12, 10)).this_week_days == 2


def test_a_future_dated_session_never_counts_toward_this_week():
    rows = [("grounding", date(2026, 12, 20))]
    s = summarize(rows, today=date(2026, 12, 9))
    assert s.this_week_days == 0 and s.practice_days == 1


def test_week_line_never_compares_and_never_shows_zero():
    assert pr.week_text(0) == "A new week. Whenever you're ready."
    assert pr.week_text(1) == "This week you made time for yourself on 1 day."
    assert pr.week_text(3) == "This week you made time for yourself on 3 days."


# --- thresholds: plants and blooms ----------------------------------------------------------------

@pytest.mark.parametrize("n", range(0, 31))
def test_plants_and_blooms_follow_the_12_and_24_day_thresholds(n):
    s = summarize(days(n))
    assert len(s.plants) == min(n, 12)
    assert sum(p.bloom for p in s.plants) == min(max(n - 12, 0), 12)


@pytest.mark.parametrize("case", [(0, "empty"), (1, "growing"), (11, "growing"), (12, "leafy"),
                                  (13, "blooming"), (23, "blooming"), (24, "full"), (25, "full"), (400, "full")])
def test_garden_stages(case):
    n, stage = case
    assert pr.garden_stage(n) == stage


def test_garden_is_full_and_stays_full_after_24_days():
    assert [p.bloom for p in summarize(days(24)).plants] == [True] * 12
    assert summarize(days(200)).plants == summarize(days(24)).plants


def test_second_row_appears_only_after_six_plants():
    assert [summarize(days(n)).show_second_row for n in (5, 6, 7)] == [False, False, True]


def test_garden_sentences():
    assert pr.garden_text(0) == "Your garden is ready for its first plant."
    assert pr.garden_text(1) == "Your garden has 1 plant."
    assert pr.garden_text(5) == "Your garden has 5 plants."
    assert pr.garden_text(15) == "Your garden has 12 plants, 3 in bloom."
    assert pr.garden_text(24) == "Your garden has 12 plants, all in bloom."


def test_garden_stays_inside_the_drawing_area():
    for p in pr.garden_plants(24):
        assert 0 < p.left_x and p.right_x < 240 and 0 < p.bloom_y - 5 and p.base_y + 6 <= 130
    assert len({(p.x, p.base_y) for p in pr.garden_plants(24)}) == 12      # no two plants overlap


# --- monotonic: the garden never shrinks, wilts or loses anything ----------------------------------

def _snapshot(s):
    return ([(p.index, p.x, p.base_y, p.top_y) for p in s.plants], {p.index for p in s.plants if p.bloom},
            {b.id for b in s.badges}, s.practice_days, s.total_sessions, s.exercises_tried)


def test_adding_a_session_never_removes_or_moves_anything():
    rng = random.Random(2026)
    slugs = ["paced-breathing", "grounding", "thought-record", "behavioural-activation", "three-good-things", "sleep-wind-down"]
    for _ in range(40):
        rows, before = [], _snapshot(summarize([]))
        for _step in range(40):
            rows.append((rng.choice(slugs), D0 + timedelta(days=rng.randrange(0, 60))))   # any date, any order
            after = _snapshot(summarize(rows))
            geometry_before, blooms_before, badges_before, *counts_before = before
            geometry_after, blooms_after, badges_after, *counts_after = after
            assert geometry_after[:len(geometry_before)] == geometry_before      # same plants, same places
            assert blooms_before <= blooms_after and badges_before <= badges_after
            assert all(a >= b for a, b in zip(counts_after, counts_before))
            before = after


def test_a_plant_looks_the_same_whatever_the_total():
    small, big = pr.garden_plants(5), pr.garden_plants(24)
    for a, b in zip(small, big):
        assert (a.x, a.base_y, a.top_y, a.leaf_y, a.bloom_y) == (b.x, b.base_y, b.top_y, b.leaf_y, b.bloom_y)


def test_a_quiet_week_never_changes_the_garden():
    rows = days(8, start=D0)
    assert summarize(rows, today=D0 + timedelta(days=9)).plants == summarize(rows, today=D0 + timedelta(days=300)).plants


# --- milestones -----------------------------------------------------------------------------------------

def ids(s):
    return [b.id for b in s.badges]


def test_the_five_milestones():
    assert [b[0] for b in pr._BADGES] == ["first-step", "three-exercises", "three-days", "seven-days", "full-garden"]
    assert [b[1] for b in pr._BADGES] == ["First step", "Tried 3 different exercises", "Made time on 3 different days",
                                          "Made time on 7 different days", "A full garden"]


def test_first_step_needs_one_session():
    assert ids(summarize([])) == [] and ids(summarize([("grounding", D0)])) == ["first-step"]


def test_three_different_exercises_threshold():
    two = summarize([("grounding", D0), ("paced-breathing", D0), ("grounding", D0)])
    three = summarize([("grounding", D0), ("paced-breathing", D0), ("sleep-wind-down", D0)])
    assert "three-exercises" not in ids(two) and "three-exercises" in ids(three)


def test_three_days_threshold():
    assert "three-days" not in ids(summarize(days(2))) and "three-days" in ids(summarize(days(3)))


def test_seven_days_threshold_and_it_does_not_need_a_run():
    spread = [("grounding", D0 + timedelta(days=3 * i)) for i in range(7)]       # every third day
    assert "seven-days" not in ids(summarize(days(6))) and "seven-days" in ids(summarize(days(7)))
    assert "seven-days" in ids(summarize(spread))


def test_full_garden_threshold():
    assert "full-garden" not in ids(summarize(days(23))) and "full-garden" in ids(summarize(days(24)))


def test_many_sessions_on_one_day_earn_no_day_milestones():
    s = summarize([("grounding", D0)] * 30)
    assert ids(s) == ["first-step"]


def test_milestones_come_with_plain_informational_text():
    for badge in summarize(days(24)).badges:
        assert badge.title and badge.detail.endswith(".")


# --- gentle wording --------------------------------------------------------------------------------------

def _all_copy():
    copy = [pr.garden_text(n) for n in range(0, 40)] + [pr.week_text(n) for n in range(0, 9)] + [pr.total_text(n) for n in range(0, 40)]
    copy += [t for _id, title, detail, _w, _n in pr._BADGES for t in (title, detail)]
    return copy


def test_copy_has_no_pressure_competition_or_comparison_words():
    banned = r"\b(streak|lost|lose|losing|miss|missed|behind|points?|levels?|scores?|ranks?|ranking|leaderboard|best|better|worse|beat|win|winner|unlock\w*|reward\w*|congratulations|achievement|keep it up|don't break|goal|target)\b"
    for text in _all_copy():
        assert not re.search(banned, text.lower()), text
        assert "!" not in text and "wilt" not in text.lower() and "die" not in text.lower()


def test_copy_never_compares_with_other_weeks_or_people():
    for text in _all_copy():
        assert not re.search(r"\b(last week|than|compared|other people|others|average)\b", text.lower()), text


# --- privacy: only exercise_slug and created_at are ever used ---------------------------------------------

FORBIDDEN = {"payload", "mood_before", "mood_after", "helpful", "note", "answers", "item9", "total", "band"}


def _code_names(path):
    """Identifiers, attributes and string literals of a module, excluding docstrings."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                  and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            names.add(n.id)
        elif isinstance(n, ast.Attribute):
            names.add(n.attr)
        elif isinstance(n, ast.arg):
            names.add(n.arg)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings:
            names.add(n.value)
    return names


@pytest.mark.parametrize("module", ["practice.py", "templatetags/practice_tags.py"])
def test_practice_code_never_mentions_private_session_fields(module):
    assert not (_code_names(APP / module) & FORBIDDEN)


def test_the_loader_selects_only_slug_and_created_at_of_the_users_own_rows():
    source = (APP / "templatetags" / "practice_tags.py").read_text(encoding="utf-8")
    chains = re.findall(r"ExerciseSession\.objects\.([^\n]+)", source)
    assert chains == ['filter(user=user).values_list("exercise_slug", "created_at")']   # the only query


# --- the templates only use attributes that exist ----------------------------------------------------------

def _template_attrs(name, variable):
    text = (APP / "templates" / "exercises" / name).read_text(encoding="utf-8")
    text = re.sub(r"{#.*?#}", "", text, flags=re.S)          # ignore template comments
    return set(re.findall(rf"(?<![/\w'\".]){variable}\.(\w+)", text))   # variables only, not file names


def test_garden_template_uses_only_real_plant_and_practice_fields():
    assert _template_attrs("_garden.html", "p") <= set(pr.Plant.__dataclass_fields__)
    for name in ("_garden.html", "_practice_card.html", "practice.html"):
        assert _template_attrs(name, "practice") <= set(pr.Practice.__dataclass_fields__), name
    assert _template_attrs("practice.html", "b") <= set(pr.Badge.__dataclass_fields__)


def test_garden_template_draws_everything_the_plants_provide():
    text = (APP / "templates" / "exercises" / "_garden.html").read_text(encoding="utf-8")
    for field in ("x", "base_y", "top_y", "leaf_y", "left_x", "right_x", "bloom_y", "bloom"):
        assert f"p.{field}" in text


# --- routes, no new storage -----------------------------------------------------------------------------------

def test_no_library_exercise_uses_a_reserved_route_name():
    assert {e["slug"] for e in services.list_exercises()}.isdisjoint({"done", "practice"})


def test_no_new_models_or_migrations_were_added_for_the_garden():
    migrations = sorted(p.name for p in (APP / "migrations").glob("0*.py"))
    assert migrations == ["0001_initial.py"]
    models = ast.parse((APP / "models.py").read_text(encoding="utf-8"))
    assert [c.name for c in models.body if isinstance(c, ast.ClassDef)] == ["ExerciseSession"]


# --- safety: the garden is hidden for 24 h after a SafetyEvent and when the lookup fails -----------------------------

NOW = datetime(2026, 12, 2, 10, 0)


class _QS:
    def __init__(self, rows): self.rows = list(rows)

    def filter(self, **kw):
        rows = self.rows
        for key, value in kw.items():
            name, _, op = key.partition("__")
            rows = [r for r in rows if (getattr(r, name) >= value if op == "gte" else getattr(r, name) == value)]
        return _QS(rows)

    def exists(self): return bool(self.rows)


class _Model:
    def __init__(self, rows=()): self.objects = _QS(rows)


class _Exploding:
    @property
    def objects(self): raise RuntimeError("database is down")


def _quiet(user, safety_model):
    with patch.object(services, "_get_model", lambda app, name: safety_model), patch.object(services, "_now", lambda: NOW):
        return services.safety_quiet_period(user)


def test_hidden_within_24_hours_of_a_safety_event():
    from types import SimpleNamespace as NS
    u = NS(name="u")
    assert _quiet(u, _Model([NS(user=u, created_at=NOW - timedelta(hours=23))])) is True


def test_shown_again_after_24_hours_and_with_no_events():
    from types import SimpleNamespace as NS
    u = NS(name="u")
    assert _quiet(u, _Model([NS(user=u, created_at=NOW - timedelta(hours=25))])) is False
    assert _quiet(u, _Model([])) is False


def test_another_users_safety_event_does_not_hide_my_garden():
    from types import SimpleNamespace as NS
    me, other = NS(name="me"), NS(name="other")
    assert _quiet(me, _Model([NS(user=other, created_at=NOW - timedelta(hours=1))])) is False


def test_fails_closed_if_the_safety_model_is_missing():
    from types import SimpleNamespace as NS
    assert _quiet(NS(name="u"), None) is True


def test_fails_closed_if_the_safety_lookup_errors():
    from types import SimpleNamespace as NS
    assert _quiet(NS(name="u"), _Exploding()) is True


# --- the quiet-period logic is confined to the garden: nothing else is hidden ---------------------------------------

def _functions_using(path, names):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    used = {}
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        hit = {x.id for x in ast.walk(fn) if isinstance(x, ast.Name)} | {x.attr for x in ast.walk(fn) if isinstance(x, ast.Attribute)}
        if hit & names:
            used[fn.name] = hit & names
    return used


def test_only_the_practice_view_uses_the_garden_or_the_quiet_period_logic():
    """Exercises page, exercise pages, done page logic and crisis support never depend on it."""
    users = _functions_using(APP / "views.py", {"load_practice", "safety_quiet_period"})
    assert set(users) == {"practice"}


def test_the_exercise_listing_and_home_tags_do_not_touch_the_garden():
    for module in ("exercise_tags.py", "home_tags.py"):
        text = (APP / "templatetags" / module).read_text(encoding="utf-8")
        assert "practice" not in text and "safety_quiet_period" not in text, module


def test_the_garden_is_only_added_to_the_today_and_done_pages():
    root = APP.parent
    uses = sorted(str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*.html")
                  if "practice_card" in p.read_text(encoding="utf-8") and p.name != "_practice_card.html")
    assert uses == ["exercises/templates/exercises/done.html", "templates/home.html"]
    assert "practice" not in (root / "templates" / "base.html").read_text(encoding="utf-8").lower()   # crisis link/nav untouched
