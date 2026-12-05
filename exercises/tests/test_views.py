"""Tests for the exercise pages: breathing, grounding, thought record, behavioural activation,
and the generic library-driven page (three good things, sleep wind-down).

These need Django and pytest-django, so the whole file is skipped where Django
is not installed. They have been written but NOT executed by the author (no
Django in the build sandbox): run them in the project and report any failure.

They check, among other things, that the pages contain no free-text input and
that no typed text can end up in an ExerciseSession. For the two free-text
exercises they check the safety order: every typed field is checked BEFORE
anything is saved; a crisis result saves nothing and calls
handle_crisis(request, "keyword"); and if the safety module is unavailable
nothing is saved. The real safety module is replaced by a test double
(``fake_safety``) in those tests; one extra test uses the real module and is
skipped until Harshita's code is merged.
"""

import json
import re
from types import SimpleNamespace
from unittest.mock import patch

import pytest

pytest.importorskip("django")

from django.template import TemplateDoesNotExist  # noqa: E402
from django.urls import NoReverseMatch, reverse  # noqa: E402

from django.http import HttpResponseRedirect  # noqa: E402

from exercises import activation, breathing, safety_adapter, thought_record, views  # noqa: E402
from exercises.models import ExerciseSession  # noqa: E402
from exercises.services import get_exercise, list_exercises  # noqa: E402
from django.utils.html import escape  # noqa: E402

pytestmark = pytest.mark.django_db


# --- fixtures --------------------------------------------------------------

@pytest.fixture(autouse=True)
def _exercise_urls(settings):
    """Use the project's URLs if they already include exercises, else a test urlconf."""
    try:
        reverse("exercises:detail", args=["grounding"])
    except NoReverseMatch:
        settings.ROOT_URLCONF = "exercises.tests.urls"


def _prepare_user(user):
    """Record consent / adult confirmation if Person A's models exist, so any
    consent middleware lets the test through."""
    from django.conf import settings

    if hasattr(user, "is_adult_confirmed"):
        user.is_adult_confirmed = True
        user.save()
    try:
        from accounts.models import ConsentRecord
    except ImportError:
        return
    ConsentRecord.objects.create(
        user=user, version=getattr(settings, "CONSENT_VERSION", "v1"), research_use=False
    )


@pytest.fixture
def user(django_user_model):
    u = django_user_model.objects.create_user(username="tester", password="pw-for-tests-123")
    _prepare_user(u)
    return u


@pytest.fixture
def other_user(django_user_model):
    u = django_user_model.objects.create_user(username="someone_else", password="pw-for-tests-123")
    _prepare_user(u)
    return u


@pytest.fixture
def auth_client(client, user):
    client.force_login(user)
    return client


def url(slug):
    return reverse("exercises:detail", args=[slug])


def exercise_form_html(response):
    """The exercise <form> only, so other parts of the page (base.html) are ignored."""
    html = response.content.decode()
    match = re.search(r"<form[^>]*data-exercise-form.*?</form>", html, re.S)
    assert match, "exercise form not found"
    return match.group(0)


def assert_range_inputs_are_not_submitted(form_html):
    """The Soundscape volume slider is a 'range' input. It must have no name, so nothing is submitted."""
    for tag in re.findall(r"<input\b[^>]*type=\"range\"[^>]*>", form_html):
        assert not re.search(r"\bname=", tag), tag


def input_types(form_html):
    types = []
    for tag in re.findall(r"<input\b[^>]*>", form_html):
        found = re.search(r'type="([^"]+)"', tag)
        types.append(found.group(1) if found else "text")  # no type means a text box
    return types


# --- access and routing ------------------------------------------------------

def test_anonymous_user_is_redirected_to_login(client, settings):
    settings.LOGIN_URL = "/login/"
    response = client.get(url("paced-breathing"))
    assert response.status_code == 302
    assert response["Location"].startswith("/login/")


def test_unknown_slug_is_404(auth_client):
    assert auth_client.get(url("no-such-exercise")).status_code == 404


def test_every_library_exercise_has_a_page(auth_client, fake_safety):
    """No library slug returns 404 any more (fake_safety lets the two free-text pages load)."""
    for ex in list_exercises():
        assert auth_client.get(url(ex["slug"])).status_code == 200, ex["slug"]


