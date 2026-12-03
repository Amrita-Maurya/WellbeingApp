"""Tests for the rule-based recommender (Task C3).

No Django and no database are needed:
* the pure logic is tested with plain mock check-ins and sessions;
* the data-gathering code is tested with a tiny fake "model" that mimics the
  few queryset methods we use (filter, order_by, slicing, exists).
"""

import inspect
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from exercises import services
from exercises.services import recommend_from_data

NOW = datetime(2026, 12, 2, 10, 0)
TODAY = NOW.date()


# --- mock objects ----------------------------------------------------------

@dataclass
class FakeCheckIn:
    date: date
    mood: int = 3
    energy: int = 3
    stress: int = 3
    sleep_hours: float | None = 7.0
    tags: list = field(default_factory=list)
    note: str = ""
    user: object = None


@dataclass
class FakeSession:
    exercise_slug: str
    created_at: datetime
    helpful: int | None = None
    user: object = None


def ci(days_ago=0, **kwargs):
    """A neutral check-in (nothing triggers a rule) with the given overrides."""
    return FakeCheckIn(date=TODAY - timedelta(days=days_ago), **kwargs)


def done(slug, days_ago, helpful=None):
    """An exercise session done ``days_ago`` days ago."""
    return FakeSession(slug, NOW - timedelta(days=days_ago), helpful)


def slugs(result):
    return [r["slug"] for r in result]


def run(checkins, sessions=(), safety=False):
    return recommend_from_data(list(checkins), list(sessions), TODAY, safety)


# --- one test per rule -----------------------------------------------------

def test_rule_short_sleep_hours_suggests_sleep_wind_down():
    assert slugs(run([ci(sleep_hours=4.5)])) == ["sleep-wind-down"]


def test_rule_short_sleep_boundary_five_hours_does_not_trigger():
    assert slugs(run([ci(sleep_hours=5)])) == ["three-good-things"]


def test_rule_missing_sleep_hours_does_not_trigger():
    assert slugs(run([ci(sleep_hours=None)])) == ["three-good-things"]


def test_rule_sleep_tag_suggests_sleep_wind_down():
    assert slugs(run([ci(tags=["sleep"])])) == ["sleep-wind-down"]


def test_rule_high_stress_suggests_breathing_then_grounding():
    assert slugs(run([ci(stress=4)])) == ["paced-breathing", "grounding"]
    assert slugs(run([ci(stress=5)])) == ["paced-breathing", "grounding"]


def test_rule_stress_three_does_not_trigger():
    assert slugs(run([ci(stress=3)])) == ["three-good-things"]


def test_rule_low_mood_and_low_energy_suggests_behavioural_activation():
    assert slugs(run([ci(mood=2, energy=2)])) == ["behavioural-activation"]
    assert slugs(run([ci(mood=1, energy=1)])) == ["behavioural-activation"]


def test_rule_low_mood_alone_or_low_energy_alone_does_not_trigger_activation():
    assert "behavioural-activation" not in slugs(run([ci(mood=2, energy=3)]))
    assert "behavioural-activation" not in slugs(run([ci(mood=3, energy=2)]))


def test_no_checkin_tag_triggers_the_thought_record():
    """The negative-thought tag rule was dropped; only the 3-day run applies."""
    for tag in ["exam", "family", "lonely", "sleep", "work", "health", "other"]:
        assert "thought-record" not in slugs(run([ci(mood=2, energy=3, tags=[tag])]))
    assert not hasattr(services, "NEGATIVE_THOUGHT_TAGS")


def test_rule_low_mood_three_days_running_suggests_thought_record():
    checkins = [ci(0, mood=2), ci(1, mood=1), ci(2, mood=2)]
    assert slugs(run(checkins)) == ["thought-record"]


def test_rule_low_mood_run_needs_three_consecutive_days():
    two_days = [ci(0, mood=2), ci(1, mood=2)]
    gap = [ci(0, mood=2), ci(2, mood=2), ci(3, mood=2)]  # missing yesterday
    broken = [ci(0, mood=2), ci(1, mood=3), ci(2, mood=2)]
    for checkins in (two_days, gap, broken):
        assert "thought-record" not in slugs(run(checkins))


