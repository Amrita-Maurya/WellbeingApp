#!/usr/bin/env python3
"""Turn downloaded original recordings into the small MP3 files the Soundscape plays.

This tool does NOT download anything (Freesound needs a login to download originals) and never
changes or overwrites an original. It reads each original WAV you point it at, writes a web copy
into exercises/static/exercises/sounds/, and prints a ready-to-paste record for SOUND_ASSETS.md.

Before using a recording, open ITS OWN Freesound page and confirm it shows "Creative Commons 0".
Do not assume a whole pack shares one licence.

Usage (needs ffmpeg and ffprobe on your PATH):

    python tools/prepare_soundscape_assets.py \\
        --sound birds=originals/723913__magnesus__forest-birds-ambient-seamless-loop.wav \\
        --sound ocean=originals/<ocean original>.wav \\
        --sound rain=originals/<rain original>.wav:3

A ":N" after the path makes the copy loop smoothly by blending the last N seconds into the first
N seconds (use it for recordings that are not already seamless loops; do not use it on a
recording that is already a seamless loop). The result is N seconds shorter than the original.

Processing: 64 kbps stereo MP3 at 44.1 kHz, loudness-matched (EBU R128, about -23 LUFS) so the
three sounds feel equally loud and the volume slider starts at a comfortable level.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOUNDS_DIR = PROJECT_ROOT / "exercises" / "static" / "exercises" / "sounds"
OUTPUT_NAMES = {"rain": "rain.mp3", "ocean": "ocean.mp3", "birds": "birds.mp3"}


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit("Command failed: %s\n%s" % (" ".join(command), result.stderr[-2000:]))
    return result.stdout


def duration_seconds(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


LOUDNESS = "loudnorm=I=-23:TP=-2:LRA=11"


def make_loop_wav(original, duration, crossfade, folder):
    """Return a WAV that loops smoothly: the last X seconds are blended into the first X seconds.

    Done in separate steps on temporary files (a single filter graph silently drops the blend).
    The result is X seconds shorter than the original.
    """
    x = float(crossfade)
    if duration <= 2 * x + 1:
        sys.exit("The recording (%.1f s) is too short for a %.1f s crossfade." % (duration, x))
    parts = {
        "body": "atrim=start=%s:end=%s,asetpts=PTS-STARTPTS" % (x, duration - x),
        "tail": "atrim=start=%s:end=%s,asetpts=PTS-STARTPTS" % (duration - x, duration),
        "head": "atrim=start=0:end=%s,asetpts=PTS-STARTPTS" % x,
    }
    paths = {}
    for name, audio_filter in parts.items():
        paths[name] = folder / (name + ".wav")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(original), "-af", audio_filter, str(paths[name])])
    blend = folder / "blend.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(paths["tail"]), "-i", str(paths["head"]),
         "-filter_complex", "[0:a][1:a]acrossfade=d=%s:c1=tri:c2=tri[o]" % x, "-map", "[o]", str(blend)])
    looped = folder / "loop.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(paths["body"]), "-i", str(blend),
         "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[o]", "-map", "[o]", str(looped)])
    return looped


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sound", action="append", required=True, metavar="ID=PATH[:SECONDS]",
                        help="ID is rain, ocean or birds. PATH is the original WAV. Optional :SECONDS adds a loop crossfade.")
    args = parser.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit("%s is required but was not found on your PATH." % tool)
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)

    for spec in args.sound:
        if "=" not in spec:
            sys.exit("Use ID=PATH, for example birds=originals/birds.wav")
        sound_id, rest = spec.split("=", 1)
        if sound_id not in OUTPUT_NAMES:
            sys.exit("Unknown sound %r. Choose from: %s" % (sound_id, ", ".join(OUTPUT_NAMES)))
        crossfade = None
        path_text = rest
        if ":" in rest and rest.rsplit(":", 1)[1].replace(".", "", 1).isdigit():
            path_text, crossfade = rest.rsplit(":", 1)
        original = Path(path_text).expanduser().resolve()
        if not original.is_file():
            sys.exit("Original not found: %s" % original)
        if SOUNDS_DIR in original.parents:
            sys.exit("Keep originals outside exercises/static/ so they are never served: %s" % original)

        target = SOUNDS_DIR / OUTPUT_NAMES[sound_id]
        if target.resolve() == original:
            sys.exit("Refusing to overwrite the original.")
        source_seconds = duration_seconds(original)
        with tempfile.TemporaryDirectory() as scratch:
            encode_from = make_loop_wav(original, source_seconds, crossfade, Path(scratch)) if crossfade else original
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(encode_from), "-af", LOUDNESS,
                 "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "64k", "-map_metadata", "-1", str(target)])
        size_kb = target.stat().st_size / 1024
        print("\n== %s -> %s" % (original.name, target.relative_to(PROJECT_ROOT)))
        print("   %.1f s original, %.1f s web copy, %.0f KB" % (source_seconds, duration_seconds(target), size_kb))
        print("   Record this in SOUND_ASSETS.md (fill in the source page details):")
        print("   | %s | %s | <creator> | <title> | <source URL> | CC0 (confirmed on that page) | %s | %s | "
              "64 kbps stereo MP3, loudness-matched%s | sha256 %s |" % (
                  sound_id, OUTPUT_NAMES[sound_id], date.today().isoformat(), original.name,
                  (", %.0f s loop crossfade" % float(crossfade)) if crossfade else "", sha256(target)[:16]))
    print("\nDone. Now update SOUND_ASSETS.md, then run: python -m pytest exercises/tests/test_soundscape.py")


if __name__ == "__main__":
    main()