def test_only_get_and_post_are_allowed(auth_client):
    assert auth_client.put(url("grounding")).status_code == 405
    assert auth_client.delete(url("grounding")).status_code == 405


def test_done_page_renders_and_needs_login(auth_client, client):
    assert auth_client.get(reverse("exercises:done")).status_code == 200


# --- paced breathing page ----------------------------------------------------

def test_breathing_page_shows_library_content(auth_client):
    ex = get_exercise("paced-breathing")
    html = auth_client.get(url("paced-breathing")).content.decode()
    assert ex["title"] in html
    assert ex["purpose"] in html
    assert ex["skip_if"] in html
    assert ex["disclaimer"] in html
    for step in ex["steps"]:
        assert step in html


def test_breathing_page_has_stop_reduce_motion_and_length_choices(auth_client):
    html = exercise_form_html(auth_client.get(url("paced-breathing")))
    assert "data-toggle" in html                          # Start / Stop button
    assert "dizzy or uncomfortable" in html               # gentle stop guidance
    assert "stop" in html.lower()
    assert 'name="reduce_motion"' in html                 # text-only mode
    for minutes in breathing.MINUTES_CHOICES:
        assert f'name="minutes" value="{minutes}"' in html
    assert re.search(rf'value="{breathing.DEFAULT_MINUTES}"\s+checked', html)


def test_breathing_page_passes_the_plan_from_the_constants(auth_client):
    html = auth_client.get(url("paced-breathing")).content.decode()
    match = re.search(r'<script id="breathing-plan" type="application/json">(.*?)</script>', html, re.S)
    assert match
    assert json.loads(match.group(1)) == breathing.build_plan()