def test_rule_low_mood_run_does_not_read_the_note():
    checkins = [ci(0, mood=2, note=""), ci(1, mood=2, note="long note"), ci(2, mood=2, note="x")]
    assert slugs(run(checkins)) == ["thought-record"]


def test_rule_fallback_three_good_things_when_nothing_else_applies():
    assert slugs(run([ci()])) == ["three-good-things"]


def test_fallback_not_added_when_another_rule_applies():
    assert "three-good-things" not in slugs(run([ci(stress=4)]))


def test_only_the_latest_checkin_sets_the_situation():
    old_stressed = ci(3, stress=5)
    latest_calm = ci(0)
    assert slugs(run([old_stressed, latest_calm])) == ["three-good-things"]
    # order of the list must not matter
    assert slugs(run([latest_calm, old_stressed])) == ["three-good-things"]


# --- constraints -----------------------------------------------------------

def test_never_more_than_two_suggestions():
    everything = ci(sleep_hours=3, stress=5, mood=1, energy=1)
    result = run([everything])
    assert len(result) == 2
    assert slugs(result) == ["sleep-wind-down", "paced-breathing"]  # table order


def test_no_checkin_means_no_suggestions():
    assert run([]) == []
    assert recommend_from_data(None, None, TODAY, False) == []


# --- freshness cutoff (48 hours, in calendar days) ---------------------------

def test_checkin_dated_today_or_yesterday_is_fresh():
    assert slugs(run([ci(0, stress=4)])) == ["paced-breathing", "grounding"]
    assert slugs(run([ci(1, stress=4)])) == ["paced-breathing", "grounding"]


def test_checkin_dated_two_or_more_days_ago_is_stale():
    assert run([ci(2, stress=5)]) == []
    assert run([ci(7, stress=5)]) == []


def test_stale_latest_checkin_gives_nothing_even_with_a_low_mood_history():
    checkins = [ci(2, mood=2), ci(3, mood=2), ci(4, mood=2)]
    assert run(checkins) == []


def test_only_the_latest_checkin_counts_for_freshness():
    assert slugs(run([ci(0), ci(5, stress=5)])) == ["three-good-things"]


def test_future_dated_checkin_is_not_treated_as_stale():
    # e.g. a timezone mismatch between the server and the check-in date
    assert slugs(run([ci(-1, stress=4)])) == ["paced-breathing", "grounding"]


def test_recent_safety_event_means_no_suggestions():
    assert run([ci(stress=5)], safety=True) == []


def test_exercise_done_yesterday_and_day_before_is_skipped():
    sessions = [done("paced-breathing", 1), done("paced-breathing", 2)]
    assert slugs(run([ci(stress=4)], sessions)) == ["grounding"]


def test_exercise_done_only_yesterday_is_still_suggested():
    assert slugs(run([ci(stress=4)], [done("paced-breathing", 1)])) == ["paced-breathing", "grounding"]


def test_exercise_done_only_day_before_is_still_suggested():
    assert slugs(run([ci(stress=4)], [done("paced-breathing", 2)])) == ["paced-breathing", "grounding"]


def test_exercise_done_today_and_yesterday_is_still_suggested():
    sessions = [done("paced-breathing", 0), done("paced-breathing", 1)]
    assert "paced-breathing" in slugs(run([ci(stress=4)], sessions))


def test_repeat_rule_is_per_exercise():
    sessions = [done("grounding", 1), done("grounding", 2)]
    assert slugs(run([ci(stress=4)], sessions)) == ["paced-breathing"]


def test_all_candidates_repeated_gives_empty_list():
    sessions = [done("three-good-things", 1), done("three-good-things", 2)]
    assert run([ci()], sessions) == []


def test_helpful_rated_exercise_comes_first():
    result = run([ci(stress=4)], [done("grounding", 5, helpful=5)])
    assert slugs(result) == ["grounding", "paced-breathing"]


def test_helpful_exactly_four_counts_and_three_does_not():
    assert slugs(run([ci(stress=4)], [done("grounding", 5, helpful=4)]))[0] == "grounding"
    assert slugs(run([ci(stress=4)], [done("grounding", 5, helpful=3)]))[0] == "paced-breathing"
    assert slugs(run([ci(stress=4)], [done("grounding", 5, helpful=None)]))[0] == "paced-breathing"


