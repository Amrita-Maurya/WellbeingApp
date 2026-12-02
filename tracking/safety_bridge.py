"""Imports Person B's safety module if it is merged; otherwise a fail-closed stub.

SAFETY_AVAILABLE is False when safety.services is missing. In that case the
check-in view refuses to store free-text notes, because nothing has screened them.
"""
import logging

logger = logging.getLogger(__name__)

try:
    from safety.services import check_text, handle_crisis

    SAFETY_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only before B merges
    SAFETY_AVAILABLE = False
    logger.warning("safety.services not found: check-in notes will NOT be stored.")

    def check_text(text):
        return False

    def handle_crisis(request, trigger_type):
        from django.shortcuts import redirect

        return redirect("safety:crisis")


def is_crisis_text(text):
    result = check_text(text)
    return bool(getattr(result, "is_crisis", result))
