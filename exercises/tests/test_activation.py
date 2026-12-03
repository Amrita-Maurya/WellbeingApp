"""Tests for exercises/activation.py (behavioural activation choices, checking and saving). No Django needed."""

import re
from types import SimpleNamespace

from exercises import activation as act


def test_suggested_activities_are_well_formed():
    ids = [key for key, _ in act.ACTIVITY_CHOICES]
    assert len(ids) == len(set(ids)) >= 4
    for _key, wording in act.ACTIVITY_CHOICES:
        assert wording and len(wording) <= act.MAX_ACTIVITY_LENGTH


def test_suggested_activities_use_gentle_wording_with_no_pain_or_risk():
    banned = r"\b(ice|cold|pain|snap|pinch|shock|burn\w*|hot|run|intense|extreme|cure|treat\w*|diagnos\w*|alcohol|drink alcohol)\b"
    for _key, wording in act.ACTIVITY_CHOICES:
        assert not re.search(banned, wording.lower()), wording


def test_list_choice_saves_our_own_wording():
    text, source = act.choose_activity({"activity": "walk"})
    assert source == "list" and text == dict(act.ACTIVITY_CHOICES)["walk"]


def test_wording_sent_by_the_browser_is_ignored_for_list_choices():
    text, _ = act.choose_activity({"activity": "walk", "activity_text": "something else", "wording": "x"})
    assert text == dict(act.ACTIVITY_CHOICES)["walk"]


def test_unknown_list_id_with_no_custom_text_gives_nothing():
    assert act.choose_activity({"activity": "not-a-real-id"}) is None
    assert act.choose_activity({}) is None
    assert act.choose_activity({"activity_custom": "   "}) is None


def test_custom_text_wins_over_the_list():
    text, source = act.choose_activity({"activity": "walk", "activity_custom": "  water my plants "})
    assert (text, source) == ("water my plants", "custom")


def test_custom_text_is_checked_in_full_but_saved_shortened():
    long_text = "a" * 300
    assert act.custom_activity_text({"activity_custom": long_text}) == long_text      # this is what gets checked
    text, _ = act.choose_activity({"activity_custom": long_text})
    assert len(text) == act.MAX_ACTIVITY_LENGTH and long_text.startswith(text)         # saved part was checked


def test_custom_text_ignores_non_text_values():
    assert act.custom_activity_text({"activity_custom": ["x"]}) == ""
    assert act.custom_activity_text({}) == ""


def test_plan_payload_keys_and_values():
    payload = act.build_plan_payload({"planned_day": "tomorrow", "planned_part": "evening"}, ("Tidy one small spot", "list"))
    assert payload == {
        "planned_activity": "Tidy one small spot", "activity_source": "list",
        "planned_day": "tomorrow", "planned_part": "evening",
    }


def test_plan_payload_rejects_invalid_time_choices():
    payload = act.build_plan_payload({"planned_day": "next year", "planned_part": "<b>x</b>"}, ("x", "custom"))
    assert payload["planned_day"] is None and payload["planned_part"] is None


def test_plan_payload_ignores_other_fields():
    payload = act.build_plan_payload({"note": "words", "payload": "{}"}, ("x", "custom"))
    assert set(payload) == {"planned_activity", "activity_source", "planned_day", "planned_part"}


def test_followup_answers():
    assert act.build_followup({"did_it": "partly", "felt": "4"}) == {"skipped": False, "did_it": "partly", "felt": 4}
    assert act.build_followup({"did_it": "no"}) == {"skipped": False, "did_it": "no", "felt": None}


def test_followup_invalid_values_become_none():
    assert act.build_followup({"did_it": "maybe", "felt": "9"}) == {"skipped": False, "did_it": None, "felt": None}
    assert act.build_followup({"felt": "abc"})["felt"] is None


def test_followup_skip():
    assert act.build_followup({"skip_followup": "1", "did_it": "yes", "felt": "5"}) == {
        "skipped": True, "did_it": None, "felt": None,
    }


def test_followup_has_a_non_judgmental_option_for_not_doing_it():
    labels = dict(act.FOLLOWUP_CHOICES)
    assert "no" in labels and "Not this time" == labels["no"]


def _session(payload):
    return SimpleNamespace(payload=payload)


def test_find_pending():
    plan = _session({"planned_activity": "Tidy one small spot"})
    assert act.find_pending(plan) is plan
    assert act.find_pending(None) is None
    assert act.find_pending(_session({})) is None
    assert act.find_pending(_session(None)) is None
    assert act.find_pending(_session({"planned_activity": "x", "followup": {"skipped": True}})) is None
