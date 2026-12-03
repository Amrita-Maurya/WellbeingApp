"""Tests for exercises/library.json and the loader in exercises/services.py.

These tests need no database. Besides checking the loader, they guard the
content rules: gentle wording, no medical claims, no pain/shock exercises,
and a disclaimer on every exercise.
"""

import json
import re

import pytest

from exercises import services

EXPECTED_SLUGS = [
    "paced-breathing",
    "grounding",
    "thought-record",
    "behavioural-activation",
    "three-good-things",
    "sleep-wind-down",
]

# Evidence notes that have been verified by the research chat. Every other
# exercise must still carry [VERIFY]. Update this when more notes arrive.
VERIFIED_EVIDENCE_NOTES = {
    "paced-breathing": (
        "Slow paced breathing: modest, mixed evidence for stress/anxiety in adults "
        "(meta-analyses, moderate bias risk; one large placebo-controlled RCT found "
        "no added benefit); our 4-4-6 hold pattern is not directly tested; not a treatment."
    ),
}

# Notes updated from the research chat but still awaiting independent checking
# of the underlying reference: exact text, and they must keep [VERIFY].
PENDING_VERIFICATION_NOTES = {
    "grounding": (
        "5-4-3-2-1 sensory grounding: very limited direct evidence (one small uncontrolled "
        "student study; grounding generally lacks formal efficacy trials); related mindfulness "
        "research is not proof for this exercise; general self-help only, not treatment. [VERIFY]"
    ),
    "thought-record": (
        "Thought record (CBT): no verified trial of a stand-alone self-guided thought record; "
        "one large app RCT found no added benefit from its cognitive-restructuring module. "
        "Broader CBT evidence is for full programmes. Reflective tool, not therapy. [VERIFY]"
    ),
    "behavioural-activation": (
        "Behavioural activation planner: therapist-delivered BA has moderate-certainty evidence in clinical depression; evidence for unguided digital planners is limited (small pilots, high attrition); not a treatment. [VERIFY]"
    ),
    "three-good-things": (
        "Three Good Things: an early online RCT found benefits, but later replications found no advantage over placebo; broader gratitude research shows small, mixed effects. Offered as a brief reflection activity, not treatment. [VERIFY]"
    ),
    "sleep-wind-down": (
        "Sleep wind-down: no direct trial of a simple self-guided routine; related sleep-hygiene and relaxation evidence is mostly subjective, heterogeneous or from clinical samples, and a general-adult app trial found no group difference. Not a treatment for insomnia. [VERIFY]"
    ),
}

# Words we do not want anywhere in user-facing text (checked as whole words).
MEDICAL_CLAIM_WORDS = r"\b(cure|cures|cured|treat|treats|treatment|diagnos\w*|heal|heals|guarantee\w*|proven)\b"
PAIN_OR_SHOCK_WORDS = r"\b(ice|cold|pain|snap|pinch|shock|sting\w*|burn\w*)\b"


def _user_facing_text(ex: dict) -> str:
    """Join every piece of text a user could see for one exercise."""
    parts = [
        ex["title"],
        ex["purpose"],
        ex["when_to_use"],
        ex["skip_if"],
        ex["disclaimer"],
        *ex["steps"],
    ]
    return " ".join(parts).lower()


def test_version_string_present():
    assert services.get_library_version()


def test_version_is_first_key_in_json():
    with open(services.LIBRARY_PATH, encoding="utf-8") as f:
        data = json.load(f)
    assert next(iter(data)) == "version"


def test_list_exercises_has_the_six_expected_slugs_in_order():
    assert [e["slug"] for e in services.list_exercises()] == EXPECTED_SLUGS


def test_get_exercise_returns_matching_exercise():
    ex = services.get_exercise("grounding")
    assert ex["slug"] == "grounding"
    assert ex["steps"]


def test_get_exercise_unknown_slug_returns_none():
    assert services.get_exercise("does-not-exist") is None


