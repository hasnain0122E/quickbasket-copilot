"""The customer tickets: when to hand over, and the ticket desk (T1, T2, T4, T5, T7, T10).

The desk keeps its tickets in SQLite. Feature 6 adds the staff side.
"""

import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii
from copilot.store import SUMMARY_MAX, TICKET_CATEGORIES
from copilot.triage import LEGAL_WORDS, PRIORITY_ORDER, SAFETY_WORDS

# T4: why a ticket is made, and its lowest priority.
REASONS = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}
# T3: every status. The first one is for a new ticket.
STATUSES = ("open", "in_progress", "waiting_on_customer", "resolved", "closed")
FINISHED = ("resolved", "closed")  # T7: such a ticket is not used again

CHAT_SUMMARY_MAX = 500  # T2

# T5: the client's phrases for "I want a person", copied from the brief. Do not edit.
PERSON_PHRASES = (
    "human", "real person", "talk to someone", "talk to a person", "customer care", "manager",
    "agent se baat", "insaan se baat", "kisi se baat", "banday se baat",
)  # fmt: skip

_FIELDS = (
    "customer_id", "order_id", "category", "priority", "status", "reason", "summary",
    "chat_summary", "created_at", "updated_at", "staff_reply", "internal_note",
    "sku", "amount", "refund_reason",
)  # fmt: skip
_TABLE = """
CREATE TABLE IF NOT EXISTS tickets (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id TEXT NOT NULL,
    order_id TEXT,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    summary TEXT NOT NULL,
    chat_summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    staff_reply TEXT NOT NULL DEFAULT '',
    internal_note TEXT NOT NULL DEFAULT '',
    sku TEXT,
    amount INTEGER,
    refund_reason TEXT
)
"""


def _whole_words(phrases: tuple[str, ...] | list[str]) -> re.Pattern[str]:
    """Match any of the phrases as whole words, any capitals, extra spaces allowed."""
    parts = [r"\s+".join(re.escape(word) for word in phrase.split()) for phrase in phrases]
    return re.compile(rf"(?<!\w)(?:{'|'.join(parts)})(?!\w)", re.IGNORECASE)


# T4: checked in this order.
_HANDOVER_PATTERNS = (
    ("safety", _whole_words(SAFETY_WORDS)),  # R21
    ("legal", _whole_words(LEGAL_WORDS)),  # R22
    ("asked_for_human", _whole_words(PERSON_PHRASES)),  # T5
)


def detect_handover(text: str) -> str | None:
    """Say why a message must go to our team, or None (T4, T5)."""
    for reason, pattern in _HANDOVER_PATTERNS:
        if pattern.search(text):
            return reason
    return None


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _higher(first: str, second: str) -> str:
    """Return the higher of two priorities."""
    return max(first, second, key=PRIORITY_ORDER.index)


def _refused(error: str) -> dict[str, Any]:
    return {"ok": False, "error": error}


