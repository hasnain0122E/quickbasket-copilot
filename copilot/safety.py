"""Safety helpers: hiding personal data (R5).

`check_input` (guardrails G1 to G4) comes in a later feature.
"""

import re

# R5: each pattern uses digit lookarounds so it never matches inside a longer number.
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")  # R5 [EMAIL]
_CARD = re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)")  # R5 [CARD]: 16 digits
_CNIC = re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")  # R5 [CNIC]: 12345-1234567-1
_PHONE = re.compile(r"(?<!\d)(?:\+92[ -]?3\d{2}|03\d{2})[ -]?\d{7}(?!\d)")  # R5 [PHONE]


def mask_pii(text: str) -> str:
    """Replace emails, card numbers, CNICs and phone numbers with labels (R5).

    Everything else in the text stays exactly as it was.
    """
    # R5: applied in this order, so a card is never half hidden as a phone.
    text = _EMAIL.sub("[EMAIL]", text)
    text = _CARD.sub("[CARD]", text)
    text = _CNIC.sub("[CNIC]", text)
    text = _PHONE.sub("[PHONE]", text)
    return text
