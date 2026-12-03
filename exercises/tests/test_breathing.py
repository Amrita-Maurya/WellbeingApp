"""Tests for the breathing timing and plan (exercises/breathing.py). No Django needed."""

import json
from unittest.mock import patch

import pytest

from exercises import breathing


def test_default_pattern_is_4_4_6():
    assert breathing.pattern() == {"inhale": 4, "hold": 4, "exhale": 6}


def test_default_phases_in_order_with_labels():
    phases = breathing.get_phases()
    assert [p["id"] for p in phases] == ["inhale", "hold", "exhale"]
    assert [p["seconds"] for p in phases] == [4, 4, 6]
    assert [p["label"] for p in phases] == ["Breathe in", "Hold", "Breathe out"]


def test_cycle_is_14_seconds_by_default():
    assert breathing.cycle_seconds() == 14


def test_cycles_for_each_allowed_length():
    # 60/14 = 4.3, 120/14 = 8.6, 180/14 = 12.9
    assert [breathing.cycles_for(m) for m in (1, 2, 3)] == [4, 9, 13]


def test_default_length_is_an_allowed_choice():
    assert breathing.DEFAULT_MINUTES in breathing.MINUTES_CHOICES
    assert all(1 <= m <= 3 for m in breathing.MINUTES_CHOICES)


def test_timing_is_configurable_through_the_constants():
    with patch.object(breathing, "INHALE_SECONDS", 5), \
         patch.object(breathing, "HOLD_SECONDS", 0), \
         patch.object(breathing, "EXHALE_SECONDS", 5):
        assert [p["id"] for p in breathing.get_phases()] == ["inhale", "exhale"]  # no hold step
        assert breathing.cycle_seconds() == 10                                    # 6 breaths a minute
        assert breathing.cycles_for(1) == 6
        assert breathing.pattern() == {"inhale": 5, "hold": 0, "exhale": 5}
        assert breathing.build_plan()["cycles"]["2"] == 12


@pytest.mark.parametrize("bad", [(0, 4, 6), (4, -1, 6), (4, 4, 0), (4.5, 4, 6)])
def test_unusable_timings_are_rejected(bad):
    inhale, hold, exhale = bad
    with patch.object(breathing, "INHALE_SECONDS", inhale), \
         patch.object(breathing, "HOLD_SECONDS", hold), \
         patch.object(breathing, "EXHALE_SECONDS", exhale):
        with pytest.raises(ValueError):
            breathing.get_phases()


def test_cycles_for_is_never_below_one():
    with patch.object(breathing, "INHALE_SECONDS", 90), patch.object(breathing, "EXHALE_SECONDS", 90):
        assert breathing.cycles_for(1) == 1


@pytest.mark.parametrize("case", [("1", 1), ("2", 2), ("3", 3), (2, 2)])
def test_clean_minutes_accepts_allowed_values(case):
    value, expected = case
    assert breathing.clean_minutes(value) == expected


@pytest.mark.parametrize("value", [None, "", "abc", "0", "4", "-1", "99", "2.5"])
def test_clean_minutes_falls_back_to_default(value):
    assert breathing.clean_minutes(value) == breathing.DEFAULT_MINUTES


def test_plan_has_what_the_page_needs_and_is_json_safe():
    plan = breathing.build_plan()
    assert set(plan) == {"phases", "cycle_seconds", "minutes_choices", "default_minutes", "cycles", "pattern"}
    assert set(plan["cycles"]) == {"1", "2", "3"}
    json.dumps(plan)  # must serialise for json_script


def test_phase_labels_are_gentle_plain_words():
    for label in breathing.PHASE_LABELS.values():
        assert label and len(label.split()) <= 3
