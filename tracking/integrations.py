"""Defensive lookups into apps owned by other people. Any failure returns an empty
result, so the dashboard never breaks because B or C's code isn't merged or differs."""
import logging

from django.apps import apps

logger = logging.getLogger(__name__)


def latest_assessments(user):
    """Latest PHQ-9 and GAD-7 rows. ASSUMES Assessment has `kind`, `score`,
    `created_at` (adjust here if B's field names differ)."""
    try:
        Assessment = apps.get_model("assessments", "Assessment")
        rows = Assessment.objects.filter(user=user).order_by("-created_at")
        out = {}
        for key, label in (("phq", "PHQ-9"), ("gad", "GAD-7")):
            row = next((r for r in rows if key in str(r.kind).lower()), None)
            if row:
                out[label] = {"score": row.score, "date": row.created_at}
        return out
    except Exception:
        logger.info("assessments not available for dashboard", exc_info=True)
        return {}


def suggested_exercises(user):
    """Normalise exercises.services.recommend(user) to [{title, reason}]."""
    try:
        from exercises.services import recommend

        items = recommend(user) or []
    except Exception:
        return []
    cards = []
    for it in items:
        get = it.get if isinstance(it, dict) else lambda k, d="": getattr(it, k, d)
        title = get("title", "") or get("name", "")
        if title:
            cards.append({"title": title, "reason": get("reason", "")})
    return cards[:3]
