"""Template tags for exercise discovery.

``{% exercise_home_sections %}`` (Today page) shows "Recommended for you". It adds no logic
of its own: suggestions come straight from ``exercises.services.recommend`` (at most two are
shown). ``library_cards`` / ``recommended_slugs`` are also used by the Exercises page.

Only title, purpose, duration and slug are ever passed to templates, so evidence notes and
other library fields never reach the page.
"""
import logging

from django import template
from django.apps import apps

from exercises import services

register = template.Library()
logger = logging.getLogger(__name__)

MAX_RECOMMENDATIONS = 2


def card_fields(exercise: dict) -> dict:
    """The only library fields the user-facing cards may show."""
    return {
        "slug": exercise["slug"],
        "title": exercise["title"],
        "purpose": exercise.get("purpose", ""),
        "duration_minutes": exercise.get("duration_minutes"),
    }


def library_cards() -> list[dict]:
    """All exercises as card dicts, in library order. Empty if the library cannot load."""
    try:
        return [card_fields(e) for e in services.list_exercises()]
    except Exception:
        logger.warning("Exercise library could not be loaded for the page.", exc_info=True)
        return []


def recommendations_for(user) -> list[dict]:
    """The recommender's own suggestions (max 2), or [] if it fails. Never recalculated here."""
    try:
        return list(services.recommend(user) or [])[:MAX_RECOMMENDATIONS]
    except Exception:
        logger.warning("Recommender failed while building a page.", exc_info=True)
        return []


def recommended_slugs(user) -> set[str]:
    return {item["slug"] for item in recommendations_for(user) if "slug" in item}


def _has_any_checkin(user) -> bool:
    """True if the user has ever saved a check-in (False if that cannot be told)."""
    try:
        CheckIn = apps.get_model("tracking", "CheckIn")
        return CheckIn.objects.filter(user=user).exists()
    except Exception:
        return False


@register.inclusion_tag("exercises/_home_sections.html", takes_context=True)
def exercise_home_sections(context):
    user = context.get("user") or getattr(context.get("request"), "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return {"show": False}

    by_slug = {card["slug"]: card for card in library_cards()}
    recommendations = []
    for item in recommendations_for(user):
        card = by_slug.get(item.get("slug"), {})
        recommendations.append({
            "slug": item.get("slug"),
            "title": item.get("title") or card.get("title", ""),
            "reason": item.get("reason", ""),
            "duration_minutes": card.get("duration_minutes"),  # from the library, for display only
        })

    return {
        "show": True,
        "recommendations": recommendations,
        "has_checkin": _has_any_checkin(user) if not recommendations else True,
    }
