"""ALL crisis-page wording and helpline data lives in this ONE file.

A reviewer (guide / counselling cell) only needs to read and edit THIS file.
Bump CONTENT_VERSION whenever the wording changes.

TODO before submission (Person B):
  * VERIFY every helpline number yourself, then set LAST_VERIFIED.
    The numbers below were written from memory.
  * Fill in REVIEWED_BY once someone has read the wording.
Other apps (e.g. assessments) read HELPLINES from here, so numbers are
stored in exactly one place.
"""

CONTENT_VERSION = "crisis-content-v1"
LAST_VERIFIED = None   # e.g. "2026-12-10" after you have checked each number
REVIEWED_BY = None     # e.g. "Name, role, 2026-12-10"

EMERGENCY_NUMBER = "112"
EMERGENCY_LABEL = "Emergency number in India"

# name, number as shown, number for tel: links (digits only), short description
HELPLINES = [
    {"name": "Tele-MANAS", "display": "14416", "tel": "14416",
     "note": "National tele-mental health helpline"},
    {"name": "KIRAN", "display": "1800-599-0019", "tel": "18005990019",
     "note": "National mental health helpline"},
]

PAGE_TITLE = "You are not alone"

ACKNOWLEDGEMENT = (
    "It sounds like you may be going through something very painful right now. "
    "Reaching out, even just by being here, matters, and you deserve support."
)

IMMEDIATE_HEADING = "If you are in immediate danger"
IMMEDIATE_TEXT = (
    "Please call {number} now, or ask someone near you to call for you. "
    "If you think you might act on thoughts of harming yourself, please do not wait."
)
IMMEDIATE_BUTTON = "Call {number}"

HELPLINE_HEADING = "Talk to someone now"
HELPLINE_INTRO = "You do not have to know exactly what to say. You can simply tell them how you are feeling."

TRUSTED_PERSON = (
    "Please also try to reach someone you trust, such as a friend, a family member, "
    "a hostel warden, or your university counsellor, and let them know how you are feeling. "
    "You do not have to be alone with this."
)

SAFE_BUTTON_LABEL = "I'm safe for now"

FOOTNOTE = (
    "This website is a self-help tool. It is not an emergency service "
    "and cannot respond to you in real time."
)


def page_context():
    """Everything the crisis template needs, so no wording is hard-coded in HTML."""
    return {
        "page_title": PAGE_TITLE,
        "acknowledgement": ACKNOWLEDGEMENT,
        "emergency_number": EMERGENCY_NUMBER,
        "emergency_label": EMERGENCY_LABEL,
        "immediate_heading": IMMEDIATE_HEADING,
        "immediate_text": IMMEDIATE_TEXT.format(number=EMERGENCY_NUMBER),
        "immediate_button": IMMEDIATE_BUTTON.format(number=EMERGENCY_NUMBER),
        "helpline_heading": HELPLINE_HEADING,
        "helpline_intro": HELPLINE_INTRO,
        "helplines": HELPLINES,
        "trusted_person": TRUSTED_PERSON,
        "safe_button_label": SAFE_BUTTON_LABEL,
        "footnote": FOOTNOTE,
    }
