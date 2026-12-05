"""{% soundscape_panel %}: renders the optional Soundscape panel (see exercises/soundscape.py)."""
from django import template

from exercises import soundscape

register = template.Library()


@register.inclusion_tag("exercises/_soundscape.html")
def soundscape_panel():
    return {"sounds": soundscape.available_sounds()}