def test_callers_cannot_change_the_cached_library():
    ex = services.get_exercise("grounding")
    ex["title"] = "changed"
    ex["steps"].clear()
    again = services.get_exercise("grounding")
    assert again["title"] != "changed"
    assert again["steps"]

    services.list_exercises().clear()
    assert len(services.list_exercises()) == 6


@pytest.mark.parametrize("ex", services.list_exercises(), ids=lambda e: e["slug"])
class TestEachExercise:
    def test_has_all_required_fields(self, ex):
        for field in services.REQUIRED_FIELDS:
            assert field in ex and ex[field], f"{ex['slug']}: empty or missing {field}"

    def test_duration_is_a_positive_int(self, ex):
        assert isinstance(ex["duration_minutes"], int) and ex["duration_minutes"] > 0

    def test_tags_are_valid_and_not_empty(self, ex):
        assert ex["tags"]
        assert set(ex["tags"]) <= services.VALID_TAGS

    def test_disclaimer_says_not_a_replacement_for_professional_help(self, ex):
        text = ex["disclaimer"].lower()
        assert "professional help" in text and "not replace" in text

    def test_evidence_note_is_verified_text_or_marked_for_verification(self, ex):
        if ex["slug"] in VERIFIED_EVIDENCE_NOTES:
            assert ex["evidence_note"] == VERIFIED_EVIDENCE_NOTES[ex["slug"]]
            assert "[VERIFY]" not in ex["evidence_note"]
        elif ex["slug"] in PENDING_VERIFICATION_NOTES:
            assert ex["evidence_note"] == PENDING_VERIFICATION_NOTES[ex["slug"]]
            assert "[VERIFY]" in ex["evidence_note"]
        else:
            assert "[VERIFY]" in ex["evidence_note"]

    def test_no_medical_claims(self, ex):
        assert not re.search(MEDICAL_CLAIM_WORDS, _user_facing_text(ex))
        note = ex["evidence_note"].lower()
        for disclaimer in ("not a treatment", "not treatment"):  # disclaimers, not claims
            note = note.replace(disclaimer, "")
        assert not re.search(MEDICAL_CLAIM_WORDS, note)

    def test_no_pain_or_shock_sensations(self, ex):
        assert not re.search(PAIN_OR_SHOCK_WORDS, _user_facing_text(ex))


def test_paced_breathing_steps_do_not_hardcode_timings():
    """Timings are configurable constants in the UI, so the text must not fix them."""
    steps = " ".join(services.get_exercise("paced-breathing")["steps"])
    assert not re.search(r"\d+\s*(s|sec|secs|second|seconds)\b", steps.lower())


# --- validation of malformed libraries -----------------------------------

def _valid_exercise(**overrides):
    ex = {
        "slug": "x",
        "title": "X",
        "purpose": "p",
        "when_to_use": "w",
        "duration_minutes": 1,
        "steps": ["a"],
        "skip_if": "s",
        "evidence_note": "e [VERIFY]",
        "tags": ["low_mood"],
        "disclaimer": "d",
    }
    ex.update(overrides)
    return ex


def test_validate_accepts_a_good_library():
    services._validate({"version": "v", "exercises": [_valid_exercise()]})


@pytest.mark.parametrize(
    "library",
    [
        {"exercises": [_valid_exercise()]},  # no version
        {"version": "v", "exercises": []},  # no exercises
        {"version": "v", "exercises": [_valid_exercise(tags=["bogus"])]},
        {"version": "v", "exercises": [_valid_exercise(steps=[])]},
        {"version": "v", "exercises": [_valid_exercise(steps=[""])]},
        {"version": "v", "exercises": [_valid_exercise(), _valid_exercise()]},  # duplicate slug
    ],
)
def test_validate_rejects_bad_libraries(library):
    with pytest.raises(ValueError):
        services._validate(library)


def test_validate_rejects_missing_field():
    ex = _valid_exercise()
    del ex["skip_if"]
    with pytest.raises(ValueError):
        services._validate({"version": "v", "exercises": [ex]})