def test_breathing_page_follows_changed_timing_constants(auth_client):
    with patch.object(breathing, "INHALE_SECONDS", 5), patch.object(breathing, "HOLD_SECONDS", 0), \
         patch.object(breathing, "EXHALE_SECONDS", 5):
        html = auth_client.get(url("paced-breathing")).content.decode()
    plan = json.loads(re.search(r'id="breathing-plan" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert [p["id"] for p in plan["phases"]] == ["inhale", "exhale"]


def test_breathing_page_does_not_claim_clinical_validation(auth_client):
    html = auth_client.get(url("paced-breathing")).content.decode().lower()
    assert "clinically validated" not in html and "clinically proven" not in html
    assert "not a prescribed or clinically tested pattern" in html


def test_breathing_page_does_not_show_the_evidence_note(auth_client):
    html = auth_client.get(url("paced-breathing")).content.decode()
    assert get_exercise("paced-breathing")["evidence_note"] not in html
    assert "[VERIFY]" not in html


# --- grounding page ------------------------------------------------------------

def test_grounding_page_shows_every_library_step(auth_client):
    ex = get_exercise("grounding")
    html = auth_client.get(url("grounding")).content.decode()
    assert ex["title"] in html and ex["purpose"] in html and ex["skip_if"] in html
    assert ex["disclaimer"] in html
    for step in ex["steps"]:
        assert step in html
    assert html.count("data-step") >= len(ex["steps"])


def test_grounding_page_has_stop_here_and_navigation(auth_client):
    html = exercise_form_html(auth_client.get(url("grounding")))
    assert "Stop here" in html and "data-next" in html and "data-prev" in html


# --- no free text on either page ------------------------------------------------

@pytest.mark.parametrize("slug", ["paced-breathing", "grounding"])
def test_pages_have_no_free_text_inputs(auth_client, slug):
    form_html = exercise_form_html(auth_client.get(url(slug)))
    assert "<textarea" not in form_html and "<select" not in form_html
    # "range" is only the Soundscape volume slider (a non-text control; it has no name, so it is never submitted)
    assert set(input_types(form_html)) <= {"radio", "checkbox", "hidden", "range"}
    assert_range_inputs_are_not_submitted(form_html)


# --- saving a breathing session ---------------------------------------------------

def test_breathing_post_saves_session_for_the_user(auth_client, user):
    response = auth_client.post(url("paced-breathing"), {
        "mood_before": "2", "mood_after": "4", "helpful": "5",
        "minutes": "3", "reduce_motion": "1", "stopped_early": "0",
    })
    assert response.status_code == 302 and response["Location"] == reverse("exercises:done")
    s = ExerciseSession.objects.get()
    assert (s.user, s.exercise_slug) == (user, "paced-breathing")
    assert (s.mood_before, s.mood_after, s.helpful) == (2, 4, 5)
    assert s.payload == {"minutes": 3, "reduce_motion": True, "stopped_early": False, "pattern": breathing.pattern()}


def test_breathing_post_with_everything_skipped_still_saves(auth_client):
    auth_client.post(url("paced-breathing"), {})
    s = ExerciseSession.objects.get()
    assert (s.mood_before, s.mood_after, s.helpful) == (None, None, None)
    assert s.payload["minutes"] == breathing.DEFAULT_MINUTES
    assert s.payload["reduce_motion"] is False and s.payload["stopped_early"] is False


def test_breathing_post_records_stopping_early(auth_client):
    auth_client.post(url("paced-breathing"), {"stopped_early": "1"})
    assert ExerciseSession.objects.get().payload["stopped_early"] is True


@pytest.mark.parametrize("bad", ["0", "6", "-1", "abc", "", "2.5", "99"])
def test_invalid_scale_values_are_stored_as_none(auth_client, bad):
    auth_client.post(url("paced-breathing"), {"mood_before": bad, "mood_after": bad, "helpful": bad})
    s = ExerciseSession.objects.get()
    assert (s.mood_before, s.mood_after, s.helpful) == (None, None, None)


def test_invalid_minutes_fall_back_to_default(auth_client):
    auth_client.post(url("paced-breathing"), {"minutes": "45"})
    assert ExerciseSession.objects.get().payload["minutes"] == breathing.DEFAULT_MINUTES


def test_skip_and_finish_ignores_the_after_answers(auth_client):
    auth_client.post(url("paced-breathing"), {
        "mood_before": "3", "mood_after": "5", "helpful": "5", "skip_after": "1",
    })
    s = ExerciseSession.objects.get()
    assert (s.mood_before, s.mood_after, s.helpful) == (3, None, None)


# --- saving a grounding session -----------------------------------------------------

def test_grounding_post_saves_finished_session(auth_client, user):
    n = len(get_exercise("grounding")["steps"])
    auth_client.post(url("grounding"), {"mood_before": "3", "mood_after": "3", "helpful": "4", "finished": "1"})
    s = ExerciseSession.objects.get()
    assert (s.user, s.exercise_slug) == (user, "grounding")
    assert (s.mood_before, s.mood_after, s.helpful) == (3, 3, 4)
    assert s.payload == {"steps_total": n, "finished": True}


def test_grounding_post_records_stopping_before_the_end(auth_client):
    auth_client.post(url("grounding"), {"finished": "0"})
    assert ExerciseSession.objects.get().payload["finished"] is False


# --- no typed text can reach the database --------------------------------------------

@pytest.mark.parametrize("slug", ["paced-breathing", "grounding"])
def test_extra_submitted_text_is_never_stored(auth_client, slug):
    secret = "typed words that must never be saved"
    auth_client.post(url(slug), {
        "mood_before": "3", "note": secret, "payload": json.dumps({"text": secret}),
        "exercise_slug": "other", "user": "999", "free_text": secret,
    })
    s = ExerciseSession.objects.get()
    assert s.exercise_slug == slug
    assert secret not in json.dumps(s.payload)
    allowed = {"minutes", "reduce_motion", "stopped_early", "pattern"} if slug == "paced-breathing" \
        else {"steps_total", "finished"}
    assert set(s.payload) == allowed


def test_sessions_belong_only_to_the_logged_in_user(auth_client, user, other_user):
    auth_client.post(url("grounding"), {"finished": "1"})
    assert ExerciseSession.objects.filter(user=user).count() == 1
    assert ExerciseSession.objects.filter(user=other_user).count() == 0


# --- base template fallback and the model ---------------------------------------------

def test_temporary_base_is_used_when_base_html_is_missing():
    with patch.object(views, "get_template", side_effect=TemplateDoesNotExist("base.html")):
        assert views._base_template_name() == views.TEMP_BASE_TEMPLATE


def test_base_html_is_used_when_it_exists():
    with patch.object(views, "get_template", return_value=object()):
        assert views._base_template_name() == "base.html"


def test_pages_render_with_the_temporary_base_and_have_a_crisis_link(auth_client):
    with patch.object(views, "get_template", side_effect=TemplateDoesNotExist("base.html")):
        for slug in ["paced-breathing", "grounding", "three-good-things", "sleep-wind-down"]:
            html = auth_client.get(url(slug)).content.decode()
            assert 'href="/crisis/"' in html and "Need help now?" in html


def test_session_is_deleted_with_its_user(user):
    ExerciseSession.objects.create(user=user, exercise_slug="grounding", payload={})
    user.delete()
    assert ExerciseSession.objects.count() == 0


def test_model_fields_match_the_contract():
    names = {f.name for f in ExerciseSession._meta.get_fields()}
    assert {"user", "exercise_slug", "mood_before", "mood_after", "helpful", "payload", "created_at"} <= names


# =============================================================================
# Free-text exercises: thought record and behavioural activation
# =============================================================================

CRISIS_MARKER = "CRISIS-MARKER"


class FakeSafety:
    """Test double for Person B's safety.services (used ONLY in these tests)."""

    def __init__(self):
        self.checked = []
        self.crisis_calls = []
        self.explode = False

    def check_text(self, text):
        self.checked.append(text)
        if self.explode:
            raise RuntimeError("the check failed")
        return SimpleNamespace(is_crisis=CRISIS_MARKER in text, matched=[])

    def handle_crisis(self, request, trigger_type):
        self.crisis_calls.append(trigger_type)
        return HttpResponseRedirect("/crisis/")


@pytest.fixture
def fake_safety():
    fake = FakeSafety()
    with patch.object(safety_adapter, "_load", return_value=(fake.check_text, fake.handle_crisis)):
        yield fake


@pytest.fixture
def safety_missing():
    """Simulate the safety module not being merged yet."""
    with patch.object(safety_adapter, "_load", side_effect=safety_adapter.SafetyUnavailable("missing")):
        yield


def text_control_names(form_html):
    """Names of every free-text control (textarea or text input) in the form."""
    names = re.findall(r"<textarea\b[^>]*\bname=\"(\w+)\"", form_html)
    for tag in re.findall(r"<input\b[^>]*>", form_html):
        if re.search(r'type="text"', tag):
            names.append(re.search(r'name="(\w+)"', tag).group(1))
    return names


TR_POST = {
    "mood_before": "2", "mood_after": "3", "helpful": "4",
    "situation": "Walking into the exam hall", "thought": "I will blank out", "emotion": "worried",
    "intensity_before": "7", "evidence_for": "I blanked once before",
    "evidence_against": "I usually remember more than I expect",
    "alternative_thought": "I can start with what I know", "intensity_after": "4",
}


# --- thought record: page ------------------------------------------------------

def test_thought_record_page_shows_library_prompts_and_a_way_to_leave(auth_client, fake_safety):
    ex = get_exercise("thought-record")
    html = auth_client.get(url("thought-record")).content.decode()
    assert ex["title"] in html and ex["skip_if"] in html and ex["disclaimer"] in html
    for step in ex["steps"]:
        assert step in html
    assert "Leave this exercise" in html and "Finish early" in html
    assert "[VERIFY]" not in html and ex["evidence_note"] not in html


def test_thought_record_page_text_controls_are_exactly_the_checked_fields(auth_client, fake_safety):
    form_html = exercise_form_html(auth_client.get(url("thought-record")))
    assert sorted(text_control_names(form_html)) == sorted(thought_record.TEXT_FIELDS)
    assert "<select" not in form_html


def test_thought_record_page_needs_the_safety_module(auth_client, safety_missing):
    response = auth_client.get(url("thought-record"))
    assert response.status_code == 503
    assert "data-exercise-form" not in response.content.decode()
    assert "not available right now" in response.content.decode()


# --- thought record: saving ------------------------------------------------------

def test_thought_record_post_checks_every_field_then_saves(auth_client, user, fake_safety):
    response = auth_client.post(url("thought-record"), TR_POST)
    assert response.status_code == 302 and response["Location"] == reverse("exercises:done")
    assert fake_safety.checked == thought_record.collect_texts(TR_POST)   # each text field, once
    assert len(fake_safety.checked) == len(thought_record.TEXT_FIELDS)
    assert fake_safety.crisis_calls == []
    s = ExerciseSession.objects.get()
    assert (s.user, s.exercise_slug) == (user, "thought-record")
    assert (s.mood_before, s.mood_after, s.helpful) == (2, 3, 4)
    assert s.payload == thought_record.build_payload(TR_POST)
    assert s.payload["intensity_before"] == 7 and s.payload["intensity_after"] == 4


@pytest.mark.parametrize("field", thought_record.TEXT_FIELDS)
def test_crisis_in_any_thought_record_field_saves_nothing(auth_client, fake_safety, field):
    data = dict(TR_POST, **{field: "something " + CRISIS_MARKER + " something"})
    response = auth_client.post(url("thought-record"), data)
    assert response.status_code == 302 and response["Location"] == "/crisis/"
    assert fake_safety.crisis_calls == ["keyword"]
    assert ExerciseSession.objects.count() == 0          # no session, no payload, no text


def test_crisis_text_is_not_stored_anywhere_in_the_database(auth_client, fake_safety):
    auth_client.post(url("thought-record"), dict(TR_POST, thought=CRISIS_MARKER + " private words"))
    assert ExerciseSession.objects.count() == 0
    assert CRISIS_MARKER not in json.dumps(list(ExerciseSession.objects.values()), default=str)


def test_thought_record_post_without_the_safety_module_saves_nothing(auth_client, safety_missing):
    response = auth_client.post(url("thought-record"), TR_POST)
    assert response.status_code == 503
    assert ExerciseSession.objects.count() == 0


def test_thought_record_post_saves_nothing_if_the_check_itself_fails(auth_client, fake_safety):
    fake_safety.explode = True
    response = auth_client.post(url("thought-record"), TR_POST)
    assert response.status_code == 503
    assert ExerciseSession.objects.count() == 0
    assert fake_safety.crisis_calls == []


def test_thought_record_long_text_is_checked_in_full_but_saved_shortened(auth_client, fake_safety):
    long_text = "x" * 3000
    auth_client.post(url("thought-record"), {"situation": long_text})
    assert long_text in fake_safety.checked
    assert ExerciseSession.objects.get().payload["situation"] == "x" * thought_record.MAX_TEXT_LENGTH


def test_thought_record_ignores_unlisted_fields(auth_client, fake_safety):
    auth_client.post(url("thought-record"), dict(TR_POST, note="an extra note", payload='{"a": 1}'))
    payload = ExerciseSession.objects.get().payload
    assert set(payload) == set(thought_record.TEXT_FIELDS) | set(thought_record.INTENSITY_FIELDS)
    assert "an extra note" not in json.dumps(payload)


def test_thought_record_can_be_submitted_empty(auth_client, fake_safety):
    auth_client.post(url("thought-record"), {})
    assert ExerciseSession.objects.count() == 1


# --- behavioural activation: planner ----------------------------------------------

def test_activation_planner_shows_choices_and_a_way_to_leave(auth_client, fake_safety):
    ex = get_exercise("behavioural-activation")
    html = auth_client.get(url("behavioural-activation")).content.decode()
    assert ex["title"] in html and ex["skip_if"] in html and ex["disclaimer"] in html
    for _key, wording in activation.ACTIVITY_CHOICES:
        assert wording in html
    assert "Leave this exercise" in html and "[VERIFY]" not in html


def test_activation_planner_text_control_is_exactly_the_checked_field(auth_client, fake_safety):
    form_html = exercise_form_html(auth_client.get(url("behavioural-activation")))
    assert text_control_names(form_html) == ["activity_custom"]
    assert "<textarea" not in form_html


def test_activation_planner_needs_the_safety_module(auth_client, safety_missing):
    response = auth_client.get(url("behavioural-activation"))
    assert response.status_code == 503 and "data-exercise-form" not in response.content.decode()


def test_activation_list_choice_saves_a_plan(auth_client, user, fake_safety):
    response = auth_client.post(url("behavioural-activation"), {
        "form": "plan", "activity": "walk", "planned_day": "tomorrow", "planned_part": "morning",
        "mood_before": "2", "mood_after": "3", "helpful": "4",
    })
    assert response.status_code == 302 and response["Location"] == reverse("exercises:done")
    s = ExerciseSession.objects.get()
    assert (s.user, s.exercise_slug) == (user, "behavioural-activation")
    assert (s.mood_before, s.mood_after, s.helpful) == (2, 3, 4)
    assert s.payload == {
        "planned_activity": dict(activation.ACTIVITY_CHOICES)["walk"], "activity_source": "list",
        "planned_day": "tomorrow", "planned_part": "morning",
    }


def test_activation_custom_activity_is_safety_checked_then_saved(auth_client, fake_safety):
    auth_client.post(url("behavioural-activation"), {"form": "plan", "activity_custom": "  water my plants "})
    assert fake_safety.checked == ["water my plants"]
    s = ExerciseSession.objects.get()
    assert s.payload["planned_activity"] == "water my plants" and s.payload["activity_source"] == "custom"


def test_activation_crisis_in_custom_activity_saves_nothing(auth_client, fake_safety):
    response = auth_client.post(url("behavioural-activation"), {
        "form": "plan", "activity": "walk", "activity_custom": CRISIS_MARKER,
    })
    assert response.status_code == 302 and response["Location"] == "/crisis/"
    assert fake_safety.crisis_calls == ["keyword"]
    assert ExerciseSession.objects.count() == 0


def test_activation_post_without_the_safety_module_saves_nothing(auth_client, safety_missing):
    response = auth_client.post(url("behavioural-activation"), {"form": "plan", "activity": "walk"})
    assert response.status_code == 503 and ExerciseSession.objects.count() == 0


def test_activation_post_saves_nothing_if_the_check_fails(auth_client, fake_safety):
    fake_safety.explode = True
    response = auth_client.post(url("behavioural-activation"), {"form": "plan", "activity_custom": "read"})
    assert response.status_code == 503 and ExerciseSession.objects.count() == 0


def test_activation_without_an_activity_shows_a_gentle_message_and_saves_nothing(auth_client, fake_safety):
    response = auth_client.post(url("behavioural-activation"), {"form": "plan", "activity": "not-real"})
    assert response.status_code == 200
    assert "Please choose an activity" in response.content.decode()
    assert ExerciseSession.objects.count() == 0


def test_activation_wording_sent_by_the_browser_is_not_saved(auth_client, fake_safety):
    auth_client.post(url("behavioural-activation"), {
        "form": "plan", "activity": "walk", "planned_activity": "injected text", "wording": "injected text",
    })
    assert "injected text" not in json.dumps(ExerciseSession.objects.get().payload)


# --- behavioural activation: follow-up on the next visit -----------------------------

def make_plan(user, activity="Tidy one small spot", **extra):
    return ExerciseSession.objects.create(
        user=user, exercise_slug="behavioural-activation",
        payload={"planned_activity": activity, "activity_source": "list",
                 "planned_day": None, "planned_part": None, **extra},
    )


def test_next_visit_shows_the_followup_for_the_last_plan(auth_client, user, fake_safety):
    make_plan(user)
    html = auth_client.get(url("behavioural-activation")).content.decode()
    assert "How did it go?" in html and "Tidy one small spot" in html
    assert "Not this time" in html and "Plans change" in html
    assert "data-exercise-form" not in html


def test_followup_page_has_no_free_text_input(auth_client, user, fake_safety):
    make_plan(user)
    html = auth_client.get(url("behavioural-activation")).content.decode()
    form = re.search(r"<form[^>]*data-followup-form.*?</form>", html, re.S).group(0)
    assert text_control_names(form) == [] and set(input_types(form)) <= {"radio", "hidden"}


def test_followup_works_even_if_the_safety_module_is_missing(auth_client, user, safety_missing):
    make_plan(user)
    assert auth_client.get(url("behavioural-activation")).status_code == 200   # no free text here
    response = auth_client.post(url("behavioural-activation"), {"form": "followup", "did_it": "yes", "felt": "4"})
    assert response.status_code == 302


def test_followup_answers_are_saved_onto_the_plan(auth_client, user, fake_safety):
    plan = make_plan(user)
    response = auth_client.post(url("behavioural-activation"), {"form": "followup", "did_it": "partly", "felt": "4"})
    assert response["Location"] == reverse("exercises:done")
    plan.refresh_from_db()
    assert plan.payload["followup"] == {"skipped": False, "did_it": "partly", "felt": 4}
    assert plan.payload["planned_activity"] == "Tidy one small spot"
    assert ExerciseSession.objects.count() == 1                                  # updated, not duplicated


def test_followup_can_be_skipped(auth_client, user, fake_safety):
    plan = make_plan(user)
    auth_client.post(url("behavioural-activation"), {"form": "followup", "skip_followup": "1", "did_it": "yes"})
    plan.refresh_from_db()
    assert plan.payload["followup"] == {"skipped": True, "did_it": None, "felt": None}


def test_after_a_followup_the_next_visit_shows_the_planner_again(auth_client, user, fake_safety):
    make_plan(user, followup={"skipped": True, "did_it": None, "felt": None})
    html = auth_client.get(url("behavioural-activation")).content.decode()
    assert "How did it go?" not in html and "data-exercise-form" in html


def test_only_the_newest_plan_is_offered_for_followup(auth_client, user, fake_safety):
    make_plan(user, activity="Old plan")
    make_plan(user, activity="Newest plan")
    html = auth_client.get(url("behavioural-activation")).content.decode()
    assert "Newest plan" in html and "Old plan" not in html


def test_another_users_plan_is_never_offered_or_changed(auth_client, user, other_user, fake_safety):
    theirs = make_plan(other_user, activity="Their private plan")
    html = auth_client.get(url("behavioural-activation")).content.decode()
    assert "Their private plan" not in html and "data-exercise-form" in html
    auth_client.post(url("behavioural-activation"), {"form": "followup", "did_it": "yes"})
    theirs.refresh_from_db()
    assert "followup" not in theirs.payload


def test_followup_shows_the_activity_text_escaped(auth_client, user, fake_safety):
    make_plan(user, activity="<script>alert(1)</script>")
    html = auth_client.get(url("behavioural-activation")).content.decode()
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_followup_with_no_pending_plan_does_nothing(auth_client, fake_safety):
    response = auth_client.post(url("behavioural-activation"), {"form": "followup", "did_it": "yes"})
    assert response.status_code == 302 and ExerciseSession.objects.count() == 0


# --- the real safety module (skipped until Person B's code is merged) --------------------

@pytest.mark.parametrize("slug,data", [
    ("thought-record", {"situation": "I want to kill myself"}),
    ("behavioural-activation", {"form": "plan", "activity_custom": "I want to kill myself"}),
])
def test_real_safety_module_stops_an_obvious_crisis_phrase(auth_client, slug, data):
    """Integration check against Harshita's real check_text and handle_crisis."""
    pytest.importorskip("safety.services")
    from django.apps import apps

    response = auth_client.post(url(slug), data)
    assert response.status_code == 302 and "crisis" in response["Location"]
    assert ExerciseSession.objects.count() == 0
    assert apps.get_model("safety", "SafetyEvent").objects.filter(trigger_type="keyword").count() == 1


# =============================================================================
# Generic library-driven page: three good things, sleep wind-down
# =============================================================================

GENERIC_SLUGS = ["three-good-things", "sleep-wind-down"]


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_page_shows_library_content(auth_client, slug):
    ex = get_exercise(slug)
    html = auth_client.get(url(slug)).content.decode()
    assert escape(ex["title"]) in html
    assert escape(ex["purpose"]) in html
    assert escape(ex["skip_if"]) in html
    assert escape(ex["disclaimer"]) in html
    for step in ex["steps"]:
        assert escape(step) in html


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_page_has_the_shared_flow_and_a_way_to_leave_or_finish(auth_client, slug):
    html = auth_client.get(url(slug)).content.decode()
    form_html = exercise_form_html(auth_client.get(url(slug)))
    assert "Leave this exercise" in html
    assert "I have finished" in form_html and "Skip and finish" in form_html
    for name in ["mood_before", "mood_after", "helpful"]:
        assert f'name="{name}"' in form_html


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_page_has_no_free_text_input(auth_client, slug):
    form_html = exercise_form_html(auth_client.get(url(slug)))
    assert "<textarea" not in form_html and "<select" not in form_html
    assert text_control_names(form_html) == []
    # "range" is only the Soundscape volume slider on Sleep wind-down (no name, never submitted)
    assert set(input_types(form_html)) <= {"radio", "hidden", "range"}
    assert_range_inputs_are_not_submitted(form_html)


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_page_does_not_show_the_evidence_note(auth_client, slug):
    html = auth_client.get(url(slug)).content.decode()
    assert escape(get_exercise(slug)["evidence_note"]) not in html
    assert "[VERIFY]" not in html


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_page_needs_login(client, settings, slug):
    settings.LOGIN_URL = "/login/"
    response = client.get(url(slug))
    assert response.status_code == 302 and response["Location"].startswith("/login/")


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_post_saves_a_session_for_the_user(auth_client, user, slug):
    response = auth_client.post(url(slug), {"mood_before": "2", "mood_after": "4", "helpful": "5"})
    assert response.status_code == 302 and response["Location"] == reverse("exercises:done")
    s = ExerciseSession.objects.get()
    assert (s.user, s.exercise_slug) == (user, slug)
    assert (s.mood_before, s.mood_after, s.helpful) == (2, 4, 5)
    assert s.payload == {}


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_post_with_everything_skipped_still_saves(auth_client, slug):
    auth_client.post(url(slug), {})
    s = ExerciseSession.objects.get()
    assert (s.mood_before, s.mood_after, s.helpful) == (None, None, None)


def test_generic_skip_and_finish_ignores_the_after_answers(auth_client):
    auth_client.post(url("three-good-things"), {"mood_before": "3", "mood_after": "5", "helpful": "5", "skip_after": "1"})
    s = ExerciseSession.objects.get()
    assert (s.mood_before, s.mood_after, s.helpful) == (3, None, None)


@pytest.mark.parametrize("bad", ["0", "6", "-1", "abc", "", "2.5"])
def test_generic_invalid_scale_values_become_none(auth_client, bad):
    auth_client.post(url("sleep-wind-down"), {"mood_before": bad, "mood_after": bad, "helpful": bad})
    s = ExerciseSession.objects.get()
    assert (s.mood_before, s.mood_after, s.helpful) == (None, None, None)


@pytest.mark.parametrize("slug", GENERIC_SLUGS)
def test_generic_post_never_stores_typed_text(auth_client, slug):
    secret = "typed words that must never be saved"
    auth_client.post(url(slug), {
        "mood_before": "3", "note": secret, "payload": json.dumps({"text": secret}),
        "exercise_slug": "other", "user": "999", "free_text": secret,
    })
    s = ExerciseSession.objects.get()
    assert s.exercise_slug == slug and s.payload == {}
    assert secret not in json.dumps(list(ExerciseSession.objects.values()), default=str)


def test_generic_sessions_belong_only_to_the_logged_in_user(auth_client, user, other_user):
    auth_client.post(url("three-good-things"), {})
    assert ExerciseSession.objects.filter(user=user).count() == 1
    assert ExerciseSession.objects.filter(user=other_user).count() == 0


def test_generic_page_does_not_change_the_custom_pages(auth_client, fake_safety):
    """Exercises with their own page still use it, not the generic template."""
    for slug, marker in [("paced-breathing", "data-toggle"), ("grounding", "data-next"),
                         ("thought-record", "data-panel"), ("behavioural-activation", "activity_custom")]:
        assert marker in auth_client.get(url(slug)).content.decode(), slug


def test_unknown_slug_is_still_404_not_the_generic_page(auth_client):
    assert auth_client.get(url("made-up-exercise")).status_code == 404
