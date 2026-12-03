"""Paced-breathing settings and plan (Task C2).

CHANGE THE TIMING HERE ONLY. Everything else (the page, the animation, the
text-only mode, the saved session payload) reads these constants.

The default 4 / 4 / 6 pattern is just a gentle starting point. It has NOT been
tested as a specific pattern, so the page never describes it as clinically
validated. For a slower pattern of about 6 breaths a minute, use for example
INHALE_SECONDS = 5, HOLD_SECONDS = 0, EXHALE_SECONDS = 5. A hold of 0 removes
the hold step completely.

If you change the timing, also update the paced-breathing ``evidence_note`` in
library.json, because it names the pattern.

This module has no Django imports, so it can be tested on its own.
"""

INHALE_SECONDS = 4
HOLD_SECONDS = 4      # 0 means no hold step
EXHALE_SECONDS = 6

MINUTES_CHOICES = (1, 2, 3)   # session lengths the user can pick
DEFAULT_MINUTES = 2

# Words shown to the user for each step of a breath.
PHASE_LABELS = {
    "inhale": "Breathe in",
    "hold": "Hold",
    "exhale": "Breathe out",
}


def pattern() -> dict:
    """The timing in use, as whole seconds: ``{"inhale", "hold", "exhale"}``."""
    return {"inhale": INHALE_SECONDS, "hold": HOLD_SECONDS, "exhale": EXHALE_SECONDS}


def get_phases() -> list[dict]:
    """The steps of one breath, in order, as ``{"id", "label", "seconds"}``.

    A step with 0 seconds is left out. Raises ValueError if the constants are
    not usable (inhale and exhale must be at least 1 second, hold at least 0).
    """
    timing = pattern()
    if not all(isinstance(v, int) for v in timing.values()):
        raise ValueError("Breathing timings must be whole seconds.")
    if timing["inhale"] < 1 or timing["exhale"] < 1 or timing["hold"] < 0:
        raise ValueError("Inhale and exhale need at least 1 second; hold cannot be negative.")
    return [
        {"id": step, "label": PHASE_LABELS[step], "seconds": timing[step]}
        for step in ("inhale", "hold", "exhale")
        if timing[step] > 0
    ]


def cycle_seconds() -> int:
    """Length of one full breath in seconds."""
    return sum(phase["seconds"] for phase in get_phases())


def cycles_for(minutes: int) -> int:
    """Whole number of breaths closest to ``minutes`` (never fewer than 1).

    The session always ends at the end of a breath, so it can run a few seconds
    longer or shorter than the chosen minutes.
    """
    return max(1, int(minutes * 60 / cycle_seconds() + 0.5))


def clean_minutes(value) -> int:
    """Turn a submitted value into an allowed session length, else the default."""
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return DEFAULT_MINUTES
    return minutes if minutes in MINUTES_CHOICES else DEFAULT_MINUTES


def build_plan() -> dict:
    """Everything the page and its script need, ready for ``json_script``.

    ``cycles`` maps each allowed number of minutes (as text) to a breath count.
    """
    return {
        "phases": get_phases(),
        "cycle_seconds": cycle_seconds(),
        "minutes_choices": list(MINUTES_CHOICES),
        "default_minutes": DEFAULT_MINUTES,
        "cycles": {str(m): cycles_for(m) for m in MINUTES_CHOICES},
        "pattern": pattern(),
    }
