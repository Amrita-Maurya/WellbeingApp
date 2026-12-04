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
- Dashboard "Suggested for you" cards (Trends page) still show title and reason only, with no link (tracking files are Person A's).
- exercises/_temp_base.html and the fallback in views.py are still present (harmless; tests cover them).
- Vendored static files (static/js/htmx.min.js, Chart.js bundle) were not in the MD export; copy them from the real repo.
- Harshita's assessments app and any B2 work were not provided.
- Helpline numbers in safety/templates/safety/crisis.html are marked unverified by Harshita.

## UI update: exercise discovery
- templates/base.html: one `<li>` added (Exercises, `{% url 'exercises:index' %}`) between Check in and Trends.
- templates/home.html: `{% load exercise_tags %}` + `{% exercise_home_sections %}` for signed-in users (welcome, check-in and trends buttons unchanged). accounts/views.py is untouched.
- NEW exercises:index at /exercises/ (login required, GET only): library page listing all six exercises.
- NEW exercises/templatetags/exercise_tags.py: calls services.recommend(user) (max 2 shown, no new rules) and services.list_exercises(); passes only slug, title, purpose, duration to templates (no evidence notes).
- NEW templates: exercises/index.html, _card.html, _home_sections.html; NEW static exercises/cards.css (uses app.css colours, visible focus from app.css, reduced-motion respected).
- States: recommendations shown; no check-in ever -> prompt to check in; otherwise a friendly "no suggestions" note; exercise library always listed; recommender or library errors never break the page.
- NEW tests: exercises/tests/test_discovery.py (not run: Django/pytest unavailable in the build environment).

## UI redesign (design system, dashboard, exercise screens)
Design system: static/css/app.css (sage/teal on warm off-white, white cards with soft borders and shadows, rounded buttons,
one accent used sparingly, visible focus, reduced-motion respected). Old CSS variable names are kept.
- base.html: new header (brand mark, nav pills, always-visible "Need help now?" pill), scrollable mobile nav (no JS),
  aria-current on the active link, `main_class` block. Nav: Today, Check in, Exercises, Progress, Your data, (Research for staff), Log out.
  No Assessments link: assessments/urls.py has no routes yet (placeholder comment left in the nav).
- home.html: dashboard (greeting, today's check-in status, quick actions, Recommended for you, recent activity, gentle reminder).
- exercises: library page with icons, duration, "Suggested for you" label only on the recommender's own suggestions;
  restyled exercise screens; Start/Practice/Reflect stage indicator (exercise-flow.js); grounding progress bar (grounding.js).
- Crisis page (safety/templates/safety/crisis.html, Harshita's placeholder): restyled, large Call 112 and helpline numbers; text and numbers unchanged.
  Removed its nested <main>. Harshita still needs to verify the helpline numbers.
- tracking dashboard: heading/title text "Your trends" -> "Your progress" to match the nav (text only).
- Not changed: models, migrations, views logic, recommender rules, safety flow, research/accounts Python.

## B2, B3, B4 merge (Person B / Harshita)
- REMOVED (identical stray copies of the safety app at the repo root, nothing imported them): `__init__.py`, `apps.py`, `models.py`, `phrases.py`, `services.py`, `urls.py`, `views.py`, `README_B1.md`, `migrations/`, `tests/`.
- REMOVED: `templates/safety/crisis.html` (old project-level placeholder; it shadowed the app's page, because project `templates/` is searched before app templates).
- safety/ (B2): NEW `content.py` (all crisis wording + helplines + version), REPLACED `phrases.py`, `services.py`, `views.py`, `templates/safety/crisis.html` (keeps Person C's styling classes). NEW tests `test_crisis_module.py`, `test_phrases.py`, `cases.py`, `report.py`. `models.py`, `urls.py`, migration and `tests/test_services.py` unchanged. `SAFETY_LOG_BUTTON_CLICKS` is read with a default of True, so settings.py is untouched.
- assessments/ (B3): NEW `models.py` (Assessment: user, kind, answers, `total`, band, item9, created_at; `score` is a read-only alias), `migrations/0001_initial.py` (hand-written), `instruments.py`, `views.py`, `urls.py`, 3 templates, `static/assessments/assessments.css`, tests. Field name is `total` because research/sources.py and tracking/integrations.py use it. Band strings match the research seeder ("moderately severe", with a space).
- templates/base.html: the marked Assessments placeholder comment replaced with one `Questionnaires` nav `<li>`. Nothing else changed.
- docs/SAFETY.md (B4): scope, triggers, logging, limitations, test results, review placeholders.
- NOT changed: accounts/*, tracking/*, research/*, exercises/*, wellbeing/*.
- Heads up for Person A: `seed_demo_data` writes trigger `phq9_item9`, but SafetyEvent uses `item9`, so the research dashboard shows two columns.
- Not verified: Django and pytest were not available when B2-B4 were merged, so the new Django tests have not been run. Run `python -m pytest`.
- Still open: verify helpline numbers (`safety/content.py` LAST_VERIFIED), verify PHQ-9/GAD-7 wording, fill reviewer name in docs/SAFETY.md.
