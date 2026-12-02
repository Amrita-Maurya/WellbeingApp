# wellbeing

Self-help wellbeing support website (BTP MVP). Not therapy, not diagnosis, not for emergencies. Adults 18+.

## Run

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env          # sets DEBUG=1 and a dev SECRET_KEY
    python manage.py migrate
    python manage.py createsuperuser   # optional, for /admin/
    python manage.py runserver

## Test

    python -m pytest

## Conventions

- Every model that points at a user uses `on_delete=models.CASCADE`; "Delete my account" relies on it.
- Each app owns its `urls.py` (already mounted in `wellbeing/urls.py`; prefixes: `/tracking/`, `/assessments/`, `/exercises/`, `/research/`).
- Extend `templates/base.html`; add nav links at the marked spot. Never remove the "Need help now?" link.
- Pages a user must reach without consent are listed in `accounts/middleware.py` (`EXEMPT_VIEW_NAMES`).
