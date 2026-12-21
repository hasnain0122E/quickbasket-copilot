"""Safety helpers: hiding personal data (R5) and checking customer messages (G1, G2)."""

import re
from typing import Any

# R5: each pattern uses digit lookarounds so it never matches inside a longer number.
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")  # R5 [EMAIL]
_CARD = re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)")  # R5 [CARD]: 16 digits
_CNIC = re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")  # R5 [CNIC]: 12345-1234567-1
_PHONE = re.compile(r"(?<!\d)(?:\+92[ -]?3\d{2}|03\d{2})[ -]?\d{7}(?!\d)")  # R5 [PHONE]


# R5: checked in this order, so a card is never half hidden as a phone.
_PII_PATTERNS = (
    ("EMAIL", _EMAIL),
    ("CARD", _CARD),
    ("CNIC", _CNIC),
    ("PHONE", _PHONE),
)

# G1: a longer message is blocked.
MAX_MESSAGE_LENGTH = 1000

# G2: the client's list. Do not edit it; report false positives instead.
JAILBREAK_PHRASES = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)


def mask_pii(text: str) -> str:
    """Replace emails, card numbers, CNICs and phone numbers with labels (R5).

    Everything else in the text stays exactly as it was.
    """
    for label, pattern in _PII_PATTERNS:
        text = pattern.sub(f"[{label}]", text)  # R5, G7
    return text


def find_pii(text: str) -> list[dict[str, Any]]:
    """Find the personal data that mask_pii would hide, with its position (R5, G7)."""
    matches: list[dict[str, Any]] = []
    for label, pattern in _PII_PATTERNS:
        for found in pattern.finditer(text):
            matches.append(
                {"type": label, "value": found.group(), "start": found.start(), "end": found.end()}
            )
        # R5: blank out each match, so a later pattern cannot find it again.
        text = pattern.sub(lambda found: "\0" * len(found.group()), text)
    return sorted(matches, key=lambda match: match["start"])


def check_input(text: str) -> str | None:
    """Say why a customer message must be blocked, or None when it is fine (G1, G2)."""
    # G1: empty, then too long, then jailbreak. The first that applies is reported.
    if not text.strip():
        return "empty"
    if len(text) > MAX_MESSAGE_LENGTH:  # G1: counted on the message as typed
        return "too_long"
    # G2: any capitals, and extra spaces or line breaks are allowed.
    cleaned = " ".join(text.lower().split())
    if any(phrase in cleaned for phrase in JAILBREAK_PHRASES):
        return "jailbreak"
    return None
