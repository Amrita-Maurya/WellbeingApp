"""Runs the Soundscape player's unit tests (Node's built-in test runner; no packages needed)."""
import shutil
import subprocess
from pathlib import Path

import pytest

JS_TESTS = Path(__file__).resolve().parent / "js" / "soundscape.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed, so the player tests were not run")
def test_soundscape_player_unit_tests_pass():
    result = subprocess.run(["node", "--test", str(JS_TESTS)], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-1000:]