def test_helpful_preference_can_win_a_place_when_more_than_two_candidates():
    # sleep + stress -> three candidates; liked grounding should make the cut.
    checkin = ci(sleep_hours=3, stress=5)
    result = run([checkin], [done("grounding", 5, helpful=5)])
    assert slugs(result) == ["grounding", "sleep-wind-down"]


def test_helpful_preference_does_not_add_exercises_no_rule_picked():
    result = run([ci(stress=4)], [done("three-good-things", 5, helpful=5)])
    assert "three-good-things" not in slugs(result)


def test_unknown_slug_in_rules_is_skipped_not_crashing():
    bad_rules = (("high_stress", (("no-such-exercise", "reason"),)),)
    with patch.object(services, "RULES", bad_rules):
        assert run([ci(stress=5)]) == []


# --- shape and content of results -------------------------------------------

def test_result_shape_and_titles_come_from_the_library():
    for item in run([ci(stress=4)]):
        assert set(item) == {"slug", "title", "reason"}
        assert item["title"] == services.get_exercise(item["slug"])["title"]


def test_every_rule_references_real_library_slugs_and_situation_flags():
    library_slugs = {e["slug"] for e in services.list_exercises()}
    flags = set(services.Situation.__dataclass_fields__)
    for flag, suggestions in services.RULES:
        assert flag in flags
        for slug, _reason in suggestions:
            assert slug in library_slugs
    for slug, _reason in services.FALLBACK:
        assert slug in library_slugs


def test_every_reason_is_one_gentle_line():
    reasons = [r for _f, s in services.RULES for _slug, r in s]
    reasons += [r for _slug, r in services.FALLBACK]
    for reason in reasons:
        assert reason and "\n" not in reason
        assert not re.search(r"\b(diagnos\w*|disorder|illness|you have|cure|treat\w*)\b", reason.lower())


def test_recommend_has_the_contract_signature():
    assert list(inspect.signature(services.recommend).parameters) == ["user"]


def test_pure_function_requires_the_safety_flag():
    """No default for recent_safety_event: callers must always decide it."""
    param = inspect.signature(recommend_from_data).parameters["recent_safety_event"]
    assert param.default is inspect.Parameter.empty


# --- data gathering with fake models ------------------------------------------

class FakeQuerySet:
    """Just enough of a Django queryset for the recommender's queries."""

    def __init__(self, rows):
        self.rows = list(rows)

    def filter(self, **conditions):
        rows = self.rows
        for key, value in conditions.items():
            name, _, op = key.partition("__")
            if op == "gte":
                rows = [r for r in rows if getattr(r, name) >= value]
            elif op == "lte":
                rows = [r for r in rows if getattr(r, name) <= value]
            else:
                rows = [r for r in rows if getattr(r, name) == value]
        return FakeQuerySet(rows)

    def order_by(self, key):
        return FakeQuerySet(
            sorted(self.rows, key=lambda r: getattr(r, key.lstrip("-")), reverse=key.startswith("-"))
        )

    def __getitem__(self, item):
        return self.rows[item]

    def __iter__(self):
        return iter(self.rows)

    def exists(self):
        return bool(self.rows)


class FakeModel:
    def __init__(self, rows=()):
        self.objects = FakeQuerySet(rows)


class ExplodingModel:
    """A model whose queries fail, like a broken database."""

    @property
    def objects(self):
        raise RuntimeError("database is down")


def user(name="u1"):
    return SimpleNamespace(name=name, is_authenticated=True)


def with_models(**models):
    """Patch the model lookup and the clock.

    Names not given resolve to None (model missing), EXCEPT SafetyEvent, which
    defaults to a healthy empty model. Pass SafetyEvent=None to simulate the
    safety app being unavailable.
    """
    models.setdefault("SafetyEvent", FakeModel([]))
    return _Patches(
        patch.object(services, "_get_model", lambda app, name: models.get(name)),
        patch.object(services, "_now", lambda: NOW),
    )


class _Patches:
    def __init__(self, *patches):
        self.patches = patches

    def __enter__(self):
        for p in self.patches:
            p.start()

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


