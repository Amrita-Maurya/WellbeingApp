"""Behavioural activation planner: choices, and what gets checked and saved.

Pure Python, no Django. The only free text is the optional custom activity
(``activity_custom``). It must pass the real safety check before anything is
saved. Suggested activities are fixed wording written here, so they are not
user text and need no check.

The plan and its follow-up are both kept in ONE ExerciseSession payload:

    {"planned_activity": str, "activity_source": "list" | "custom",
     "planned_day": str | None, "planned_part": str | None,
     "followup": {"skipped": bool, "did_it": str | None, "felt": int | None}}   # added later

On the user's next visit, the most recent plan without a "followup" key is
offered as a gentle follow-up.
"""

# (id, wording). Short, easy, low-pressure; none involves discomfort or risk.
ACTIVITY_CHOICES = (
    ("walk", "Go for a short, easy walk"),
    ("reach-out", "Message or call someone you like"),
    ("warm-drink", "Make a warm drink and sit with it for a few minutes"),
    ("music", "Listen to music you enjoy"),
    ("tidy", "Tidy one small spot"),
    ("enjoy", "Spend a few minutes on something you usually enjoy"),
)
DAY_CHOICES = (("today", "Today"), ("tomorrow", "Tomorrow"))
PART_CHOICES = (("morning", "Morning"), ("afternoon", "Afternoon"), ("evening", "Evening"))
FOLLOWUP_CHOICES = (
    ("yes", "Yes, I did it"),
    ("partly", "I did a little"),
    ("no", "Not this time"),
)

MAX_ACTIVITY_LENGTH = 100


def custom_activity_text(post) -> str:
    """The typed activity, stripped and in full. THIS is what must be safety-checked."""
    value = post.get("activity_custom", "")
    return value.strip() if isinstance(value, str) else ""


def _allowed(value, choices):
    """The value if it is one of the choice ids, else None."""
    return value if value in {key for key, _ in choices} else None


def choose_activity(post) -> tuple[str, str] | None:
    """Return ``(activity text, source)`` or None if nothing valid was chosen.

    A typed activity wins over a list pick. A list pick is looked up in
    ACTIVITY_CHOICES, so only our own wording is saved for it, never anything
    the browser sent.
    """
    custom = custom_activity_text(post)
    if custom:
        return custom[:MAX_ACTIVITY_LENGTH], "custom"
    wording = dict(ACTIVITY_CHOICES).get(post.get("activity"))
    if wording:
        return wording, "list"
    return None


def build_plan_payload(post, activity: tuple[str, str]) -> dict:
    """Payload for a new plan. Call ONLY after the custom text passed the safety check."""
    text, source = activity
    return {
        "planned_activity": text,
        "activity_source": source,
        "planned_day": _allowed(post.get("planned_day"), DAY_CHOICES),
        "planned_part": _allowed(post.get("planned_part"), PART_CHOICES),
    }


def _scale_1_to_5(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 5 else None


def build_followup(post) -> dict:
    """The follow-up answers. No free text, so no safety check is needed."""
    if post.get("skip_followup") in ("1", "on", "true"):
        return {"skipped": True, "did_it": None, "felt": None}
    return {
        "skipped": False,
        "did_it": _allowed(post.get("did_it"), FOLLOWUP_CHOICES),
        "felt": _scale_1_to_5(post.get("felt")),
    }


def find_pending(latest_session):
    """The user's most recent planner session if it still awaits a follow-up, else None.

    ``latest_session`` is the newest behavioural-activation ExerciseSession
    (or None). Older plans are ignored once a newer one exists.
    """
    payload = getattr(latest_session, "payload", None) or {}
    if "planned_activity" in payload and "followup" not in payload:
        return latest_session
    return None
