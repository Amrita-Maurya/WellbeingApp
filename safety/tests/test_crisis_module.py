"""Task B2: normalisation, shared-function contract, crisis page and button logging."""
import re

import pytest

from safety import content
from safety.services import SafetyResult, _normalise, check_text


# --- normalisation (pure) ---------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("I'm GOING to KILL myself!!!", "im going to kil myself"),
    ("k1ll mys3lf", "kil myself"),
    ("kiiiill   myself", "kil myself"),
    ("ｋｉｌｌ myself", "kil myself"),                 # full-width letters
    ("kill\u200b myself", "kil myself"),              # zero-width character
    ("want 2 die", "want to die"),
    ("3 exams tomorrow", "3 exams tomorow"),          # plain numbers untouched
    (None, ""),
])
def test_normalise(raw, expected):
    assert _normalise(raw) == expected


def test_result_shape_and_truthiness():
    hit, miss = check_text("I want to die"), check_text("lovely weather")
    assert isinstance(hit, SafetyResult) and hit.is_crisis and bool(hit)
    assert not miss.is_crisis and not bool(miss) and miss.matched == []


def test_non_string_input_does_not_crash():
    assert check_text(12345).is_crisis is False
    assert check_text(["I want to die"]).is_crisis is True    # recall bias: still checked


def test_safe_context_does_not_hide_a_real_message():
    assert not check_text("we watched Suicide Squad").is_crisis
    assert check_text("we watched Suicide Squad and now I want to die").is_crisis


def test_every_phrase_matches_itself():
    from safety.phrases import CRISIS_PHRASES
    for phrase in CRISIS_PHRASES:
        assert check_text(phrase).is_crisis, phrase


def test_matched_holds_list_entries_not_user_words():
    res = check_text("blah blah I WANT to DIE!!! blah")
    assert res.matched == ["want to die"]


# --- content file ------------------------------------------------------------------
def test_content_helplines_are_complete_and_numeric():
    assert content.CONTENT_VERSION and content.EMERGENCY_NUMBER == "112"
    for h in content.HELPLINES:
        assert set(h) >= {"name", "display", "tel", "note"}
        assert re.fullmatch(r"\d+", h["tel"])


# --- crisis page ---------------------------------------------------------------------
from safety.models import SafetyEvent  # noqa: E402

pytestmark_db = pytest.mark.django_db


@pytest.mark.django_db
def test_page_shows_b2_content_not_the_old_placeholder(client):
    """Fails if the old project-level templates/safety/crisis.html still shadows this page."""
    html = client.get("/crisis/").content.decode()
    assert "PLACEHOLDER" not in html
    assert 'href="tel:112"' in html and 'href="tel:14416"' in html and 'href="tel:18005990019"' in html
    for h in content.HELPLINES:
        assert h["name"] in html
    assert content.SAFE_BUTTON_LABEL.replace("'", "&#x27;") in html or content.SAFE_BUTTON_LABEL in html
    assert "Need help now?" in html            # base template link is still there


@pytest.mark.django_db
def test_page_has_no_exercise_suggestions_and_no_emoji(client):
    html = client.get("/crisis/").content.decode()
    assert "Suggested for you" not in html and "Recommended" not in html
    assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", html)


@pytest.mark.django_db
def test_page_is_public_without_creating_a_session(client):
    resp = client.get("/crisis/")
    assert resp.status_code == 200 and "sessionid" not in resp.cookies


@pytest.mark.django_db
def test_visit_logs_button_event_for_anonymous(client):
    client.get("/crisis/")
    ev = SafetyEvent.objects.get()
    assert ev.trigger_type == "button" and ev.user is None


@pytest.mark.django_db
def test_visit_logs_button_event_for_logged_in_user_without_consent(client, django_user_model):
    user = django_user_model.objects.create_user("b2user", password="pw-for-tests-123")
    client.force_login(user)                      # no ConsentRecord: crisis page must still open
    assert client.get("/crisis/").status_code == 200
    ev = SafetyEvent.objects.get()
    assert ev.user == user and ev.trigger_type == "button"


@pytest.mark.django_db
def test_button_logging_can_be_switched_off(client, settings):
    settings.SAFETY_LOG_BUTTON_CLICKS = False
    client.get("/crisis/")
    assert SafetyEvent.objects.count() == 0


@pytest.mark.django_db
def test_arriving_from_handle_crisis_does_not_log_a_second_event(client):
    session = client.session
    session["crisis_logged"] = True
    session.save()
    assert client.get("/crisis/").status_code == 200
    assert SafetyEvent.objects.count() == 0       # already logged by handle_crisis
    client.get("/crisis/")                        # a later, separate visit is logged
    assert SafetyEvent.objects.filter(trigger_type="button").count() == 1


@pytest.mark.django_db
def test_prefetch_and_non_get_requests_are_not_logged(client):
    client.get("/crisis/", HTTP_SEC_PURPOSE="prefetch")
    client.head("/crisis/")
    assert SafetyEvent.objects.count() == 0


def test_event_model_never_has_a_text_field():
    assert {f.name for f in SafetyEvent._meta.fields} == {"id", "user", "trigger_type", "created_at"}
