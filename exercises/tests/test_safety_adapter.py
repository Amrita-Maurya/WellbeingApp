"""Tests for exercises/safety_adapter.py. No Django needed.

The real ``safety.services`` is replaced by tiny test doubles placed in
``sys.modules``. These doubles exist ONLY in tests. The adapter itself has no
fake checker: when the module is missing it must raise, never return "safe".
"""

import logging
import sys
import types
from unittest.mock import patch

import pytest

from exercises import safety_adapter as adapter

SECRET = "something private the user typed"


def fake_modules(check_text, handle_crisis=None):
    """sys.modules entries that make ``from safety.services import ...`` work."""
    services = types.ModuleType("safety.services")
    services.check_text = check_text
    services.handle_crisis = handle_crisis or (lambda request, trigger_type: ("crisis-response", trigger_type))
    return {"safety": types.ModuleType("safety"), "safety.services": services}


def missing_modules():
    """sys.modules entries that make importing safety.services fail."""
    return {"safety": None, "safety.services": None}


def result(is_crisis):
    return types.SimpleNamespace(is_crisis=is_crisis, matched=["never read"])


class LogCapture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


# --- the module is missing: fail closed --------------------------------------

def test_missing_module_is_reported_as_unavailable():
    with patch.dict(sys.modules, missing_modules()):
        assert adapter.is_available() is False


def test_missing_module_never_returns_safe():
    """The key safety property: no module means an error, NOT a False ("safe") answer."""
    with patch.dict(sys.modules, missing_modules()):
        with pytest.raises(adapter.SafetyUnavailable):
            adapter.any_crisis(["a perfectly ordinary sentence"])


def test_missing_module_blocks_handle_crisis_too():
    with patch.dict(sys.modules, missing_modules()):
        with pytest.raises(adapter.SafetyUnavailable):
            adapter.handle_crisis(object(), "keyword")


def test_available_when_module_present():
    with patch.dict(sys.modules, fake_modules(lambda text: result(False))):
        assert adapter.is_available() is True


# --- normal behaviour -----------------------------------------------------------

def test_safe_texts_return_false():
    with patch.dict(sys.modules, fake_modules(lambda text: result(False))):
        assert adapter.any_crisis(["one", "two"]) is False


def test_any_flagged_text_returns_true():
    flag_second = lambda text: result(text == "bad")
    with patch.dict(sys.modules, fake_modules(flag_second)):
        assert adapter.any_crisis(["fine", "bad", "fine again"]) is True


def test_each_text_is_checked_on_its_own_exactly_as_given():
    seen = []

    def check(text):
        seen.append(text)
        return result(False)

    with patch.dict(sys.modules, fake_modules(check)):
        adapter.any_crisis(["first thing", "second thing", "third thing"])
    assert seen == ["first thing", "second thing", "third thing"]


def test_blank_texts_are_skipped_and_empty_list_is_safe():
    seen = []

    def check(text):
        seen.append(text)
        return result(False)

    with patch.dict(sys.modules, fake_modules(check)):
        assert adapter.any_crisis(["", "kept", ""]) is False
        assert adapter.any_crisis([]) is False
    assert seen == ["kept"]


def test_handle_crisis_hands_over_to_the_real_function():
    with patch.dict(sys.modules, fake_modules(lambda text: result(True))):
        assert adapter.handle_crisis("the-request", "keyword") == ("crisis-response", "keyword")


# --- a check that goes wrong: fail closed, leak nothing ---------------------------

def test_failing_check_raises_unavailable_not_safe():
    def broken(text):
        raise RuntimeError("boom " + text)

    with patch.dict(sys.modules, fake_modules(broken)):
        with pytest.raises(adapter.SafetyUnavailable):
            adapter.any_crisis(["hello"])


def test_unexpected_result_shape_raises_unavailable():
    with patch.dict(sys.modules, fake_modules(lambda text: object())):  # no is_crisis
        with pytest.raises(adapter.SafetyUnavailable):
            adapter.any_crisis(["hello"])


def test_failure_does_not_log_or_chain_what_the_user_typed():
    def broken(text):
        raise RuntimeError("could not process: " + text)

    capture = LogCapture()
    adapter.logger.addHandler(capture)
    try:
        with patch.dict(sys.modules, fake_modules(broken)):
            with pytest.raises(adapter.SafetyUnavailable) as info:
                adapter.any_crisis([SECRET])
    finally:
        adapter.logger.removeHandler(capture)

    assert capture.lines, "the failure should be logged (type only)"
    assert all(SECRET not in line for line in capture.lines)
    assert SECRET not in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_matched_phrases_are_never_read():
    class Result:
        is_crisis = True

        @property
        def matched(self):
            raise AssertionError("the adapter must not read 'matched'")

    with patch.dict(sys.modules, fake_modules(lambda text: Result())):
        assert adapter.any_crisis(["x"]) is True