class TicketDesk:
    """The tickets of our customers, saved in one SQLite file (T1)."""

    def __init__(self, db_path: str = ":memory:") -> None:
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        # The backend answers in several threads: one connection, used by one at a time.
        self._database = sqlite3.connect(db_path, check_same_thread=False)
        self._database.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock, self._database:
            self._database.execute(_TABLE)

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make a ticket, or add a note to the open one about the same thing (T2, T4, T7)."""
        clean_summary = " ".join(mask_pii(summary).split())
        if not 1 <= len(clean_summary) <= SUMMARY_MAX:  # T2
            return _refused(f"The summary must have 1 to {SUMMARY_MAX} characters.")
        if reason not in REASONS:
            return _refused(f"The reason {reason!r} is not allowed.")
        if category not in TICKET_CATEGORIES:  # R16
            return _refused(f"The category {category!r} is not allowed.")
        if priority is not None and priority not in PRIORITY_ORDER:  # R16
            return _refused(f"The priority {priority!r} is not allowed.")
        wanted = _higher(REASONS[reason], priority or REASONS[reason])  # T4, T6

        with self._lock:  # T7: finding and making is one step, so two requests make one ticket
            ticket = self._find_open(customer_id, reason, order_id)
            if ticket is not None:
                self._add_to(ticket, reason, clean_summary, wanted, refund)
                return self._made(ticket["ticket_id"], ticket["status"], existing=True)
            now = _now()
            number = self._insert(
                customer_id=customer_id,
                order_id=order_id,
                category=category,
                priority=wanted,
                status=STATUSES[0],
                reason=reason,
                summary=clean_summary,
                chat_summary=mask_pii(chat_summary)[:CHAT_SUMMARY_MAX],  # T2: mask, then cut
                created_at=now,
                updated_at=now,
                **(refund or {}),
            )
            return self._made(f"T-{number:04d}", STATUSES[0], existing=False)

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """Return every field of a ticket (T2), or None."""
        number = ticket_id.strip().upper().removeprefix("T-")
        if not (number.isascii() and number.isdigit()):
            return None
        rows = self._rows("WHERE number = ?", int(number))
        return rows[0] if rows else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return what a customer may see of their own tickets (T10)."""
        shown = ("ticket_id", "status", "summary", "order_id", "staff_reply")
        rows = self._rows("WHERE customer_id = ? ORDER BY number", customer_id)
        return [{name: row[name] for name in shown} for row in rows]

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Add a line to the internal note, which only staff see."""
        with self._lock:
            ticket = self.get(ticket_id)
            if ticket is None:
                return _refused(f"There is no ticket {ticket_id}.")
            line = f"[{_now()}] {mask_pii(text)}"
            note = f"{ticket['internal_note']}\n{line}".strip()
            self._update(ticket["ticket_id"], internal_note=note)
        return {"ok": True}

    def _find_open(
        self, customer_id: str, reason: str, order_id: str | None
    ) -> dict[str, Any] | None:
        """T7: the open ticket for this order, or for this reason without an order."""
        finished = f"status NOT IN ({', '.join('?' * len(FINISHED))})"
        if order_id is not None:
            where, value = "order_id = ?", order_id
        else:
            where, value = "order_id IS NULL AND reason = ?", reason
        rows = self._rows(
            f"WHERE customer_id = ? AND {where} AND {finished} ORDER BY number",
            customer_id, value, *FINISHED,
        )  # fmt: skip
        return rows[0] if rows else None

    def _add_to(
        self,
        ticket: dict[str, Any],
        reason: str,
        summary: str,
        priority: str,
        refund: dict[str, Any] | None,
    ) -> None:
        """T7: add a second handover to an open ticket. Its first reason stays."""
        note = f"{reason}: {summary}"
        if refund is not None:
            note += f" (refund: {refund['sku']}, Rs {refund['amount']}, {refund['refund_reason']})"
        self.add_note(ticket["ticket_id"], note)
        # spec question 4: the priority goes up, never down
        changes: dict[str, Any] = {"priority": _higher(ticket["priority"], priority)}
        if refund is not None and ticket["sku"] is None:
            changes.update(refund)  # spec question 2; question 3: a second one is only a note
        self._update(ticket["ticket_id"], **changes)

    def _made(self, ticket_id: str, status: str, existing: bool) -> dict[str, Any]:
        return {"ok": True, "ticket_id": ticket_id, "status": status, "existing": existing}

    def _rows(self, where: str, *values: Any) -> list[dict[str, Any]]:
        """Read tickets. `where` is always written in this file; values go in as "?"."""
        with self._lock:
            rows = self._database.execute(f"SELECT * FROM tickets {where}", values).fetchall()
        return [
            {"ticket_id": f"T-{row['number']:04d}", **{name: row[name] for name in _FIELDS}}
            for row in rows
        ]

    def _insert(self, **values: Any) -> int:
        """Save a new ticket and return its number."""
        names = [name for name in _FIELDS if name in values]
        marks = ", ".join("?" * len(names))
        with self._lock, self._database:
            done = self._database.execute(
                f"INSERT INTO tickets ({', '.join(names)}) VALUES ({marks})",
                [values[name] for name in names],
            )
        assert done.lastrowid is not None
        return done.lastrowid

    def _update(self, ticket_id: str, **changes: Any) -> None:
        """Save changes to a ticket and its updated time."""
        changes["updated_at"] = _now()
        names = [name for name in _FIELDS if name in changes]
        with self._lock, self._database:
            self._database.execute(
                f"UPDATE tickets SET {', '.join(f'{name} = ?' for name in names)} WHERE number = ?",
                [*(changes[name] for name in names), int(ticket_id.removeprefix("T-"))],
            )
