from django.conf import settings
from django.shortcuts import render

from . import content
from .models import SafetyEvent


def _is_prefetch(request):
    """Browsers sometimes preload links; that is not a person asking for help."""
    return "prefetch" in (request.headers.get("Sec-Purpose", "") + request.headers.get("Purpose", "")).lower()


def crisis(request):
    """Public crisis page (no login or consent needed).

    If the visitor arrived by clicking "Need help now?" (not through
    handle_crisis, which already logged an event) we log a "button" event:
    trigger type, time and user only, never any text. Turn this off with
    SAFETY_LOG_BUTTON_CLICKS = False in settings (default: on).
    """
    already_logged = False
    if hasattr(request, "session"):
        # pop() on a missing key does not create a session or cookie for anonymous visitors
        already_logged = bool(request.session.pop("crisis_logged", False))

    if (
        request.method == "GET"
        and not already_logged
        and not _is_prefetch(request)
        and getattr(settings, "SAFETY_LOG_BUTTON_CLICKS", True)
    ):
        user = request.user if request.user.is_authenticated else None
        SafetyEvent.objects.create(user=user, trigger_type="button")

    return render(request, "safety/crisis.html", content.page_context())
