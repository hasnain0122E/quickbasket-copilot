"""Ticket triage: sort one customer message (R19 to R23, bonus).

The AI proposes the six fields. Plain Python rules then make sure safety and
legal messages are never under-rated. This module never creates a model.
"""

from typing import Literal

from pydantic import BaseModel

from copilot.safety import mask_pii

SUMMARY_MAX = 120  # R23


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
