"""PHQ-9 and GAD-7 definitions, scoring and bands, as plain data.

TODO (Person B): VERIFY every item and the instructions below against the
official source before submission (PHQ-9 / GAD-7 screeners, Pfizer; the
instruments are free to use). Wording below was typed from memory.

This module has no Django imports so it can be tested on its own.
"""
from dataclasses import dataclass

STEM = "Over the last 2 weeks, how often have you been bothered by the following problems?"

OPTIONS = [
    (0, "Not at all"),
    (1, "Several days"),
    (2, "More than half the days"),
    (3, "Nearly every day"),
]

PHQ9_ITEMS = [
    "Little interest or pleasure in doing things",
    "Feeling down, depressed, or hopeless",
    "Trouble falling or staying asleep, or sleeping too much",
    "Feeling tired or having little energy",
    "Poor appetite or overeating",
    "Feeling bad about yourself \u2014 or that you are a failure or have let yourself or your family down",
    "Trouble concentrating on things, such as reading the newspaper or watching television",
    "Moving or speaking so slowly that other people could have noticed? Or the opposite \u2014 being so fidgety or restless that you have been moving around a lot more than usual",
    "Thoughts that you would be better off dead, or of hurting yourself in some way",
]

GAD7_ITEMS = [
    "Feeling nervous, anxious, or on edge",
    "Not being able to stop or control worrying",
    "Worrying too much about different things",
    "Trouble relaxing",
    "Being so restless that it is hard to sit still",
    "Becoming easily annoyed or irritable",
    "Feeling afraid, as if something awful might happen",
]

# (highest total in band, band key)
PHQ9_BANDS = [(4, "minimal"), (9, "mild"), (14, "moderate"), (19, "moderately severe"), (27, "severe")]
GAD7_BANDS = [(4, "minimal"), (9, "mild"), (14, "moderate"), (21, "severe")]

# Gentle wording shown to the user (never "you have ...").
BAND_LABELS = {
    "minimal": "in the lower range",
    "mild": "in the mild range",
    "moderate": "in the moderate range",
    "moderately severe": "in the moderately high range",
    "severe": "in the high range",
}

# Bands where we add a suggestion to talk to someone.
SUGGEST_SUPPORT_BANDS = {"PHQ9": {"moderately severe", "severe"}, "GAD7": {"severe"}}


@dataclass(frozen=True)
class Instrument:
    kind: str       # stored in Assessment.kind
    slug: str       # used in URLs
    name: str
    items: tuple
    bands: tuple
    max_score: int


INSTRUMENTS = {
    "PHQ9": Instrument("PHQ9", "phq9", "PHQ-9", tuple(PHQ9_ITEMS), tuple(PHQ9_BANDS), 27),
    "GAD7": Instrument("GAD7", "gad7", "GAD-7", tuple(GAD7_ITEMS), tuple(GAD7_BANDS), 21),
}


def get_instrument(slug):
    """Return the Instrument for a url slug ('phq9'/'gad7') or None."""
    return INSTRUMENTS.get((slug or "").upper())


def band_for(kind, total):
    """Return the band key for a total score."""
    for upper, key in INSTRUMENTS[kind].bands:
        if total <= upper:
            return key
    raise ValueError(f"score {total} out of range for {kind}")


@dataclass(frozen=True)
class ScoreResult:
    total: int
    band: str
    item9: object  # int for PHQ9, None for GAD7


def score_answers(kind, answers):
    """Validate answers (list of ints 0-3, one per item) and score them.

    Raises ValueError if the list is incomplete or has invalid values.
    """
    inst = INSTRUMENTS[kind]
    if not isinstance(answers, (list, tuple)) or len(answers) != len(inst.items):
        raise ValueError("all items must be answered")
    for a in answers:
        if isinstance(a, bool) or not isinstance(a, int) or a not in (0, 1, 2, 3):
            raise ValueError("answers must be whole numbers from 0 to 3")
    total = sum(answers)
    return ScoreResult(total=total, band=band_for(kind, total), item9=answers[8] if kind == "PHQ9" else None)
