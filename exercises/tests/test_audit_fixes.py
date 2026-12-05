"""Django tests for the integration fixes: crisis template, duplicate files, privacy wording.

NOT EXECUTED by the author (no Django in the build environment). Run with
``python -m pytest exercises/tests/test_audit_fixes.py``.
"""

import html as htmllib

import pytest

pytest.importorskip("django")

from django.conf import settings  # noqa: E402
from django.template.loader import get_template  # noqa: E402
from django.urls import reverse  # noqa: E402

pytestmark = pytest.mark.django_db


# --- the crisis page Django renders is the safety app's current page ------------------------------

def test_the_crisis_template_comes_from_the_safety_app():
    """A project-level templates/safety/crisis.html would win over the app's page (DIRS is searched first)."""
    origin = get_template("safety/crisis.html").origin.name.replace("\\", "/")
    assert origin.endswith("safety/templates/safety/crisis.html")
    assert not (settings.BASE_DIR / "templates" / "safety").exists()


def test_the_crisis_page_has_the_current_content_and_works_logged_out(client):
    response = client.get(reverse("safety:crisis"))
    html = htmllib.unescape(response.content.decode())
    assert response.status_code == 200
    assert 'class="crisis"' in html and "Call 112" in html and 'href="tel:112"' in html
    assert 'href="tel:14416"' in html and "I'm safe for now" in html
    assert html.count("<main") == 1                         # no nested <main> inside the base template's
    assert "Need help now?" in html                          # the persistent link is still there


# --- duplicate root-level copies of the safety app are gone (and the real app is intact) -------------

def test_project_root_has_no_stray_copies_of_safety_files():
    def _stray(n):
        path = settings.BASE_DIR / n
        if path.is_dir():  # a leftover folder holding only __pycache__ is harmless
            return any(f.suffix != ".pyc" for f in path.rglob("*") if f.is_file())
        return path.exists()

    stray = [n for n in ("__init__.py", "apps.py", "models.py", "phrases.py", "services.py", "urls.py", "views.py",
                         "README_B1.md", "migrations", "tests") if _stray(n)]
    assert stray == []


def test_the_real_safety_app_is_intact():
    app = settings.BASE_DIR / "safety"
    for name in ("services.py", "phrases.py", "models.py", "views.py", "urls.py", "apps.py",
                 "migrations/0001_initial.py", "tests/test_services.py", "templates/safety/crisis.html"):
        assert (app / name).exists(), name


# --- privacy and consent wording ---------------------------------------------------------------------------

def test_privacy_page_discloses_exercise_text_and_its_research_exclusion(client):
    html = client.get(reverse("accounts:privacy")).content.decode().lower()
    assert "thought record" in html and "activity planner" in html
    assert "words you type there are saved" in html
    assert "never included in research data" in html
    assert "deleted with your account" in html
    assert "(including what you write in the thought record or the activity planner)" in html


def test_consent_page_discloses_exercise_text_and_its_research_exclusion(client, django_user_model):
    user = django_user_model.objects.create_user("new_here", password="a-long-unusual-passphrase-42", is_adult_confirmed=True)
    client.force_login(user)
    html = client.get(reverse("accounts:consent")).content.decode().lower()
    assert "thought record" in html and "activity planner" in html
    assert "we also save the words you write there" in html
    assert "never included in research data" in html
