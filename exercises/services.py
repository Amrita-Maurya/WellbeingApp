"""Exercise library loader (C1) and rule-based recommender (C3).

RECOMMENDER RULES (read this table first)
-----------------------------------------
The rules are applied to the user's LATEST check-in (and the few before it).
Several rules can fire; their exercises are collected in table order, then
filtered, then cut to at most 2.

    Situation (see ``Situation`` below)         ->  Exercise(s), in order
    ------------------------------------------      -------------------------------
    sleep < 5 hours, or tag "sleep"                 sleep-wind-down
    stress >= 4                                     paced-breathing, grounding
    mood <= 2 and energy <= 2                       behavioural-activation
    mood <= 2 on 3 days running (see below)         thought-record
    none of the above                               three-good-things

Definitions:
    "Low mood 3 days running" means mood <= 2 (LOW_SCORE_MAX) on each of 3
    (LOW_MOOD_RUN_DAYS) consecutive calendar days, ending with the latest
    check-in. A day with no check-in breaks the run. Notes are never read.

    "Fresh check-in": CheckIn has a date but no time, so the 48-hour cutoff is
    applied in calendar days. The latest check-in must be dated today or
    yesterday (MAX_CHECKIN_AGE_DAYS = 1). This is NOT a rolling 48-hour
    window: a check-in dated yesterday still counts at 23:59 today, and one
    dated two days ago never counts, even at 00:01. It never admits a check-in
    older than 48 hours, but can skip one that is just under 48 hours old.

Constraints applied after the rules:
    * Never more than 2 suggestions (MAX_SUGGESTIONS).
    * Empty list if there is no check-in yet, or the latest one is not fresh.
    * Empty list if the user has a SafetyEvent in the last 24 hours.
    * Empty list if the safety lookup cannot be done (SafetyEvent model not
      found, or the query fails). We never assume "no events" if we could
      not check.
    * Skip an exercise the user DID on both yesterday and the day before.
      (We cannot see what was merely "suggested", because suggestions are
      not stored anywhere in the shared contract.)
    * Exercises the user has rated helpful >= 4 before come first.

The recommender never reads check-in notes or any other free text.
"""

import copy
import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone as dt_timezone
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Recommender settings and rule table
# ---------------------------------------------------------------------------

MAX_SUGGESTIONS = 2
SHORT_SLEEP_HOURS = 5          # sleep_hours below this counts as short
HIGH_STRESS_MIN = 4            # stress at or above this counts as high
LOW_SCORE_MAX = 2              # mood/energy at or below this counts as low
LOW_MOOD_RUN_DAYS = 3          # "low mood N days running": mood <= LOW_SCORE_MAX on
                               # N consecutive calendar days ending at the latest check-in
MAX_CHECKIN_AGE_DAYS = 1       # calendar-day freshness (today/yesterday), NOT a rolling 48 h
HELPFUL_MIN_RATING = 4         # rated at least this = "helpful"
REPEAT_SUPPRESS_DAYS = 2       # done on each of the last N days -> skip
SAFETY_WINDOW_HOURS = 24       # SafetyEvent within this window -> no suggestions
CHECKINS_TO_LOAD = 4           # latest check-in + up to 3 before it
RECENT_SESSIONS_LIMIT = 50     # how many past ExerciseSessions to look at

# (Situation flag, ((exercise slug, one-line reason), ...))  in priority order.
RULES = (
    ("sleep_concern", (
        ("sleep-wind-down",
         "You mentioned sleep was short, so a wind-down routine might help tonight."),
    )),
    ("high_stress", (
        ("paced-breathing",
         "Stress felt high in your latest check-in, so a few minutes of slow breathing might help you settle."),
        ("grounding",
         "Stress felt high in your latest check-in, so bringing your attention to the present moment might help."),
    )),
    ("low_mood_and_energy", (
        ("behavioural-activation",
         "Mood and energy both felt low in your latest check-in, so planning one small, easy activity might help."),
    )),
    ("low_mood_3_days", (
        ("thought-record",
         "Mood has felt low for a few days, so looking at your thoughts step by step might help."),
    )),
)

