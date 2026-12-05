"""Views for the exercises app (Task C2).

One URL, ``exercises:detail``, serves each exercise by slug. Exercises with a
custom page are listed in ``_PAGES``; every other exercise in library.json
(today: three good things, sleep wind-down) is shown by the generic,
library-driven page. A slug that is not in the library returns 404.

SAFETY
------
* Paced breathing, grounding and the generic page have NO free-text fields.
  Their payload is built from whitelisted numbers and yes/no flags only (the
  generic page saves an empty payload).
* Thought record and behavioural activation DO take free text. For both, the
  order is always: (1) run every submitted text through the real
  ``safety.services.check_text`` via ``safety_adapter``; (2) if anything is
  flagged, return ``handle_crisis(request, "keyword")`` and save NOTHING;
  (3) only then build the payload and save.
* If the safety module is missing, or a check fails, the adapter raises
  ``SafetyUnavailable``: the page shows "not available right now" (503) and
  nothing is saved. There is no fallback checker.
"""

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.template import TemplateDoesNotExist
from django.template.loader import get_template
from django.views.decorators.http import require_http_methods

from . import activation, breathing, safety_adapter, thought_record
from .models import ExerciseSession
from .services import get_exercise

# Person A's base template is used when it exists; otherwise this temporary one.
TEMP_BASE_TEMPLATE = "exercises/_temp_base.html"


def _base_template_name() -> str:
    """Name of the template the exercise pages extend.

    INTEGRATION: expects Person A's ``base.html`` to define ``{% block title %}``
    and ``{% block content %}``. If it does not exist yet, the temporary base is
    used. Delete ``_temp_base.html`` and this fallback once A's file is merged.
    """
    try:
        get_template("base.html")
    except TemplateDoesNotExist:
        return TEMP_BASE_TEMPLATE
    return "base.html"


def _scale_value(post, name):
    """An integer from 1 to 5 from submitted data, or None if missing or invalid."""
    try:
        value = int(post.get(name, ""))
    except (TypeError, ValueError):
        return None
    return value if 1 <= value <= 5 else None


def _is_checked(post, name) -> bool:
    """True if a checkbox or hidden flag was submitted as on."""
    return post.get(name) in ("1", "on", "true")


def _save_session(request, slug, payload):
    """Save an ExerciseSession from the shared before/after answers.

    Both mood questions and the helpful rating are optional. If the user chose
    "Skip and finish", the after-answers are ignored.
    """
    post = request.POST
    skipped_after = _is_checked(post, "skip_after")
    return ExerciseSession.objects.create(
        user=request.user,
        exercise_slug=slug,
        mood_before=_scale_value(post, "mood_before"),
        mood_after=None if skipped_after else _scale_value(post, "mood_after"),
        helpful=None if skipped_after else _scale_value(post, "helpful"),
        payload=payload,
    )


def _paced_breathing(request, exercise):
    """Paced breathing page (GET) and session saving (POST)."""
    if request.method == "POST":
        payload = {
            "minutes": breathing.clean_minutes(request.POST.get("minutes")),
            "reduce_motion": _is_checked(request.POST, "reduce_motion"),
            "stopped_early": _is_checked(request.POST, "stopped_early"),
            "pattern": breathing.pattern(),
        }
        _save_session(request, exercise["slug"], payload)
        return redirect("exercises:done")

    return render(request, "exercises/breathing.html", {
        "base_template": _base_template_name(),
        "exercise": exercise,
        "plan": breathing.build_plan(),
    })


def _grounding(request, exercise):
    """5-4-3-2-1 grounding page (GET) and session saving (POST)."""
    if request.method == "POST":
        payload = {
            "steps_total": len(exercise["steps"]),
            "finished": _is_checked(request.POST, "finished"),
        }
        _save_session(request, exercise["slug"], payload)
        return redirect("exercises:done")

    return render(request, "exercises/grounding.html", {
        "base_template": _base_template_name(),
        "exercise": exercise,
    })


def _generic(request, exercise):
    """Library-driven page for any exercise without a custom page.

    Shows the title, purpose, skip_if note and steps straight from library.json,
    then the shared optional questions. It has NO free-text field: the steps ask
    the person to think, or write on paper. The saved payload is empty.
    """
    if request.method == "POST":
        _save_session(request, exercise["slug"], {})
        return redirect("exercises:done")

    return render(request, "exercises/generic.html", {
        "base_template": _base_template_name(),
        "exercise": exercise,
    })


def _safety_unavailable(request):
    """Shown instead of a free-text exercise when the safety check cannot run.

    Nothing is saved. The base template still shows the "Need help now?" link.
    """
    return render(
        request, "exercises/unavailable.html",
        {"base_template": _base_template_name()}, status=503,
    )


