"""Template tag and loader for the practice garden.

PRIVACY: this module reads ONLY ``exercise_slug`` and ``created_at`` of the signed-in user's own
exercise sessions. It never selects the payload, moods, helpfulness or any other column, and it
stores nothing.

SAFETY: the garden is hidden (``load_practice`` returns None) for 24 hours after a SafetyEvent,
and whenever the safety lookup cannot be done or anything at all goes wrong. It never touches the
Exercises page, exercise pages, the crisis page or the "Need help now?" link.
"""
import logging

from django import template
from django.apps import apps
from django.utils import timezone

from exercises import practice, services

register = template.Library()
logger = logging.getLogger(__name__)


def load_practice(user):
    """The user's ``practice.Practice`` summary, or None if it must be hidden."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    try:
        if services.safety_quiet_period(user):        # fail closed: hide, do not even read sessions
            return None
        ExerciseSession = apps.get_model("exercises", "ExerciseSession")
        tz = timezone.get_current_timezone()
        rows = ExerciseSession.objects.filter(user=user).values_list("exercise_slug", "created_at")
        pairs = [(slug, practice.to_local_date(when, tz)) for slug, when in rows]
        return practice.summarize(pairs, today=timezone.localdate())
    except Exception:
        logger.warning("Practice garden unavailable; hiding it.", exc_info=True)
        return None


@register.inclusion_tag("exercises/_practice_card.html", takes_context=True)
def practice_card(context):
    """The garden card for the Today and "well done" pages (renders nothing when hidden)."""
    user = context.get("user") or getattr(context.get("request"), "user", None)
    return {"practice": load_practice(user)}
