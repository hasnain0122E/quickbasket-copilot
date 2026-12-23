"""The staff side of the ticket desk (specs/phase2/06-tickets: T3, T11, T12, T13)."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from copilot.store import Store
from copilot.tickets import STATUSES, TicketDesk

REFUND = {"sku": "E-403", "amount": 12500, "refund_reason": "damaged"}
ALLOWED = {
    "open": {"in_progress", "waiting_on_customer", "resolved"},
    "in_progress": {"waiting_on_customer", "resolved"},
    "waiting_on_customer": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}
CHANGES = [(old, new) for old in STATUSES for new in STATUSES]
OLD_TIME = "2026-12-01T10:00:00"


def _sql(db: str, command: str, *values: Any) -> None:
    """Change the test's file directly."""
    database = sqlite3.connect(db)
    with database:
        database.execute(command, values)
    database.close()


def _in_status(db: str, status: str, **fields: Any) -> TicketDesk:
    """Return a desk with ticket T-0001 in a status, last changed long ago."""
    desk = TicketDesk(db)
    desk.create("C-108", "refund_review", "Broken blender", order_id="QB-1008", **fields)
    _sql(db, "UPDATE tickets SET status = ?, updated_at = ?", status, OLD_TIME)
    return desk


@pytest.fixture
def db(tmp_path: Path) -> str:
    """The path of the test's own database file."""
    return str(tmp_path / "desk.db")


@pytest.fixture
def store() -> Store:
    """A store on the day of the examples."""
    return Store(today="2026-12-21")


# T3: statuses


def test_T3_the_table_of_allowed_changes() -> None:
    from copilot.tickets import MOVES

    assert {old: set(new) for old, new in MOVES.items()} == ALLOWED


@pytest.mark.parametrize(("old", "new"), [c for c in CHANGES if c[1] in ALLOWED[c[0]]])
def test_T3a_an_allowed_change_works(db: str, old: str, new: str) -> None:
    desk = _in_status(db, old)
    assert desk.set_status("T-0001", new) == {"ok": True}
    ticket = desk.get("T-0001")
    assert ticket["status"] == new
    assert ticket["updated_at"] > OLD_TIME


@pytest.mark.parametrize(("old", "new"), [c for c in CHANGES if c[1] not in ALLOWED[c[0]]])
def test_T3b_any_other_change_is_refused(db: str, old: str, new: str) -> None:
    desk = _in_status(db, old)
    before = desk.get("T-0001")
    answer = desk.set_status("T-0001", new)
    assert answer["ok"] is False
    assert old in answer["error"]
    assert desk.get("T-0001") == before


def test_T3b_an_unknown_status_or_ticket_is_refused(db: str) -> None:
    desk = _in_status(db, "open")
    assert "done" in desk.set_status("T-0001", "done")["error"]
    assert "T-0099" in desk.set_status("T-0099", "resolved")["error"]
    assert desk.get("T-0001")["status"] == "open"


def test_T3_the_ticket_number_may_be_typed_loosely(db: str) -> None:
    desk = _in_status(db, "open")
    assert desk.set_status(" t-0001 ", "in_progress") == {"ok": True}
    assert desk.get("T-0001")["status"] == "in_progress"


def test_T7_question_5_reopening_is_refused_when_a_newer_ticket_is_open(db: str) -> None:
    desk = _in_status(db, "resolved")
    assert desk.create("C-108", "not_found", "Again", order_id="QB-1008")["ticket_id"] == "T-0002"
    answer = desk.set_status("T-0001", "in_progress")
    assert answer["ok"] is False
    assert "T-0002" in answer["error"]
    assert desk.get("T-0001")["status"] == "resolved"
    assert desk.set_status("T-0001", "closed") == {"ok": True}


# T11: the list and the reply


def test_T11a_urgent_first_then_oldest_first() -> None:
    desk = TicketDesk()
    for number, priority in enumerate(["low", "high", "normal", "urgent", "high", "urgent"], 1):
        desk.create(f"C-{number}", "not_found", "A question", priority=priority)
    # "low" is raised to normal, the lowest priority of the reason (T4)
    listed = [(t["ticket_id"], t["priority"]) for t in desk.open_tickets()]
    assert listed == [
        ("T-0004", "urgent"), ("T-0006", "urgent"), ("T-0002", "high"),
        ("T-0005", "high"), ("T-0001", "normal"), ("T-0003", "normal"),
    ]  # fmt: skip


@pytest.mark.parametrize("status", STATUSES)
def test_T11a_finished_tickets_are_not_listed(db: str, status: str) -> None:
    desk = _in_status(db, status)
    assert len(desk.open_tickets()) == (0 if status in ("resolved", "closed") else 1)