def _thought_record(request, exercise):
    """Thought record page (GET) and checked saving (POST). Takes free text."""
    if not safety_adapter.is_available():
        return _safety_unavailable(request)

    if request.method == "POST":
        try:
            crisis = safety_adapter.any_crisis(thought_record.collect_texts(request.POST))
        except safety_adapter.SafetyUnavailable:
            return _safety_unavailable(request)
        if crisis:
            # Save nothing at all: no text, no payload, no session.
            return safety_adapter.handle_crisis(request, "keyword")

        _save_session(request, exercise["slug"], thought_record.build_payload(request.POST))
        return redirect("exercises:done")

    return render(request, "exercises/thought_record.html", {
        "base_template": _base_template_name(),
        "exercise": exercise,
        "intensity_values": list(range(11)),
    })


def _latest_session(user, slug):
    """The user's newest session for this exercise, or None."""
    return (
        ExerciseSession.objects.filter(user=user, exercise_slug=slug)
        .order_by("-created_at", "-id")
        .first()
    )


def _render_planner(request, exercise, error=False):
    return render(request, "exercises/activation.html", {
        "base_template": _base_template_name(),
        "exercise": exercise,
        "activities": activation.ACTIVITY_CHOICES,
        "days": activation.DAY_CHOICES,
        "parts": activation.PART_CHOICES,
        "error": error,
    })


def _behavioural_activation(request, exercise):
    """Behavioural activation: a follow-up for the last plan, else a new plan.

    The follow-up has no free text. The planner has one optional text box
    (the custom activity), which is safety-checked before anything is saved.
    """
    slug = exercise["slug"]
    pending = activation.find_pending(_latest_session(request.user, slug))

    # --- follow-up on the last plan (no free text) ---
    if request.method == "POST" and request.POST.get("form") == "followup":
        if pending is not None:
            pending.payload = {**pending.payload, "followup": activation.build_followup(request.POST)}
            pending.save(update_fields=["payload"])
        return redirect("exercises:done")

    if request.method == "GET" and pending is not None:
        return render(request, "exercises/activation_followup.html", {
            "base_template": _base_template_name(),
            "exercise": exercise,
            "pending_activity": pending.payload["planned_activity"],
            "followup_choices": activation.FOLLOWUP_CHOICES,
        })

    # --- planner (has a free-text box, so the safety check must be available) ---
    if not safety_adapter.is_available():
        return _safety_unavailable(request)

    if request.method == "POST":
        custom = activation.custom_activity_text(request.POST)
        try:
            crisis = safety_adapter.any_crisis([custom])
        except safety_adapter.SafetyUnavailable:
            return _safety_unavailable(request)
        if crisis:
            return safety_adapter.handle_crisis(request, "keyword")  # nothing saved

        activity = activation.choose_activity(request.POST)
        if activity is None:
            return _render_planner(request, exercise, error=True)
        payload = activation.build_plan_payload(request.POST, activity)
        _save_session(request, slug, payload)
        return redirect("exercises:done")

    return _render_planner(request, exercise)


# slug -> custom page function. Any other library exercise uses ``_generic``.
_PAGES = {
    "paced-breathing": _paced_breathing,
    "grounding": _grounding,
    "thought-record": _thought_record,
    "behavioural-activation": _behavioural_activation,
}


@login_required
@require_http_methods(["GET", "POST"])
def exercise_detail(request, slug):
    """Show an exercise page, or save the session when the form is submitted."""
    exercise = get_exercise(slug)
    if exercise is None:
        raise Http404("No such exercise.")
    page = _PAGES.get(slug, _generic)   # custom page if there is one, else the generic page
    return page(request, exercise)


@login_required
@require_http_methods(["GET"])
def index(request):
    """Exercise library: every exercise in library.json as a card (title, purpose, duration)."""
    from .templatetags.exercise_tags import library_cards, recommended_slugs

    cards = library_cards()
    suggested = recommended_slugs(request.user)   # the recommender's own output, never recalculated here
    for card in cards:
        card["suggested"] = card["slug"] in suggested

    return render(request, "exercises/index.html", {
        "base_template": _base_template_name(),
        "exercises": cards,
    })


@login_required
@require_http_methods(["GET"])
def practice(request):
    """Practice garden page. Shows a neutral message instead if the garden must be hidden."""
    from .templatetags.practice_tags import load_practice

    return render(request, "exercises/practice.html", {
        "base_template": _base_template_name(),
        "practice": load_practice(request.user),   # None = hidden (safety quiet period or failure)
    })


@login_required
def done(request):
    """Short thank-you page shown after an exercise is saved."""
    return render(request, "exercises/done.html", {"base_template": _base_template_name()})
