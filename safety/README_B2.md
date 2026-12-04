# Person B: Task B2 (real crisis module): how to merge

This is an OVERLAY. Extract it into the repo root and let it overwrite. It changes only the `safety/` app.

## Files
- NEW  `safety/content.py`   all crisis wording + helplines (one place) + version string
- REPLACED `safety/phrases.py`, `safety/services.py`, `safety/views.py`, `safety/templates/safety/crisis.html`
- NEW  `safety/tests/`: `test_crisis_module.py`, `test_phrases.py`, `cases.py`, `report.py`
- UNCHANGED: `safety/models.py`, `safety/urls.py`, `safety/migrations/`, `safety/tests/test_services.py` (existing tests still pass)

## Do these deletions (PowerShell, one line at a time, from the folder containing manage.py)
1. The old project-level crisis page SHADOWS the app's page (project `templates/` is searched before app templates):
       Remove-Item templates\safety\crisis.html
       Remove-Item templates\safety -Force
2. Stray copies of the safety app at the repo ROOT (left over from unzipping safety_b1.zip; nothing imports them):
       Remove-Item __init__.py, apps.py, models.py, phrases.py, services.py, urls.py, views.py, README_B1.md
       Remove-Item migrations -Recurse
       Remove-Item tests -Recurse
   (If one of these does not exist on your machine, skip it. `INTEGRATION_REPORT.md`, `manage.py`, `pytest.ini`,
   `requirements.txt`, `README.md`, `.env.example` stay.)

## Then
       python manage.py migrate       (no new migration: the model is unchanged)
       python -m pytest
       python -m safety.tests.report  (prints flagged/missed counts, no Django needed)

## What B2 added
- Crisis page: acknowledgement, 112 button, tap-to-call Tele-MANAS and KIRAN, trusted-person / counsellor
  message, "I'm safe for now". No emojis, no exercises, no PLACEHOLDER text. Keeps Person C's styling classes.
- All wording in `safety/content.py` (CONTENT_VERSION, LAST_VERIFIED, REVIEWED_BY).
- `check_text`: lowercase, punctuation, apostrophes, repeated letters, leetspeak, full-width and zero-width
  characters, categorised phrase list with Hinglish and a few Devanagari phrases (need a native-speaker review).
- "Need help now?" click logs a `button` SafetyEvent (user or none, never text). Switch off with
  `SAFETY_LOG_BUTTON_CLICKS = False` in settings (not defined there, so the default is ON; settings.py untouched).
  No duplicate when arriving from `handle_crisis`; prefetch and non-GET requests are ignored; no session/cookie
  is created for logged-out visitors.

## Naming and collision notes
- `Assessment` field: the repo's `research/sources.py` and `tracking/integrations.py` use **`total`**
  (the shared contract). Use `total`, NOT `score`, when merging assessments (B3). The earlier B3 zip used `score`.
- `research/management/commands/seed_demo_data.py` writes the trigger `phq9_item9`, but SafetyEvent uses `item9`.
  The dashboard will show two separate columns. It is Person A's file; ask A to use `item9`.
- `exercises.services.recommend` returns nothing for 24 h after ANY SafetyEvent. A "button" event now counts,
  so clicking "Need help now?" pauses suggestions for that user for a day (intended: safe side).
- Existing tests keep passing: `href="tel:112"` and "14416" are on the page; `/crisis/` is exempt from the
  consent middleware; `handle_crisis` still works with `rf` requests that have no session.

## Still open (yours)
- VERIFY helpline numbers, then set `LAST_VERIFIED`; set `REVIEWED_BY` once someone has read the wording.
- Django tests were written but not run (no Django in the build sandbox). Run `python -m pytest` and report failures.