def test_recommend_end_to_end_with_fake_models():
    u = user()
    models = dict(
        CheckIn=FakeModel([ci(stress=5, user=u)]),
        ExerciseSession=FakeModel([]),
        SafetyEvent=FakeModel([]),
    )
    with with_models(**models):
        assert slugs(services.recommend(u)) == ["paced-breathing", "grounding"]


def test_recommend_only_reads_the_given_users_rows():
    u1, u2 = user("u1"), user("u2")
    models = dict(
        CheckIn=FakeModel([ci(stress=5, user=u2), ci(user=u1)]),
        ExerciseSession=FakeModel([done("three-good-things", 1), done("three-good-things", 2)]),
    )
    models["ExerciseSession"].objects.rows[0].user = u2  # someone else's sessions
    models["ExerciseSession"].objects.rows[1].user = u2
    with with_models(**models):
        assert slugs(services.recommend(u1)) == ["three-good-things"]  # not u2's stress


def test_recommend_anonymous_or_none_user_gets_nothing():
    anon = SimpleNamespace(is_authenticated=False)
    with with_models(CheckIn=FakeModel([ci(stress=5)])):
        assert services.recommend(anon) == []
        assert services.recommend(None) == []


def test_recommend_without_checkin_app_returns_empty():
    with with_models():  # no models at all
        assert services.recommend(user()) == []


def test_recommend_works_before_exercise_session_model_exists():
    u = user()
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)])):
        assert slugs(services.recommend(u)) == ["paced-breathing", "grounding"]


def test_recommend_survives_a_failing_session_query():
    u = user()
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)]), ExerciseSession=ExplodingModel()):
        assert slugs(services.recommend(u)) == ["paced-breathing", "grounding"]


def test_recommend_returns_empty_if_checkin_query_fails():
    with with_models(CheckIn=ExplodingModel()):
        assert services.recommend(user()) == []


def test_safety_event_within_24h_blocks_suggestions():
    u = user()
    event = SimpleNamespace(user=u, created_at=NOW - timedelta(hours=23))
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)]), SafetyEvent=FakeModel([event])):
        assert services.recommend(u) == []


def test_safety_event_older_than_24h_does_not_block():
    u = user()
    event = SimpleNamespace(user=u, created_at=NOW - timedelta(hours=25))
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)]), SafetyEvent=FakeModel([event])):
        assert slugs(services.recommend(u)) == ["paced-breathing", "grounding"]


def test_other_users_safety_event_does_not_block():
    u1, u2 = user("u1"), user("u2")
    event = SimpleNamespace(user=u2, created_at=NOW - timedelta(hours=1))
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u1)]), SafetyEvent=FakeModel([event])):
        assert slugs(services.recommend(u1)) == ["paced-breathing", "grounding"]


def test_failing_safety_lookup_fails_closed():
    """If the safety app exists but cannot be read, show nothing."""
    u = user()
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)]), SafetyEvent=ExplodingModel()):
        assert services.recommend(u) == []


def test_missing_safety_model_fails_closed():
    """If SafetyEvent cannot be resolved, show nothing (never assume no events)."""
    u = user()
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)]), SafetyEvent=None):
        assert services.recommend(u) == []


def test_missing_safety_model_blocks_even_a_perfectly_normal_user():
    u = user()
    with with_models(CheckIn=FakeModel([ci(user=u)]), SafetyEvent=None):
        assert services.recommend(u) == []


def test_nothing_resolves_at_all_gives_empty_list():
    with patch.object(services, "_get_model", lambda app, name: None):
        assert services.recommend(user()) == []


def test_stale_checkin_gives_nothing_through_the_database_path():
    u = user()
    with with_models(CheckIn=FakeModel([ci(2, stress=5, user=u)])):
        assert services.recommend(u) == []


def test_repeat_rule_works_through_the_database_path():
    u = user()
    sessions = [done("paced-breathing", 1), done("paced-breathing", 2)]
    for s in sessions:
        s.user = u
    with with_models(CheckIn=FakeModel([ci(stress=5, user=u)]), ExerciseSession=FakeModel(sessions)):
        assert slugs(services.recommend(u)) == ["grounding"]