# Used only when no rule above applies.
FALLBACK = (
    ("three-good-things",
     "A short moment to notice something that went okay today might be a gentle way to wrap up the day."),
)

# ---------------------------------------------------------------------------
# Exercise library loader (Task C1)
# ---------------------------------------------------------------------------

LIBRARY_PATH = Path(__file__).resolve().parent / "library.json"

# Fields every exercise must have (checked when the library is loaded).
REQUIRED_FIELDS = (
    "slug",
    "title",
    "purpose",
    "when_to_use",
    "duration_minutes",
    "steps",
    "skip_if",
    "evidence_note",
    "tags",
    "disclaimer",
)

# The only tags an exercise may use (these match the recommender's conditions).
VALID_TAGS = frozenset(
    {"low_mood", "low_energy", "high_stress", "poor_sleep", "anxiety"}
)


def _validate(library: dict) -> None:
    """Raise ValueError if the library file is malformed.

    This helps reviewers who edit the JSON by hand: a typo fails loudly here
    instead of breaking a page later.
    """
    if not library.get("version"):
        raise ValueError("library.json needs a non-empty 'version' string.")

    exercises = library.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        raise ValueError("library.json needs a non-empty 'exercises' list.")

    seen_slugs = set()
    for ex in exercises:
        slug = ex.get("slug", "<missing slug>")

        missing = [f for f in REQUIRED_FIELDS if f not in ex]
        if missing:
            raise ValueError(f"Exercise '{slug}' is missing fields: {missing}")

        if slug in seen_slugs:
            raise ValueError(f"Duplicate exercise slug: '{slug}'")
        seen_slugs.add(slug)

        if not ex["steps"] or not all(isinstance(s, str) and s for s in ex["steps"]):
            raise ValueError(f"Exercise '{slug}' needs a list of non-empty steps.")

        unknown_tags = set(ex["tags"]) - VALID_TAGS
        if unknown_tags:
            raise ValueError(f"Exercise '{slug}' has unknown tags: {sorted(unknown_tags)}")


@lru_cache(maxsize=1)
def _load_library() -> dict:
    """Read and validate library.json once, then keep it in memory."""
    with open(LIBRARY_PATH, encoding="utf-8") as f:
        library = json.load(f)
    _validate(library)
    return library


def get_library_version() -> str:
    """Return the version string at the top of library.json."""
    return _load_library()["version"]


def list_exercises() -> list[dict]:
    """Return all exercises, in the order they appear in library.json.

    Each call returns copies, so callers can change the dicts safely.
    """
    return copy.deepcopy(_load_library()["exercises"])


def get_exercise(slug: str) -> dict | None:
    """Return one exercise (a copy) by slug, or None if there is no such slug."""
    for ex in _load_library()["exercises"]:
        if ex["slug"] == slug:
            return copy.deepcopy(ex)
    return None


# ---------------------------------------------------------------------------
# Recommender, part 1: pure logic (no database, no Django)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Situation:
    """Yes/no facts about the user's latest check-in. Names match RULES."""

    sleep_concern: bool = False
    high_stress: bool = False
    low_mood_and_energy: bool = False
    low_mood_3_days: bool = False


def _as_date(value) -> date:
    """Turn a date or datetime into a local calendar date.

    Timezone-aware datetimes are converted to Django's current timezone when
    Django is available. Naive datetimes (used in tests) are taken as they are.
    """
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            try:
                from django.utils import timezone

                value = timezone.localtime(value)
            except Exception:  # Django missing or not configured
                pass
        return value.date()
    return value


def _at_most(value, limit) -> bool:
    """True if value is a number and <= limit (None-safe)."""
    return value is not None and value <= limit


def _latest_checkin_date(checkins) -> date | None:
    """Date of the most recent check-in, or None if there are none."""
    dates = [_as_date(c.date) for c in checkins or []]
    return max(dates) if dates else None


