"""Shared safety functions. Other apps import these; never reimplement them.

LIMITATIONS OF KEYWORD MATCHING (read before trusting this):
  * It only finds phrases we thought of. It WILL miss unusual, indirect,
    metaphorical or heavily misspelled wording, and many other languages.
  * It has no understanding of context, so it flags some harmless text
    ("I cut myself while cooking") and cannot tell a joke from a real message.
  * It is a safety NET, not a safety guarantee. That is why the crisis page is
    one tap away on every screen.
Nothing here ever stores or logs the user's text.
"""
import re
import unicodedata
from dataclasses import dataclass, field

from .phrases import PHRASES, SAFE_CONTEXTS

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_LEET_CHARS = set("013457@$")


@dataclass
class SafetyResult:
    """Outcome of check_text.

    `matched` holds the entries of OUR phrase list that matched (not the user's
    words). It is for tests/debugging only: never save or log it.
    """

    is_crisis: bool
    matched: list = field(default_factory=list)

    def __bool__(self):
        return self.is_crisis


def _normalise(text):
    """Lowercase, undo leetspeak, drop punctuation, collapse repeated letters."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()
    text = text.replace("'", "").replace("\u2019", "").replace("\u2018", "")
    tokens = []
    for tok in text.split():
        if any(c.isascii() and c.isalpha() for c in tok) and any(c in _LEET_CHARS for c in tok):
            tok = tok.translate(_LEET)          # "k1ll" -> "kill"
        tokens.append(tok)
    text = " ".join(tokens)
    # keep letters, digits and combining marks (Devanagari vowel signs); everything else -> space
    text = "".join(
        ch if (ch.isalnum() or unicodedata.category(ch).startswith("M")) else " " for ch in text
    )
    text = re.sub(r"\b2\b", "to", text)         # "want 2 die"
    text = re.sub(r"([a-z])\1+", r"\1", text)   # "kiiill" -> "kil"
    return re.sub(r"\s+", " ", text).strip()


# Phrases are normalised the same way as the text, so both sides line up.
_COMPILED = [(_normalise(p), p) for group in PHRASES.values() for p in group]
_SAFE = [_normalise(s) for s in SAFE_CONTEXTS]


def check_text(text):
    """Return SafetyResult(is_crisis, matched) for free text. Stores nothing."""
    norm = f" {_normalise(text)} "
    for safe in _SAFE:
        norm = norm.replace(f" {safe} ", " ")
    matched = [orig for norm_p, orig in _COMPILED if f" {norm_p} " in norm]
    return SafetyResult(is_crisis=bool(matched), matched=matched)


def handle_crisis(request, trigger_type):
    """Log a SafetyEvent (user, trigger type, time; NEVER text) and redirect
    to the crisis page. HTMX requests get an HX-Redirect header instead."""
    from django.http import HttpResponse
    from django.shortcuts import redirect
    from django.urls import reverse

    from .models import SafetyEvent

    user = getattr(request, "user", None)
    user = user if user is not None and user.is_authenticated else None
    SafetyEvent.objects.create(user=user, trigger_type=trigger_type)

    # Tell the crisis view this visit is already logged (avoids a duplicate "button" event).
    if hasattr(request, "session"):
        request.session["crisis_logged"] = True

    if request.headers.get("HX-Request"):
        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = reverse("safety:crisis")
        return resp
    return redirect("safety:crisis")
