"""Soundscape: the optional ambient sounds offered inside Paced breathing and Sleep wind-down.

This is presentation only. Nothing here is stored, and no view, model or URL uses it.
The page asks ``available_sounds()`` which recordings are actually installed, so a sound
whose file is missing is shown as unavailable instead of failing.

To add a recording: put the web-ready MP3 in ``exercises/static/exercises/sounds/`` under
the file name below, and record its source and licence in SOUND_ASSETS.md (project root).
Only recordings whose own source page shows an explicit CC0 licence may be bundled.
"""
from dataclasses import dataclass

SOUNDS_STATIC_DIR = "exercises/sounds/"

# Exercises that offer the Soundscape panel (checked by the templates, not by any view).
SOUNDSCAPE_EXERCISE_SLUGS = ("paced-breathing", "sleep-wind-down")


@dataclass(frozen=True)
class SoundDefinition:
    id: str          # used in the page and the tests
    label: str       # shown on the card
    filename: str    # inside exercises/static/exercises/sounds/
    icon: str        # name in templates/partials/icon.html


SOUNDS = (
    SoundDefinition("rain", "Gentle Rain", "rain.mp3", "rain"),
    SoundDefinition("ocean", "Ocean Waves", "ocean.mp3", "waves"),
    SoundDefinition("birds", "Forest Birds", "birds.mp3", "birds"),
)


def _is_installed(filename: str) -> bool:
    from django.contrib.staticfiles import finders

    try:
        return bool(finders.find(SOUNDS_STATIC_DIR + filename))
    except Exception:
        return False


def available_sounds() -> list[dict]:
    """Every sound as a dict for the template: id, label, icon, available, url ("" if missing)."""
    from django.templatetags.static import static

    result = []
    for sound in SOUNDS:
        installed = _is_installed(sound.filename)
        result.append({
            "id": sound.id,
            "label": sound.label,
            "icon": sound.icon,
            "available": installed,
            "url": static(SOUNDS_STATIC_DIR + sound.filename) if installed else "",
        })
    return result
