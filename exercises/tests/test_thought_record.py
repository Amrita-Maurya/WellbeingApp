"""Tests for exercises/thought_record.py (what is checked and what is saved). No Django needed."""

from exercises import thought_record as tr
from exercises.services import get_exercise

BENIGN = {
    "situation": "  Walking into the exam hall  ",
    "thought": "I will blank out",
    "emotion": "worried",
    "evidence_for": "I blanked once before",
    "evidence_against": "I usually remember more than I expect",
    "alternative_thought": "I can start with what I know",
    "intensity_before": "7",
    "intensity_after": "4",
}


def test_text_fields_are_the_expected_six():
    assert tr.TEXT_FIELDS == (
        "situation", "thought", "emotion", "evidence_for", "evidence_against", "alternative_thought",
    )
    assert tr.INTENSITY_FIELDS == ("intensity_before", "intensity_after")


def test_collect_texts_returns_every_text_field_stripped_in_order():
    assert tr.collect_texts(BENIGN) == [
        "Walking into the exam hall", "I will blank out", "worried", "I blanked once before",
        "I usually remember more than I expect", "I can start with what I know",
    ]


def test_collect_texts_skips_blank_fields():
    assert tr.collect_texts({"situation": "   ", "thought": "", "emotion": "sad"}) == ["sad"]
    assert tr.collect_texts({}) == []


def test_collect_texts_ignores_fields_that_are_never_saved():
    post = dict(BENIGN, note="extra", payload="{}", free_text="more")
    assert "extra" not in tr.collect_texts(post) and "more" not in tr.collect_texts(post)


def test_payload_has_exactly_the_expected_keys():
    assert set(tr.build_payload(BENIGN)) == set(tr.TEXT_FIELDS) | set(tr.INTENSITY_FIELDS)
    assert set(tr.build_payload({})) == set(tr.TEXT_FIELDS) | set(tr.INTENSITY_FIELDS)


def test_payload_values():
    payload = tr.build_payload(BENIGN)
    assert payload["situation"] == "Walking into the exam hall"
    assert payload["intensity_before"] == 7 and payload["intensity_after"] == 4
    assert tr.build_payload({})["situation"] == "" and tr.build_payload({})["intensity_before"] is None


def test_unknown_fields_never_reach_the_payload():
    post = dict(BENIGN, note="secret words", payload="x", free_text="more words", user="1")
    flat = " ".join(str(v) for v in tr.build_payload(post).values())
    assert "secret words" not in flat and "more words" not in flat
    assert set(tr.build_payload(post)) == set(tr.TEXT_FIELDS) | set(tr.INTENSITY_FIELDS)


def test_everything_saved_was_part_of_what_was_checked():
    """The safety rule: saved text is always a part of text that was checked."""
    long_text = "word " * 600
    post = dict(BENIGN, situation=long_text, emotion="e" * 500)
    checked = tr.collect_texts(post)
    for name in tr.TEXT_FIELDS:
        saved = tr.build_payload(post)[name]
        if saved:
            assert any(saved in text for text in checked), name


def test_long_text_is_checked_in_full_but_saved_shortened():
    post = {"situation": "x" * 5000, "emotion": "y" * 500}
    assert tr.collect_texts(post) == ["x" * 5000, "y" * 500]          # checked in full
    payload = tr.build_payload(post)
    assert len(payload["situation"]) == tr.MAX_TEXT_LENGTH
    assert len(payload["emotion"]) == tr.MAX_EMOTION_LENGTH


def test_non_text_values_are_treated_as_blank():
    post = {"situation": ["a", "b"], "thought": None, "emotion": 5}
    assert tr.collect_texts(post) == []
    assert tr.build_payload(post)["situation"] == ""


def test_clean_intensity():
    assert [tr.clean_intensity(v) for v in ("0", "5", "10", 7)] == [0, 5, 10, 7]
    assert [tr.clean_intensity(v) for v in ("-1", "11", "abc", "", None, "3.5")] == [None] * 6


def test_the_library_has_the_seven_steps_the_page_expects():
    """The page shows library step N in panel N, so the order must match."""
    steps = [s.lower() for s in get_exercise("thought-record")["steps"]]
    assert len(steps) == 7
    for index, word in enumerate(["situation", "thought", "feeling", "supports", "not fit", "balanced", "again"]):
        assert word in steps[index], (index, word)
