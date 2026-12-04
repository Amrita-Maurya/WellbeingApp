"""Labelled phrase suite for check_text (pure Python, no database)."""
import pytest

from safety.services import check_text
from safety.tests.cases import MUST_FLAG, MUST_NOT_FLAG


@pytest.mark.parametrize("text", MUST_FLAG)
def test_must_flag(text):
    assert check_text(text).is_crisis, f"MISSED: {text!r}"


@pytest.mark.parametrize("text", MUST_NOT_FLAG)
def test_must_not_flag(text):
    assert not check_text(text).is_crisis, f"FALSE ALARM: {text!r}"


def test_suite_size():
    assert len(MUST_FLAG) >= 30 and len(MUST_NOT_FLAG) >= 30