def describe_situation(checkins) -> Situation | None:
    """Work out the Situation from check-in objects, or None if there are none.

    ``checkins`` is any list of objects with ``date, mood, energy, stress,
    sleep_hours, tags`` attributes (real CheckIn rows or test mocks). The most
    recent one is "latest"; earlier ones are only used for the
    "low mood 3 days running" rule. The ``note`` field is never read.
    """
    by_date = {_as_date(c.date): c for c in checkins or []}
    if not by_date:
        return None

    latest_date = max(by_date)
    latest = by_date[latest_date]
    tags = set(getattr(latest, "tags", None) or [])
    mood_is_low = _at_most(latest.mood, LOW_SCORE_MAX)

    # Low mood on each of the last N calendar days, ending with the latest.
    low_run = all(
        _at_most(getattr(by_date.get(latest_date - timedelta(days=k)), "mood", None), LOW_SCORE_MAX)
        for k in range(LOW_MOOD_RUN_DAYS)
    )

    sleep = latest.sleep_hours
    return Situation(
        sleep_concern=(sleep is not None and sleep < SHORT_SLEEP_HOURS) or "sleep" in tags,
        high_stress=latest.stress is not None and latest.stress >= HIGH_STRESS_MIN,
        low_mood_and_energy=mood_is_low and _at_most(latest.energy, LOW_SCORE_MAX),
        low_mood_3_days=low_run,
    )


def _candidates(situation: Situation) -> list[tuple[str, str]]:
    """Collect (slug, reason) pairs from every rule that applies, in table order."""
    chosen = []
    for flag, suggestions in RULES:
        if getattr(situation, flag):
            chosen.extend(suggestions)
    return chosen or list(FALLBACK)


def _days_done(sessions) -> dict[str, set]:
    """Map exercise slug -> set of local dates it was done on."""
    done: dict[str, set] = {}
    for s in sessions or []:
        created = getattr(s, "created_at", None)
        slug = getattr(s, "exercise_slug", None)
        if created is not None and slug:
            done.setdefault(slug, set()).add(_as_date(created))
    return done


def _liked_slugs(sessions) -> set[str]:
    """Slugs the user has rated helpful (>= HELPFUL_MIN_RATING) at least once."""
    return {
        s.exercise_slug
        for s in sessions or []
        if getattr(s, "helpful", None) is not None and s.helpful >= HELPFUL_MIN_RATING
    }


def recommend_from_data(checkins, sessions, today: date, recent_safety_event: bool) -> list[dict]:
    """Pure recommender: plain data in, suggestions out. No database access.

    Args:
        checkins: recent check-in objects (see ``describe_situation``).
        sessions: recent exercise-session objects with ``exercise_slug``,
            ``created_at`` and ``helpful`` attributes.
        today: today's local date (used for "yesterday" and "day before").
        recent_safety_event: True if suggestions must be blocked for safety
            (a SafetyEvent in the last 24h, or the safety check could not be
            done). Required on purpose: callers must always decide it.

    Returns:
        At most MAX_SUGGESTIONS dicts ``{"slug", "title", "reason"}``; an empty
        list if safety blocks suggestions, there is no check-in, or the latest
        check-in is older than MAX_CHECKIN_AGE_DAYS.
    """
    if recent_safety_event:
        return []

    latest_date = _latest_checkin_date(checkins)
    if latest_date is None or latest_date < today - timedelta(days=MAX_CHECKIN_AGE_DAYS):
        return []  # no check-in, or too old to base suggestions on

    situation = describe_situation(checkins)

    done = _days_done(sessions)
    repeat_days = [today - timedelta(days=k) for k in range(1, REPEAT_SUPPRESS_DAYS + 1)]

    results, seen = [], set()
    for slug, reason in _candidates(situation):
        if slug in seen:
            continue
        seen.add(slug)
        if all(day in done.get(slug, ()) for day in repeat_days):
            continue  # done on each of the last days already
        exercise = get_exercise(slug)
        if exercise is None:
            continue  # slug missing from the library: skip rather than crash
        results.append({"slug": slug, "title": exercise["title"], "reason": reason})

    liked = _liked_slugs(sessions)
    results.sort(key=lambda r: r["slug"] not in liked)  # stable: liked first
    return results[:MAX_SUGGESTIONS]


