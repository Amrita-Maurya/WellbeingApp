"""ADAPTER between the exercises app and Person B's safety module.

This is the ONLY place in the exercises app that imports ``safety.services``.
It uses the contract functions exactly as agreed:

    safety.services.check_text(text) -> SafetyResult(is_crisis, matched)
    safety.services.handle_crisis(request, trigger_type) -> HttpResponse

FAILS CLOSED. There is deliberately no fallback checker. If the real module
cannot be imported, or a check raises an error, this adapter raises
``SafetyUnavailable``. Views must then save NOTHING and show the "not available
right now" page. It never returns "safe" just because it could not check.

Nothing the user typed is logged here, and ``matched`` is never read or stored.
This file has no Django imports, so it can be tested on its own.
"""

import logging

logger = logging.getLogger(__name__)


class SafetyUnavailable(Exception):
    """The safety check could not be run. Do not save anything the user typed."""


def _load():
    """Return ``(check_text, handle_crisis)`` from the real safety module.

    Raises SafetyUnavailable if the module is not there (for example before
    Person B's code is merged).
    """
    try:
        from safety.services import check_text, handle_crisis
    except ImportError:
        raise SafetyUnavailable("safety.services is not available.") from None
    return check_text, handle_crisis


def is_available() -> bool:
    """True if the real safety module can be imported."""
    try:
        _load()
    except SafetyUnavailable:
        return False
    return True


def any_crisis(texts) -> bool:
    """True if ANY of the given texts is flagged by the real ``check_text``.

    Blank texts are skipped. Each text is checked on its own, exactly as
    submitted. Raises SafetyUnavailable if the module is missing or a check
    fails for any reason (including an unexpected result shape).
    """
    check_text, _ = _load()
    for text in texts:
        if not text:
            continue
        try:
            flagged = bool(check_text(text).is_crisis)
        except Exception as exc:
            # Log only the error type: messages could contain what the user typed.
            logger.error("Safety check failed (%s). Nothing was saved.", type(exc).__name__)
            raise SafetyUnavailable("The safety check could not be completed.") from None
        if flagged:
            return True
    return False


def handle_crisis(request, trigger_type: str):
    """Hand over to the real ``handle_crisis`` and return its response."""
    _, real_handle_crisis = _load()
    return real_handle_crisis(request, trigger_type)
