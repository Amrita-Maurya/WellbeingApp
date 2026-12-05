"""Practice garden: a gentle, informational summary of when someone made time for an exercise.

Pure Python, no Django, so every rule here can be tested on its own.

WHAT GOES IN: ``(exercise_slug, date)`` pairs and today's date. Nothing else. The garden never
sees moods, ratings, helpfulness, notes or the text inside an exercise.

THE RULES
* A "practice day" is a calendar day with at least one saved exercise session, whatever the
  exercise. Several sessions on one day count as one practice day.
* One plant grows per practice day, up to PLANT_SLOTS (12). After that the plants bloom, one per
  extra day, until every plant is in bloom at FULL_GARDEN_DAYS (24). Then it stays as it is.
* The garden can only grow. Plant i always looks the same and sits in the same place whatever the
  total, so adding a session can never remove or move anything.
* Milestones are informational and are never removed. There is no streak, no score, no ranking
  and no comparison with other people or with another week.
* All wording is in this file so a reviewer can read and edit it in one place.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

PLANT_SLOTS = 12            # one plant per practice day, up to this many
FULL_GARDEN_DAYS = 24       # every plant is in bloom from this many practice days

# Drawing area for the SVG (viewBox 0 0 240 130): two rows of six plants.
_COLUMNS = 6
_ROW_BASE_Y = (64, 116)
_FIRST_X, _X_STEP = 24, 38
_STEM_HEIGHTS = (22, 30, 38)


@dataclass(frozen=True)
class Plant:
    """One plant, ready for the template. Depends only on its position, never on the total."""

    index: int
    x: int
    base_y: int
    top_y: int
    leaf_y: int
    left_x: int
    right_x: int
    bloom_y: int
    bloom: bool


@dataclass(frozen=True)
class Badge:
    id: str
    title: str
    detail: str


@dataclass(frozen=True)
class Practice:
    total_sessions: int
    practice_days: int
    exercises_tried: int
    this_week_days: int
    stage: str
    plants: tuple
    show_second_row: bool
    garden_text: str
    week_text: str
    total_text: str
    badges: tuple


# --- Milestones: (id, title, detail, what it counts, how many) -----------------------------
_BADGES = (
    ("first-step", "First step",
     "You completed your first exercise.", "sessions", 1),
    ("three-exercises", "Tried 3 different exercises",
     "You have done at least 3 different exercises.", "exercises", 3),
    ("three-days", "Made time on 3 different days",
     "On 3 different days, you did at least one exercise.", "days", 3),
    ("seven-days", "Made time on 7 different days",
     "On 7 different days, not necessarily in a row, you did at least one exercise.", "days", 7),
    ("full-garden", "A full garden",
     "Your garden has reached full bloom, after 24 days of practice.", "days", FULL_GARDEN_DAYS),
)


def to_local_date(value, tz=None) -> date | None:
    """Turn a datetime or date into a calendar date in ``tz``.

    Timezone-aware datetimes are converted to ``tz`` (pass Django's current timezone) so that a
    session near midnight lands on the right local day. Naive datetimes and plain dates are used
    as they are. Anything else gives None.
    """
    if isinstance(value, datetime):
        if value.tzinfo is not None and tz is not None:
            value = value.astimezone(tz)
        return value.date()
    if isinstance(value, date):
        return value
    return None


def garden_stage(days: int) -> str:
    """empty, growing, leafy, blooming or full."""
    if days <= 0:
        return "empty"
    if days < PLANT_SLOTS:
        return "growing"
    if days == PLANT_SLOTS:
        return "leafy"
    if days < FULL_GARDEN_DAYS:
        return "blooming"
    return "full"


def garden_plants(days: int) -> tuple:
    """The plants for ``days`` practice days. Plant i is identical for every total, except that it
    may bloom once ``days`` passes PLANT_SLOTS + i."""
    plants = []
    for i in range(min(max(days, 0), PLANT_SLOTS)):
        column, row = i % _COLUMNS, i // _COLUMNS
        x = _FIRST_X + column * _X_STEP
        base_y = _ROW_BASE_Y[row]
        height = _STEM_HEIGHTS[i % len(_STEM_HEIGHTS)]
        top_y = base_y - height
        plants.append(Plant(
            index=i, x=x, base_y=base_y, top_y=top_y,
            leaf_y=base_y - height // 2, left_x=x - 7, right_x=x + 7, bloom_y=top_y - 3,
            bloom=days >= PLANT_SLOTS + i + 1,
        ))
    return tuple(plants)


def garden_text(days: int) -> str:
    """One plain sentence describing the garden (also serves as its text alternative)."""
    if days <= 0:
        return "Your garden is ready for its first plant."
    plants = min(days, PLANT_SLOTS)
    blooms = min(max(days - PLANT_SLOTS, 0), PLANT_SLOTS)
    noun = "plant" if plants == 1 else "plants"
    if blooms == 0:
        return f"Your garden has {plants} {noun}."
    if blooms >= PLANT_SLOTS:
        return f"Your garden has {plants} plants, all in bloom."
    return f"Your garden has {plants} plants, {blooms} in bloom."


def week_text(days_this_week: int) -> str:
    """The weekly line. It states what happened; it never compares and never shows a zero."""
    if days_this_week <= 0:
        return "A new week. Whenever you're ready."
    noun = "day" if days_this_week == 1 else "days"
    return f"This week you made time for yourself on {days_this_week} {noun}."


def total_text(days: int) -> str:
    if days <= 0:
        return "Your first plant appears after your first exercise."
    noun = "day" if days == 1 else "days"
    return f"You have made time for yourself on {days} {noun} in total."


def earned_badges(sessions: int, days: int, exercises: int) -> tuple:
    """The milestones reached so far. Counts only ever go up, so nothing is ever removed."""
    counts = {"sessions": sessions, "days": days, "exercises": exercises}
    return tuple(Badge(i, title, detail) for i, title, detail, what, needed in _BADGES
                 if counts[what] >= needed)


def week_start(today: date) -> date:
    """The Monday of the week that contains ``today``."""
    return today - timedelta(days=today.weekday())


def summarize(rows, today: date) -> Practice:
    """Build the practice summary from ``(exercise_slug, date)`` pairs.

    ``date`` values must already be local calendar dates (see ``to_local_date``). Rows without a
    usable date are ignored.
    """
    sessions = 0
    days = set()
    slugs = set()
    for slug, when in rows:
        when = to_local_date(when)
        if when is None:
            continue
        sessions += 1
        days.add(when)
        if slug:
            slugs.add(slug)

    start = week_start(today)
    this_week = sum(1 for d in days if start <= d <= today)
    return Practice(
        total_sessions=sessions,
        practice_days=len(days),
        exercises_tried=len(slugs),
        this_week_days=this_week,
        stage=garden_stage(len(days)),
        plants=garden_plants(len(days)),
        show_second_row=len(days) > _COLUMNS,
        garden_text=garden_text(len(days)),
        week_text=week_text(this_week),
        total_text=total_text(len(days)),
        badges=earned_badges(sessions, len(days), len(slugs)),
    )
