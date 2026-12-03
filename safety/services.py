"""Shared safety functions. Other apps import these; never reimplement them.

LIMITATION: keyword matching is crude. It misses unusual phrasing and can
flag harmless text. That is why the crisis link is on every page.
"""
import re
from dataclasses import dataclass, field

from django.shortcuts import redirect

from .phrases import CRISIS_PHRASES


@dataclass
class SafetyResult:
    """Outcome of check_text. `matched` is for tests/debugging only and
    must never be saved or logged."""

    is_crisis: bool
    matched: list = field(default_factory=list)

    def __bool__(self):
        return self.is_crisis


def _normalise(text):
    text = (text or "").lower().replace("'", "").replace("\u2019", "")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def check_text(text):
    """Return SafetyResult(is_crisis, matched) for free text. Does not store anything."""
    norm = f" {_normalise(text)} "
    matched = [p for p in CRISIS_PHRASES if f" {p} " in norm or p in norm]
    return SafetyResult(is_crisis=bool(matched), matched=matched)


def handle_crisis(request, trigger_type):
    """Log a SafetyEvent (user + trigger type + time only; NEVER text) and
    redirect to the crisis page. HTMX requests get HX-Redirect."""
    from .models import SafetyEvent

    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    SafetyEvent.objects.create(user=user, trigger_type=trigger_type)

    if request.headers.get("HX-Request"):
        from django.http import HttpResponse
        from django.urls import reverse

        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = reverse("safety:crisis")
        return resp
    return redirect("safety:crisis")
