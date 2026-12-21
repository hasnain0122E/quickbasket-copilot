"""Ticket triage: sort one customer message (R19 to R23, bonus).

The AI proposes the six fields. Plain Python rules then make sure safety and
legal messages are never under-rated. This module never creates a model.
"""

import re
from typing import Literal

from pydantic import BaseModel

from copilot.safety import mask_pii
from copilot.store import normalize_order_id

SUMMARY_MAX = 120  # R23

# R20: read the same ways as R1 (QB-1017, qb1017, QB 1017, #QB-1009), inside a longer text.
_ORDER_ID_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])#?QB[- ]?[0-9]{4}(?![0-9])", re.IGNORECASE)


class TicketTriage(BaseModel):
    """The answer of triage: exactly six fields with fixed values (R19)."""

    category: Literal[
        "order_status", "refund", "delivery_problem", "product_question", "complaint", "other"
    ]  # R19, R16
    priority: Literal["low", "normal", "high", "urgent"]  # R19
    language: Literal["english", "urdu", "roman_urdu", "mixed"]  # R19
    order_id: str | None = None  # R19, R20: none is the default
    summary: str  # R19, R23
    needs_human: bool  # R19


def fallback_triage(text: str) -> TicketTriage:
    """Give the fixed answer used when the AI's answer is not valid (R19, spec section 5).

    Task 9 only: the order ID and the priority rules (R20 to R23) are added in
    tasks 10 to 12, and `triage_message` (task 13) will pass this through them.
    """
    summary = " ".join(mask_pii(text).split())[:SUMMARY_MAX]  # G7, R23
    return TicketTriage(
        category="other",
        priority="normal",
        language="english",
        order_id=None,
        summary=summary,
        needs_human=True,
    )


def _find_order_id(text: str) -> str | None:
    """Give the first order ID in the message as "QB-1017", or None (R20)."""
    match = _ORDER_ID_IN_TEXT.search(text)  # R20: the first one is used
    if match is None:
        return None
    return normalize_order_id(match.group(0))


def _choose_order_id(ai_value: str | None, text: str) -> str | None:
    """Choose the order ID: the one in the message wins, else none (R20).

    The AI's value is only a hint. An ID that is only in the AI's answer is not trusted.
    """
    return _find_order_id(text)
