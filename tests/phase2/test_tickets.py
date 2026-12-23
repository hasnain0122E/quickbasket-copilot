"""Ticket desk and handover tests (specs/phase2/05-customer-agent: T2, T4, T5, T7, T10)."""

from pathlib import Path
from typing import Any

import pytest

PEOPLE = [
    "human", "real person", "talk to someone", "talk to a person", "customer care", "manager",
    "agent se baat", "insaan se baat", "kisi se baat", "banday se baat",
]  # fmt: skip


def _desk(db_path: str = ":memory:") -> Any:
    from copilot.tickets import TicketDesk

    return TicketDesk(db_path)


def _detect(text: str) -> str | None:
    from copilot.tickets import detect_handover

    return detect_handover(text)


REFUND = {"sku": "E-403", "amount": 12500, "refund_reason": "damaged"}


# T4, T5: when to hand over


def test_T4_the_reasons_and_their_priorities() -> None:
    from copilot.tickets import REASONS

    assert REASONS == {
        "not_found": "normal",
        "asked_for_human": "normal",
        "refund_review": "high",
        "safety": "urgent",
        "legal": "high",
        "chat_flagged": "high",
        "tool_error": "normal",
    }


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("The kettle gave a SHOCK!", "safety"),
        ("My wakeel will call you", "legal"),
        ("I want to talk to a person", "asked_for_human"),
        ("Where is my order?", None),
        ("", None),
    ],
)
def test_T4a_the_reason_of_a_message(text: str, reason: str | None) -> None:
    assert _detect(text) == reason


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Get me a manager, there is smoke and my lawyer knows", "safety"),
        ("Get me a manager or I go to the police", "legal"),
    ],
)
def test_T4b_safety_comes_first_then_legal(text: str, reason: str) -> None:
    assert _detect(text) == reason


@pytest.mark.parametrize("phrase", PEOPLE)
def test_T5a_every_phrase_counts_with_capitals_and_spaces(phrase: str) -> None:
    assert _detect(f"please, {phrase}!") == "asked_for_human"
    assert _detect(phrase.upper().replace(" ", "   ")) == "asked_for_human"


@pytest.mark.parametrize("text", ["Your management is fine", "This is inhumane", "shocked"])
def test_T5a_parts_of_words_do_not_count(text: str) -> None:
    assert _detect(text) is None


# T2: a new ticket


def test_T2_a_new_ticket_has_every_field() -> None:
    desk = _desk()
    made = desk.create("C-108", "refund_review", "Blender", "refund", None, "QB-1008", "chat", REFUND)
    assert made == {"ok": True, "ticket_id": "T-0001", "status": "open", "existing": False}
    ticket = desk.get("T-0001")
    times = ticket.pop("created_at"), ticket.pop("updated_at")
    assert all(times)
    assert ticket == {
        "ticket_id": "T-0001",
        "customer_id": "C-108",
        "order_id": "QB-1008",
        "category": "refund",
        "priority": "high",
        "status": "open",
        "reason": "refund_review",
        "summary": "Blender",
        "chat_summary": "chat",
        "staff_reply": "",
        "internal_note": "",
        "sku": "E-403",
        "amount": 12500,
        "refund_reason": "damaged",
    }
    assert desk.get("T-0002") is None


@pytest.mark.parametrize(("given", "kept"), [(None, "normal"), ("low", "normal"), ("urgent", "urgent")])
def test_T6_the_higher_priority_is_kept(given: str | None, kept: str) -> None:
    desk = _desk()
    ticket_id = desk.create("C-101", "not_found", "Question", priority=given)["ticket_id"]
    assert desk.get(ticket_id)["priority"] == kept


@pytest.mark.parametrize(
    "wrong",
    [
        {"summary": "  "},
        {"summary": "x" * 201},
        {"reason": "bored"},
        {"category": "food"},
        {"priority": "huge"},
    ],
)
def test_T2_wrong_values_are_refused(wrong: dict[str, str]) -> None:
    desk = _desk()
    result = desk.create(**{"customer_id": "C-101", "reason": "legal", "summary": "Hi", **wrong})
    assert result["ok"] is False
    assert result["error"]
    assert desk.for_customer("C-101") == []


def test_T2_personal_data_is_hidden_and_the_chat_summary_is_cut() -> None:
    desk = _desk()
    desk.create("C-101", "legal", "Call 0300-1234567", chat_summary="0300-1234567 " + "a" * 600)
    ticket = desk.get("T-0001")
    assert ticket["summary"] == "Call [PHONE]"
    assert ticket["chat_summary"].startswith("[PHONE] a")
    assert len(ticket["chat_summary"]) == 500


def test_T1_tickets_are_still_there_after_a_restart(tmp_path: Path) -> None:
    path = str(tmp_path / "new-folder" / "test.db")
    _desk(path).create("C-101", "legal", "First")
    again = _desk(path)
    assert again.get("T-0001")["summary"] == "First"
    assert again.create("C-102", "legal", "Second")["ticket_id"] == "T-0002"


