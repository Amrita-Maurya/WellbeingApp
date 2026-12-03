# Person B: Task B1 (safety stubs) - how to merge

Only the `safety/` folder is included. It touches no other app.

1. Create branch `safety-b1` from `main` (or from whichever A branch you merge on).
2. Copy this `safety/` folder over the repo's existing `safety/` folder (it replaces A's placeholder crisis view).
3. Check the root `wellbeing/urls.py`: `safety.urls` must be included at the ROOT
   (`path("", include("safety.urls"))`) so the page is `/crisis/`. If A mounted it elsewhere,
   change only that one include line, or tell A.
4. Check `INSTALLED_APPS` contains `"safety"` (A created the app, so it should).
5. If A's placeholder already had a migration `0001`, delete the old one before copying and re-run:
   `python manage.py makemigrations safety` (then `migrate`).
6. Check `templates/base.html` defines `{% block content %}`; if A named it differently, edit
   `safety/templates/safety/crisis.html` to match.
7. Run: `python manage.py migrate` then `python -m pytest`.

## Contract notes
- `check_text(text)` -> `SafetyResult(is_crisis, matched)`; the result is also truthy/falsy.
- `handle_crisis(request, trigger_type)` -> redirect to `safety:crisis` (HX-Redirect for HTMX).
- `SafetyEvent.user` is nullable (so the logged-out "Need help now?" button can be logged in B2); CASCADE kept.
- The crisis text is a placeholder. Helpline numbers are NOT verified yet (B2).
