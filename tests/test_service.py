"""Engine tests for copilot/service.py (specs/05-backend plan section 6).

The engine is tested without the web: B1, B4, B11, G8, R27 and R28.
The fake model, a new store and a log in tmp_path are used; the code under
test is imported inside helpers.
"""

from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from tests.fakes import FakeChatModel, tool_call
from tests.test_api import BreaksModel, SORRY, milk_refund, refund


@pytest.fixture
def store() -> Any:
    """A new store for each test."""
    from copilot.store import Store

    return Store(today="2026-12-21")


def make_service(model: FakeChatModel, store: Any, tmp_path: Path) -> Any:
    """Build the engine under test."""
    from langgraph.checkpoint.memory import InMemorySaver

    from copilot.agent import build_agent
    from copilot.service import ChatService

    log_path = str(tmp_path / "service.jsonl")
    agent = build_agent(model, store, InMemorySaver(), log_path=log_path)
    return ChatService(agent, store, log_path)


def two_refunds() -> AIMessage:
    """One model reply that asks for two refunds."""
    calls = [milk_refund().tool_calls[0], refund().tool_calls[0]]
    return AIMessage(content="", tool_calls=calls)


def test_service_send_returns_reply_and_tools(store: Any, tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[tool_call("get_order", order_id="QB-1005"), "Your order is out for delivery."]
    )
    service = make_service(model, store, tmp_path)

    result = service.send("chatone", "Where is my order qb1005?")

    assert result.status == "reply"
    assert result.thread_id == "chatone"
    assert result.reply == "Your order is out for delivery."
    assert result.pending == []
    assert result.tools_used == ["get_order"]


def test_service_waiting_order_is_oldest_first(store: Any, tmp_path: Path) -> None:
    model = FakeChatModel(responses=[refund(), milk_refund()])
    service = make_service(model, store, tmp_path)
    service.send("chatone", "Refund the kettle in QB-1003")
    service.send("chattwo", "Refund the milk in QB-1001")

    waiting = service.all_pending()

    assert [(p.thread_id, p.order_id, p.sku) for p in waiting] == [
        ("chatone", "QB-1003", "E-401"),
        ("chattwo", "QB-1001", "F-102"),
    ]
    assert [p.amount for p in waiting] == [6500, 520]


def test_service_decide_all_needs_one_valid_decision_per_refund(
    store: Any, tmp_path: Path
) -> None:
    service = make_service(FakeChatModel(responses=[two_refunds()]), store, tmp_path)
    service.send("chatone", "Refund the milk and the kettle")
    bad_batches: list[list[dict[str, str]]] = [
        [{"type": "approve"}],  # wrong count
        [{"type": "approve"}, {"type": "edit"}],  # bad type
        [{"type": "approve"}, {"type": "reject", "message": "  "}],  # reject without reason
    ]

    for decisions in bad_batches:
        with pytest.raises(ValueError):
            service.decide_all("chatone", decisions)

    assert store.list_refunds() == []
    assert len(service.all_pending()) == 2


def test_service_error_is_logged_once_as_model_error(store: Any, tmp_path: Path) -> None:
    service = make_service(BreaksModel(responses=[], fail_at=1), store, tmp_path)

    result = service.send("chatone", "Hello")

    assert result.status == "reply"
    assert result.reply == SORRY
    lines = (tmp_path / "service.jsonl").read_text(encoding="utf-8").splitlines()
    errors = [line for line in lines if '"event": "error"' in line or '"event":"error"' in line]
    assert len(errors) == 1
    assert '"model"' in errors[0]


def test_service_on_tool_is_called_in_order(store: Any, tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            tool_call("get_order", order_id="QB-1005"),
            tool_call("find_products", query="milk"),
            "Done.",
        ]
    )
    service = make_service(model, store, tmp_path)
    seen: list[str] = []

    service.send("chatone", "Where is QB-1005 and do you have milk?", on_tool=seen.append)

    assert seen == ["get_order", "find_products"]