# T7: one open ticket per order, or per reason without an order


@pytest.mark.parametrize("order_id", ["QB-1001", None])
def test_T7a_a_second_handover_adds_a_note(order_id: str | None) -> None:
    desk = _desk()
    desk.create("C-101", "not_found", "First", order_id=order_id)
    again = desk.create("C-101", "not_found", "Second", order_id=order_id)
    assert again == {"ok": True, "ticket_id": "T-0001", "status": "open", "existing": True}
    ticket = desk.get("T-0001")
    assert ticket["summary"] == "First"
    assert "Second" in ticket["internal_note"]


def test_T7a_the_same_order_with_another_reason_is_the_same_ticket() -> None:
    desk = _desk()
    desk.create("C-101", "not_found", "First", order_id="QB-1001")
    assert desk.create("C-101", "legal", "Second", order_id="QB-1001")["existing"] is True


@pytest.mark.parametrize(
    "other",
    [
        {"customer_id": "C-102"},
        {"order_id": "QB-1002"},
        {"order_id": None},
        {"order_id": None, "reason": "legal"},
    ],
)
def test_T7b_something_else_is_a_new_ticket(other: dict[str, Any]) -> None:
    desk = _desk()
    first = {"customer_id": "C-101", "reason": "not_found", "summary": "x", "order_id": "QB-1001"}
    desk.create(**first)
    assert desk.create(**{**first, **other})["ticket_id"] == "T-0002"


@pytest.mark.parametrize(
    ("status", "same"),
    [("in_progress", True), ("waiting_on_customer", True), ("resolved", False), ("closed", False)],
)
def test_T7b_only_an_open_ticket_is_used_again(tmp_path: Path, status: str, same: bool) -> None:
    import sqlite3

    path = tmp_path / "test.db"
    desk = _desk(str(path))
    desk.create("C-101", "legal", "First")
    with sqlite3.connect(path) as database:  # status changes come in Feature 6
        database.execute("UPDATE tickets SET status = ?", (status,))
    database.close()
    assert desk.create("C-101", "legal", "Second")["existing"] is same


def test_T7_question_2_a_refund_is_added_to_the_open_ticket() -> None:
    desk = _desk()
    desk.create("C-108", "not_found", "Late", order_id="QB-1008")
    desk.create("C-108", "refund_review", "Refund", order_id="QB-1008", refund=REFUND)
    ticket = desk.get("T-0001")
    assert (ticket["sku"], ticket["amount"], ticket["refund_reason"]) == ("E-403", 12500, "damaged")
    assert ticket["reason"] == "not_found"  # question 4: the first reason stays


def test_T7_question_3_a_second_refund_only_goes_in_the_note() -> None:
    desk = _desk()
    desk.create("C-108", "refund_review", "Refund", order_id="QB-1008", refund=REFUND)
    bulbs = {"sku": "E-404", "amount": 2400, "refund_reason": "damaged"}
    desk.create("C-108", "refund_review", "Refund", order_id="QB-1008", refund=bulbs)
    ticket = desk.get("T-0001")
    assert (ticket["sku"], ticket["amount"]) == ("E-403", 12500)
    assert "E-404" in ticket["internal_note"]
    assert "2400" in ticket["internal_note"]


def test_T7_question_4_the_priority_goes_up_but_never_down() -> None:
    desk = _desk()
    desk.create("C-101", "not_found", "Late", order_id="QB-1001")
    desk.create("C-101", "safety", "Smoke", order_id="QB-1001")
    assert desk.get("T-0001")["priority"] == "urgent"
    desk.create("C-101", "not_found", "Late again", order_id="QB-1001")
    assert desk.get("T-0001")["priority"] == "urgent"


# T10: what the customer sees


def test_T10a_customers_see_only_their_own_tickets_without_the_note() -> None:
    desk = _desk()
    desk.create("C-101", "legal", "Mine", order_id="QB-1001")
    desk.create("C-102", "legal", "Not mine")
    assert desk.add_note("T-0001", "secret note") == {"ok": True}
    assert desk.for_customer("C-101") == [
        {
            "ticket_id": "T-0001",
            "status": "open",
            "summary": "Mine",
            "order_id": "QB-1001",
            "staff_reply": "",
        }
    ]
    assert "secret note" in desk.get("T-0001")["internal_note"]
    assert desk.add_note("T-0009", "nothing")["ok"] is False


def test_T7_many_requests_at_once_make_one_ticket(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    desk = _desk(str(tmp_path / "test.db"))
    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(lambda n: desk.create("C-101", "legal", f"Call {n}"), range(16)))
    assert {ticket["ticket_id"] for ticket in made} == {"T-0001"}
    assert [ticket["existing"] for ticket in made].count(False) == 1
