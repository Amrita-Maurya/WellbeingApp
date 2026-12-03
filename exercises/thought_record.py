"""Thought record: which fields exist, and what gets checked and saved.

Pure Python, no Django, so the safety-critical rules can be tested on their own.

THE RULE: ``collect_texts`` returns exactly the text that ``build_payload`` may
save. A view must run ``collect_texts`` through the real safety check FIRST and
call ``build_payload`` only if nothing was flagged. No other submitted field is
ever read, so no unchecked text can reach the database.
"""

# Every free-text field, in the order of the exercise. The page may have no
# other text box (a test enforces this).
TEXT_FIELDS = (
    "situation",
    "thought",
    "emotion",
    "evidence_for",
    "evidence_against",
    "alternative_thought",
)

# 0-10 ratings, before and after.
INTENSITY_FIELDS = ("intensity_before", "intensity_after")

MAX_TEXT_LENGTH = 1000
MAX_EMOTION_LENGTH = 100
_LIMITS = {"emotion": MAX_EMOTION_LENGTH}


def _submitted(post, name) -> str:
    """The submitted value for a field, stripped; empty if missing or not text."""
    value = post.get(name, "")
    return value.strip() if isinstance(value, str) else ""


def collect_texts(post) -> list[str]:
    """Every non-empty text field, in full, ready for the safety check.

    The check runs on the full text. ``build_payload`` may then shorten a field
    to its length limit, so what is saved is always part of what was checked.
    """
    texts = (_submitted(post, name) for name in TEXT_FIELDS)
    return [text for text in texts if text]


def clean_intensity(value) -> int | None:
    """A whole number from 0 to 10, or None if missing or invalid."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 10 else None


def build_payload(post) -> dict:
    """The ExerciseSession payload. Call ONLY after the texts passed the safety check."""
    payload = {
        name: _submitted(post, name)[: _LIMITS.get(name, MAX_TEXT_LENGTH)]
        for name in TEXT_FIELDS
    }
    for name in INTENSITY_FIELDS:
        payload[name] = clean_intensity(post.get(name))
    return payload
