import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone

from . import integrations, stats
from .forms import CheckInForm
from .models import CheckIn
from .safety_bridge import SAFETY_AVAILABLE, handle_crisis, is_crisis_text


def _htmx_safe(request, response):
    """A 302 would swap the crisis page into an HTMX fragment; use HX-Redirect."""
    if request.headers.get("HX-Request") and response.status_code in (301, 302):
        from django.http import HttpResponse

        out = HttpResponse(status=204)
        out["HX-Redirect"] = response["Location"]
        return out
    return response


@login_required
def check_in(request):
    today = timezone.localdate()
    instance = CheckIn.objects.filter(user=request.user, date=today).first()
    # Must be captured now: ModelForm validation writes cleaned data onto `instance`.
    previous_note = instance.note if instance else ""

    if request.method == "POST":
        form = CheckInForm(request.POST, instance=instance)
        if form.is_valid():
            note = form.cleaned_data["note"]
            crisis = bool(note) and is_crisis_text(note)
            obj = form.save(commit=False)
            obj.user = request.user
            obj.date = today
            if crisis or (note and not SAFETY_AVAILABLE):
                obj.note = previous_note  # unscreened or crisis text is never stored
            try:
                with transaction.atomic():
                    obj.save()
            except IntegrityError:  # double submit raced another request
                return redirect("tracking:check_in")
            if crisis:
                return _htmx_safe(request, handle_crisis(request, "keyword"))
            messages.success(request, "Thanks for checking in.")
            return redirect("tracking:dashboard")
    else:
        form = CheckInForm(instance=instance)

    return render(
        request,
        "tracking/check_in.html",
        {"form": form, "editing": instance is not None, "notes_off": not SAFETY_AVAILABLE},
    )


@login_required
def dashboard(request):
    today = timezone.localdate()
    dates = CheckIn.objects.filter(user=request.user).values_list("date", flat=True)
    this_week, last_week = stats.weekly_averages(request.user, today)
    ctx = {
        "streak": stats.compute_streak(dates, today),
        "this_week": this_week,
        "last_week": last_week,
        "summary": stats.week_summary(this_week, last_week),
        "chart_data": stats.chart_series(request.user, today),
        "assessments": integrations.latest_assessments(request.user),
        "suggestions": integrations.suggested_exercises(request.user),
        "checked_in_today": CheckIn.objects.filter(user=request.user, date=today).exists(),
    }
    return render(request, "tracking/dashboard.html", ctx)
