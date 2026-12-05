"""Soundscape: optional background sounds on Paced breathing and Sleep wind-down only.

These are server-side checks of what the pages contain and what they save. How the player
behaves (play, pause, stop, fades, leaving the page) is tested in js/soundscape.test.mjs,
which test_soundscape_js.py runs when Node.js is installed.
"""
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts.models import ConsentRecord
from exercises import soundscape
from exercises.models import ExerciseSession
from safety.models import SafetyEvent

pytestmark = pytest.mark.django_db
User = get_user_model()

EXERCISES_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = EXERCISES_DIR.parent
SOUNDS_DIR = EXERCISES_DIR / "static" / "exercises" / "sounds"

WITH_SOUNDSCAPE = ["paced-breathing", "sleep-wind-down"]
WITHOUT_SOUNDSCAPE = ["grounding", "thought-record", "behavioural-activation", "three-good-things"]


@pytest.fixture
def auth_client(client):
    user = User.objects.create_user("listener", password="a-long-unusual-passphrase-42", is_adult_confirmed=True)
    ConsentRecord.objects.create(user=user, version="v1", research_use=False)
    client.force_login(user)
    return client


def _page(client, slug):
    response = client.get(reverse("exercises:detail", args=[slug]))
    assert response.status_code == 200, slug
    return response.content.decode()


# --- where the panel appears -----------------------------------------------------------------

@pytest.mark.parametrize("slug", WITH_SOUNDSCAPE)
def test_panel_is_on_breathing_and_sleep_wind_down(auth_client, slug):
    html = _page(auth_client, slug)
    assert "data-soundscape" in html
    assert 'src="/static/exercises/soundscape.js"' in html
    assert ">Soundscape</h3>" in html
    assert "Optional background sounds for your session." in html
    assert "Need help now?" in html          # crisis support is still on the page


@pytest.mark.parametrize("slug", WITHOUT_SOUNDSCAPE)
def test_panel_is_not_on_the_other_exercises(auth_client, slug):
    html = _page(auth_client, slug)
    assert "data-soundscape" not in html and "soundscape.js" not in html


def test_panel_is_not_on_the_library_or_today_pages(auth_client):
    for name in ("exercises:index", "home", "exercises:done"):
        html = auth_client.get(reverse(name)).content.decode()
        assert "data-soundscape" not in html and "soundscape.js" not in html, name


def test_no_separate_soundscape_route_or_seventh_exercise(auth_client):
    from exercises.services import list_exercises

    assert len(list_exercises()) == 6
    assert auth_client.get("/exercises/soundscape/").status_code == 404


# --- what the panel contains -----------------------------------------------------------------

@pytest.mark.parametrize("slug", WITH_SOUNDSCAPE)
def test_panel_has_three_sounds_and_all_controls(auth_client, slug):
    html = _page(auth_client, slug)
    ids = re.findall(r'data-sound="(\w+)"', html)
    labels = re.findall(r'data-label="([^"]+)"', html)
    assert ids == ["rain", "ocean", "birds"]
    assert labels == ["Gentle Rain", "Ocean Waves", "Forest Birds"]
    assert "data-sx-play" in html and "data-sx-stop" in html
    assert re.search(r'type="range"[^>]*data-sx-volume[^>]*value="50"', html)   # a quiet starting level
    assert 'for="sx-volume"' in html and 'role="status"' in html
    assert "Sound is off." in html


@pytest.mark.parametrize("slug", WITH_SOUNDSCAPE)
def test_nothing_can_autoplay_or_load_from_elsewhere(auth_client, slug):
    html = _page(auth_client, slug)
    assert "<audio" not in html.lower() and "autoplay" not in html.lower()
    assert "<source" not in html.lower()
    panel = html[html.index("data-soundscape"):]
    panel = panel[:panel.index("</section>")]
    assert "http://" not in panel and "https://" not in panel
    for src in re.findall(r'data-src="([^"]*)"', panel):
        assert src == "" or src.startswith("/static/exercises/sounds/"), src


def test_javascript_never_plays_on_its_own():
    source = (EXERCISES_DIR / "static/exercises/soundscape.js").read_text(encoding="utf-8")
    assert "autoplay" not in source.lower()
    assert source.count(".play()") == 1, "play() is called from one place, after a button press"
    assert "localStorage" not in source and "sessionStorage" not in source and "fetch(" not in source
    assert "XMLHttpRequest" not in source


@pytest.mark.parametrize("installed", [True, False])
def test_sounds_without_a_file_are_shown_as_unavailable(auth_client, installed):
    with patch("exercises.soundscape._is_installed", return_value=installed):
        html = _page(auth_client, "paced-breathing")
    buttons = re.findall(r"<button[^>]*data-sound=[^>]*>", html)
    assert len(buttons) == 3
    for button in buttons:
        assert (" disabled" in button) is (not installed)
        assert ('data-src="/static/exercises/sounds/' in button) is installed
    assert ("Unavailable" in html) is (not installed)


def test_manifest_only_lists_the_three_agreed_sounds():
    assert [s.id for s in soundscape.SOUNDS] == ["rain", "ocean", "birds"]
    assert set(soundscape.SOUNDSCAPE_EXERCISE_SLUGS) == set(WITH_SOUNDSCAPE)


def test_static_files_exist():
    for name in ("exercises/soundscape.js", "exercises/exercises.css"):
        assert finders.find(name), name


# --- nothing is stored -----------------------------------------------------------------------

@pytest.mark.parametrize("slug", WITH_SOUNDSCAPE)
def test_opening_the_page_writes_nothing(auth_client, slug):
    before = (ExerciseSession.objects.count(), SafetyEvent.objects.count())
    _page(auth_client, slug)
    assert (ExerciseSession.objects.count(), SafetyEvent.objects.count()) == before


@pytest.mark.parametrize("slug", WITH_SOUNDSCAPE)
def test_sound_fields_are_never_saved_in_a_session(auth_client, slug):
    extra = {"sound": "rain", "soundscape": "rain", "volume": "80", "sx-volume": "80", "playing": "1"}
    data = {"mood_before": "3", "skip_after": "1", **extra}
    if slug == "paced-breathing":
        data.update({"minutes": "2", "stopped_early": "0"})
    response = auth_client.post(reverse("exercises:detail", args=[slug]), data)
    assert response.status_code == 302
    session = ExerciseSession.objects.get(exercise_slug=slug)
    assert "rain" not in str(session.payload) and "sound" not in str(session.payload).lower()
    allowed = {"minutes", "reduce_motion", "stopped_early", "pattern"} if slug == "paced-breathing" else set()
    assert set(session.payload) == allowed


# --- the audio files that are bundled --------------------------------------------------------

def test_every_bundled_recording_is_in_the_manifest_and_documented():
    if not SOUNDS_DIR.exists():
        pytest.skip("No recordings are bundled yet (see SOUND_ASSETS.md).")
    manifest = {s.filename for s in soundscape.SOUNDS}
    documentation = (PROJECT_ROOT / "SOUND_ASSETS.md").read_text(encoding="utf-8")
    for path in SOUNDS_DIR.iterdir():
        if path.name.startswith("."):
            continue
        assert path.name in manifest, f"{path.name} is not in exercises/soundscape.py"
        assert path.name in documentation, f"{path.name} is not documented in SOUND_ASSETS.md"
        assert "CC0" in documentation


def test_sound_assets_document_exists_and_names_every_sound():
    documentation = (PROJECT_ROOT / "SOUND_ASSETS.md").read_text(encoding="utf-8")
    for sound in soundscape.SOUNDS:
        assert sound.filename in documentation