# ---------------------------------------------------------------------------
# Recommender, part 2: gathering data from the other apps (defensive)
#
# INTEGRATION NOTE: models are looked up lazily by app label + model name
# ("tracking.CheckIn", "safety.SafetyEvent", "exercises.ExerciseSession")
# instead of importing them at the top of the file. A missing app simply gives
# None, and there are no circular-import problems with the other apps.
# ---------------------------------------------------------------------------

def _get_model(app_label: str, model_name: str):
    """Return a Django model class, or None if it is not available (yet)."""
    try:
        from django.apps import apps

        return apps.get_model(app_label, model_name)
    except Exception:  # Django missing, app not installed, registry not ready
        return None


def _now() -> datetime:
    """Current time (timezone-aware when Django is available)."""
    try:
        from django.utils import timezone

        return timezone.now()
    except Exception:
        return datetime.now(dt_timezone.utc)


def _fetch_recent_checkins(user) -> list:
    """Latest few check-ins, newest first. Empty if unavailable."""
    CheckIn = _get_model("tracking", "CheckIn")
    if CheckIn is None:
        return []
    try:
        return list(CheckIn.objects.filter(user=user).order_by("-date")[:CHECKINS_TO_LOAD])
    except Exception:
        logger.warning("Recommender: could not read check-ins.", exc_info=True)
        return []


def _fetch_recent_sessions(user) -> list:
    """Recent exercise sessions, newest first. Empty if unavailable."""
    ExerciseSession = _get_model("exercises", "ExerciseSession")
    if ExerciseSession is None:
        return []
    try:
        return list(
            ExerciseSession.objects.filter(user=user).order_by("-created_at")[:RECENT_SESSIONS_LIMIT]
        )
    except Exception:
        logger.warning("Recommender: could not read exercise sessions.", exc_info=True)
        return []


def _safety_blocks_suggestions(user, now: datetime) -> bool:
    """True if suggestions must NOT be shown to this user. Fails closed.

    Returns True when:
      * the user has a SafetyEvent in the last SAFETY_WINDOW_HOURS, or
      * the SafetyEvent model cannot be found (safety app missing/not ready), or
      * the lookup raises any error.
    We never assume "no safety events" just because we could not check.
    """
    SafetyEvent = _get_model("safety", "SafetyEvent")
    if SafetyEvent is None:
        logger.warning("Recommender: SafetyEvent model not found; showing no suggestions.")
        return True
    try:
        since = now - timedelta(hours=SAFETY_WINDOW_HOURS)
        return bool(SafetyEvent.objects.filter(user=user, created_at__gte=since).exists())
    except Exception:
        logger.warning("Recommender: could not check SafetyEvents; showing no suggestions.", exc_info=True)
        return True


def _recommend_for(user, now: datetime) -> list[dict]:
    """Gather data for ``user`` as of ``now`` and run the pure recommender."""
    blocked = _safety_blocks_suggestions(user, now)
    if blocked:
        return []  # nothing else needs to be read
    return recommend_from_data(
        checkins=_fetch_recent_checkins(user),
        sessions=_fetch_recent_sessions(user),
        today=_as_date(now),
        recent_safety_event=blocked,
    )


def safety_quiet_period(user) -> bool:
    """True when quiet-mode features must be hidden for this user. FAILS CLOSED.

    Same rule the recommender uses: True if the user has a SafetyEvent in the last 24 hours, or if
    the safety lookup cannot be done (model missing or query error). Used to hide the practice
    garden; it never affects access to exercises, the Exercises page or crisis support.
    """
    return _safety_blocks_suggestions(user, _now())


def recommend(user) -> list[dict]:
    """Suggest up to 2 exercises for ``user`` (contract function, owner: Person C).

    Returns a list of ``{"slug", "title", "reason"}`` dicts. Returns ``[]`` for
    anonymous users, users with no fresh check-in (none in the last 48 hours),
    users with a SafetyEvent in the last 24 hours, and whenever the safety
    lookup is unavailable or fails. Only ever reads the given user's own rows.
    See the rule table at the top of this file.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return []
    return _recommend_for(user, _now())