@pytest.mark.parametrize("status", ["open", "in_progress", "waiting_on_customer"])
def test_T11c_a_reply_is_saved_and_the_customer_sees_it(db: str, status: str) -> None:
    desk = _in_status(db, status)
    assert desk.reply("T-0001", "  Your rider is on the way ")["ok"] is True
    assert desk.get("T-0001")["status"] == "waiting_on_customer"
    assert desk.for_customer("C-108")[0]["staff_reply"] == "Your rider is on the way"


def test_T11c_question_4_the_older_reply_goes_to_the_note(db: str) -> None:
    desk = _in_status(db, "open")
    desk.reply("T-0001", "First answer")
    desk.reply("T-0001", "Second answer")
    ticket = desk.get("T-0001")
    assert ticket["staff_reply"] == "Second answer"
    assert "First answer" in ticket["internal_note"]
    assert "Second answer" not in ticket["internal_note"]


def test_T11c_personal_data_in_a_reply_is_hidden(db: str) -> None:
    desk = _in_status(db, "open")
    desk.reply("T-0001", "Call the rider on 0300-1234567")
    assert "0300-1234567" not in desk.get("T-0001")["staff_reply"]


@pytest.mark.parametrize(
    ("status", "text"), [("open", ""), ("open", "  "), ("resolved", "Hi"), ("closed", "Hi")]
)
def test_T11d_a_reply_is_refused(db: str, status: str, text: str) -> None:
    desk = _in_status(db, status)
    before = desk.get("T-0001")
    assert desk.reply("T-0001", text)["ok"] is False
    assert desk.get("T-0001") == before


def test_T11d_an_unknown_ticket_gets_no_reply(db: str) -> None:
    assert "T-0099" in _in_status(db, "open").reply("T-0099", "Hi")["error"]


# T11: refund tickets


def _approve(desk: TicketDesk, store: Store, ticket_id: str = "T-0001") -> dict[str, Any]:
    from copilot.tickets import approve_refund_ticket

    return approve_refund_ticket(desk, store, ticket_id)


def _reject(desk: TicketDesk, reason: str, ticket_id: str = "T-0001") -> dict[str, Any]:
    from copilot.tickets import reject_refund_ticket

    return reject_refund_ticket(desk, ticket_id, reason)


@pytest.mark.parametrize("status", ["open", "in_progress", "waiting_on_customer"])
def test_T11e_approve_pays_and_resolves(db: str, store: Store, status: str) -> None:
    desk = _in_status(db, status, refund=REFUND)
    assert _approve(desk, store) == {"ok": True, "refund_id": "RF-0001", "amount": 12500}
    assert [refund["amount"] for refund in store.list_refunds()] == [12500]
    seen = desk.for_customer("C-108")[0]
    assert seen["status"] == "resolved"
    assert "RF-0001" in seen["staff_reply"]


def test_T11f_not_eligible_any_more_pays_nothing(db: str) -> None:
    desk = _in_status(db, "open", refund=REFUND)
    late = Store(today="2026-12-29")  # day 8 after delivery (R11)
    before = desk.get("T-0001")
    answer = _approve(desk, late)
    assert answer["ok"] is False
    assert "Too late" in answer["error"]
    assert late.list_refunds() == []
    assert desk.get("T-0001") == before


def test_T11g_a_ticket_without_a_refund_is_refused(db: str, store: Store) -> None:
    desk = _in_status(db, "open")
    before = desk.get("T-0001")
    assert _approve(desk, store)["ok"] is False
    assert _reject(desk, "No")["ok"] is False
    assert _approve(desk, store, "T-0099")["ok"] is False
    assert _reject(desk, "No", "T-0099")["ok"] is False
    assert desk.get("T-0001") == before


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_T11g_a_finished_ticket_is_refused(db: str, store: Store, status: str) -> None:
    desk = _in_status(db, status, refund=REFUND)
    assert _approve(desk, store)["ok"] is False
    assert _reject(desk, "No")["ok"] is False
    assert store.list_refunds() == []


def test_T11h_reject_pays_nothing_and_gives_the_reason(db: str) -> None:
    desk = _in_status(db, "open", refund=REFUND)
    assert _reject(desk, "The photo shows no damage")["ok"] is True
    seen = desk.for_customer("C-108")[0]
    assert seen["status"] == "resolved"
    assert "The photo shows no damage" in seen["staff_reply"]


@pytest.mark.parametrize("reason", ["", "   "])
def test_T11h_reject_needs_a_reason(db: str, reason: str) -> None:
    desk = _in_status(db, "open", refund=REFUND)
    assert _reject(desk, reason)["ok"] is False
    assert desk.get("T-0001")["status"] == "open"


def test_T11i_two_approvals_pay_once(db: str, store: Store) -> None:
    desk = _in_status(db, "open", refund=REFUND)
    assert _approve(desk, store)["ok"] is True
    assert _approve(desk, store)["ok"] is False
    assert len(store.list_refunds()) == 1
