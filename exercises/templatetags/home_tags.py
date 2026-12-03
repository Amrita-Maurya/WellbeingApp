"""Small, read-only facts for the Today page: today's check-in status and recent exercises.

Reads only the signed-in user's own rows, and only dates and exercise titles (never the
text inside an exercise). Every lookup is defensive: if something is unavailable the page
simply shows less.
"""
import logging

from django import template
from django.apps import apps
from django.utils import timezone

from exercises import services

register = template.Library()
logger = logging.getLogger(__name__)

RECENT_LIMIT = 3


@register.simple_tag(takes_context=True)
def home_summary(context):
    """Dict with checked_in_today, last_checkin (date or None) and recent_sessions."""
    user = context.get("user") or getattr(context.get("request"), "user", None)
    summary = {"checked_in_today": False, "last_checkin": None, "recent_sessions": []}
    if user is None or not getattr(user, "is_authenticated", False):
        return summary

    try:
        CheckIn = apps.get_model("tracking", "CheckIn")
        latest = CheckIn.objects.filter(user=user).order_by("-date").values_list("date", flat=True).first()
        summary["last_checkin"] = latest
        summary["checked_in_today"] = latest == timezone.localdate()
    except Exception:
        logger.info("Check-in status unavailable for the Today page.", exc_info=True)

    try:
        ExerciseSession = apps.get_model("exercises", "ExerciseSession")
        rows = (
            ExerciseSession.objects.filter(user=user)
            .order_by("-created_at", "-id")
            .values_list("exercise_slug", "created_at")[:RECENT_LIMIT]
        )
        for slug, when in rows:
            exercise = services.get_exercise(slug)
            summary["recent_sessions"].append(
                {"title": exercise["title"] if exercise else slug, "when": timezone.localtime(when)}
            )
    except Exception:
        logger.info("Recent exercises unavailable for the Today page.", exc_info=True)

    return summary
