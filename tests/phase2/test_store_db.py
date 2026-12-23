"""Refunds saved in the database file (specs/phase2/06-tickets: X3, T1, R13)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call
from tests.phase2.helpers import StubSearch

TODAY = "2026-12-21"
BISCUITS = ("QB-1009", "G-206", "damaged")  # 4 x Rs 250
BLENDER = ("QB-1008", "E-403", "damaged")  # Rs 12,500
PAID_BISCUITS = {
    "refund_id": "RF-0001",
    "order_id": "QB-1009",
    "sku": "G-206",
    "reason": "damaged",
    "amount": 1000,
}


@pytest.fixture
def db(tmp_path: Path) -> str:
    """A database file in a folder that does not exist yet."""
    return str(tmp_path / "db" / "test.db")


def _store(db_path: str | None) -> Store:
    return Store(today=TODAY, db_path=db_path)


def test_X3a_a_refund_is_still_there_after_a_restart(db: str) -> None:
    assert _store(db).issue_refund(*BISCUITS) == {
        "ok": True,
        "refund_id": "RF-0001",
        "amount": 1000,
    }
    assert _store(db).list_refunds() == [PAID_BISCUITS]


def test_X3b_the_same_item_is_refused_and_the_next_number_goes_on(db: str) -> None:
    _store(db).issue_refund(*BISCUITS)
    again = _store(db)
    assert again.check_refund(*BISCUITS)["eligible"] is False
    refused = again.issue_refund("qb1009", "g-206", "missing")
    assert refused["ok"] is False
    assert "already refunded" in refused["error"]
    assert again.issue_refund(*BLENDER)["refund_id"] == "RF-0002"


def test_X3c_phase_1_tickets_are_still_there_after_a_restart(db: str) -> None:
    first = _store(db)
    first.create_ticket("Late rider", "delivery_problem", "high", "qb1001")
    first.create_ticket("Question", "other", "low")
    again = _store(db)
    assert again.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": "Late rider",
            "category": "delivery_problem",
            "priority": "high",
            "order_id": "QB-1001",
        },
        {
            "ticket_id": "T-0002",
            "summary": "Question",
            "category": "other",
            "priority": "low",
            "order_id": None,
        },
    ]
    assert again.create_ticket("Third", "other", "low")["ticket_id"] == "T-0003"


def test_X3d_without_a_file_nothing_is_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _store(None).issue_refund(*BISCUITS)
    assert _store(None).list_refunds() == []
    assert list(tmp_path.iterdir()) == []


def test_X3e_two_open_stores_pay_an_item_once(db: str) -> None:
    first, second = _store(db), _store(db)
    assert first.issue_refund(*BISCUITS)["ok"] is True
    assert "already refunded" in second.issue_refund(*BISCUITS)["error"]
    assert second.list_refunds() == [PAID_BISCUITS]


def test_X3e_many_programs_at_the_same_moment_pay_once(db: str) -> None:
    stores = [_store(db) for _ in range(8)]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda store: store.issue_refund(*BISCUITS), stores))
    assert [answer["ok"] for answer in answers].count(True) == 1
    assert all("already refunded" in a["error"] for a in answers if not a["ok"])
    assert _store(db).list_refunds() == [PAID_BISCUITS]


def test_X3f_a_refused_refund_uses_no_number(db: str) -> None:
    store = _store(db)
    assert store.issue_refund("QB-9999", "G-206", "damaged")["ok"] is False
    assert store.issue_refund(*BISCUITS)["refund_id"] == "RF-0001"
    assert store.issue_refund(*BISCUITS)["ok"] is False
    assert store.issue_refund(*BLENDER)["refund_id"] == "RF-0002"


def test_T1_tickets_and_refunds_share_one_file(db: str) -> None:
    from copilot.tickets import TicketDesk

    desk = TicketDesk(db)
    _store(db).issue_refund(*BISCUITS)
    made = desk.create("C-109", "not_found", "A question")
    assert made["ticket_id"] == "T-0001"
    assert _store(db).list_tickets() == []  # question 2: two separate lists
    assert _store(db).list_refunds() == [PAID_BISCUITS]


@pytest.fixture
def settings(db: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """Settings that name the test's own file."""
    monkeypatch.setenv("DB_PATH", db)
    monkeypatch.setenv("STORE_TODAY", TODAY)
    return db


def _refund_script(tool: str) -> list[Any]:
    order_id, sku, reason = BISCUITS
    return [tool_call(tool, order_id=order_id, sku=sku, reason=reason), "Done."]


def test_X3g_the_customer_backend_uses_the_file(settings: str, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from copilot.api import create_app

    app = create_app(
        model=FakeChatModel(responses=_refund_script("request_refund")),
        search=StubSearch(),
        log_path=str(tmp_path / "log.jsonl"),
    )
    client = TestClient(app)
    login = client.post("/api/login", json={"customer_id": "C-109", "last4": "3455"}).json()
    client.post(
        "/api/chat",
        json={"chat_id": "chat-1", "message": "My biscuits came crushed, refund them"},
        headers={"Authorization": f"Bearer {login['token']}"},
    )
    assert _store(settings).list_refunds() == [PAID_BISCUITS]


def test_X3g_the_staff_chat_uses_the_file(settings: str, tmp_path: Path) -> None:
    from copilot.cli import main

    typed = iter(["Refund the biscuits in QB-1009, damaged", "approve", "exit"])
    code = main(
        ["chat"],
        model=FakeChatModel(responses=_refund_script("issue_refund")),
        input_fn=lambda prompt: next(typed),
        output_fn=lambda *parts: None,
        log_path=str(tmp_path / "log.jsonl"),
    )
    assert code == 0
    assert _store(settings).list_refunds() == [PAID_BISCUITS]


def test_X3g_the_staff_web_service_uses_the_file(settings: str, tmp_path: Path) -> None:
    from copilot.phase1.api import create_app

    app = create_app(model=FakeChatModel(), log_path=tmp_path / "log.jsonl")
    app.state.store.issue_refund(*BISCUITS)
    assert _store(settings).list_refunds() == [PAID_BISCUITS]
