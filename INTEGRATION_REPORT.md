# Integration report: Person C (exercises) into the combined project

Baseline: Amrita's code (rebuilt from her MD file) + Harshita's `safety_b1.zip` (safety app only) + Person C exercises app.

## Added (Person C)
- exercises/: library.json, services.py, models.py, views.py, urls.py, breathing.py, thought_record.py, activation.py, safety_adapter.py
- exercises/migrations/0001_initial.py (hand-written to mirror models.py; see "Not verified")
- exercises/templates/exercises/*.html (11), exercises/static/exercises/ (css + 4 js)
- exercises/tests/ (8 test files + urls.py + __init__.py), including NEW test_integration.py

## Added (Harshita, from safety_b1.zip)
- safety/: models.py, services.py, phrases.py, views.py, urls.py, apps.py, migrations/0001_initial.py, templates/safety/crisis.html, tests/, README_B1.md

## Changed or removed
- templates/safety/crisis.html (Amrita's placeholder) REMOVED: a project-level template shadows an app-level one, so Harshita's page would never show.
- safety/ placeholder views/urls/models/apps replaced by Harshita's versions (safety/admin.py kept).
- "[Empty file]" markers in the MD export converted to truly empty files.
- NOT changed: settings.py, root urls.py, base.html, research/*, tracking/*, accounts/*.

## Integration decisions
- settings/urls already register `exercises` and mount `/exercises/`.
- Research: research/sources.py reads only user, exercise_slug, mood_before, mood_after, created_at, so `payload` text is never exported or shown. test_integration.py asserts this.
- Personal export: accounts/export.py auto-discovers ExerciseSession (payload included, own rows only).
- Safety adapter signatures match services.check_text(text).is_crisis and handle_crisis(request, trigger_type). Fail-closed behaviour unchanged.

## Open items
- No exercise index page or nav link exists (not part of the agreed scope); users reach exercises by /exercises/<slug>/.
- Dashboard "Suggested for you" cards show title and reason only (tracking files are Person A's).
- exercises/_temp_base.html and the fallback in views.py are still present (harmless; tests cover them).
- Vendored static files (static/js/htmx.min.js, Chart.js bundle) were not in the MD export; copy them from the real repo.
- Harshita's assessments app and any B2 work were not provided.
- Helpline numbers in safety/templates/safety/crisis.html are marked unverified by Harshita.
