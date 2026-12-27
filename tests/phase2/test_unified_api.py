"""Unified backend tests for Phase 1 staff routes in copilot/api.py (specs/phase2/09-unified-ui).

Every test uses FakeChatModel, StubSearch, a new Store, and a temporary log
file in tmp_path. Expected order/item values come from data/orders.json.
"""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from copilot.customer_agent import CUSTOMER_TOOL_NAMES, load_customers
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import FakeChatModel, tool_call
from tests.phase2.helpers import StubSearch

STAFF_TOKEN = "test-staff-token"
STAFF_HEADERS = {"X-Staff-Token": STAFF_TOKEN}
SITE = "http://localhost:3000"
UNAUTHORIZED = "A valid staff token is required."


def _backend(
    tmp_path: Path,
    *responses: Any,
    token: str | None = STAFF_TOKEN,
    monkeypatch: pytest.MonkeyPatch | None = None,
) -> tuple[TestClient, FakeChatModel, Store, Path]:
    """Build the unified app with fakes and return (client, model, store, log_path)."""
    from copilot.api import create_app

    if monkeypatch is not None:
        if token is None:
            monkeypatch.delenv("STAFF_TOKEN", raising=False)
        else:
            monkeypatch.setenv("STAFF_TOKEN", token)
    model = FakeChatModel(responses=list(responses))
    store = Store(today="2026-12-21")
    log_path = tmp_path / "unified.jsonl"
    app = create_app(
        model=model,
        store=store,
        desk=TicketDesk(),
        search=StubSearch(),
        customers=load_customers(),
        log_path=str(log_path),
        frontend_origin=SITE,
    )
    return TestClient(app), model, store, log_path


def _customer_headers(client: TestClient, customer_id: str = "C-101", last4: str = "4567") -> dict[str, str]:
    """Log in as a customer and return Bearer auth headers."""
    login = client.post("/api/login", json={"customer_id": customer_id, "last4": last4})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['token']}"}


# U2: Staff authentication across all /api/staff/* endpoints


def test_U2a_verify_accepts_valid_staff_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, model, _, _ = _backend(tmp_path, monkeypatch=monkeypatch)
    answer = client.post("/api/staff/verify", headers=STAFF_HEADERS)
    assert (answer.status_code, answer.json()) == (200, {"ok": True})
    assert model.call_count == 0


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/staff/verify", None),
        ("POST", "/api/staff/chat", {"message": "Where is qb1005?"}),
        ("POST", "/api/staff/approve", {"thread_id": "abc", "decision": "approve"}),
        ("GET", "/api/staff/pending", None),
        ("GET", "/api/staff/tickets", None),
        ("GET", "/api/staff/refunds", None),
        ("GET", "/api/staff/logs/summary", None),
    ],
)
@pytest.mark.parametrize(
    ("configured", "headers"),
    [
        (STAFF_TOKEN, {}),
        (STAFF_TOKEN, {"X-Staff-Token": ""}),
        (STAFF_TOKEN, {"X-Staff-Token": "wrong-token"}),
        (None, {}),
        (None, STAFF_HEADERS),
        ("", STAFF_HEADERS),
    ],
)
def test_U2b_every_staff_route_rejects_missing_wrong_or_unset_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    configured: str | None,
    headers: dict[str, str],
) -> None:
    client, model, _, _ = _backend(tmp_path, "Should not run.", token=configured, monkeypatch=monkeypatch)
    answer = client.request(method, path, json=body, headers=headers)
    assert answer.status_code == 401
    assert answer.json() == {"detail": UNAUTHORIZED}
    assert model.call_count == 0


# U3: Phase 1 Staff Copilot parity & shared Store


def test_U3a_staff_chat_runs_phase1_agent_with_valid_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = [tool_call("get_order", order_id="QB-1005"), "Order QB-1005 is out_for_delivery."]
    client, _, _, _ = _backend(tmp_path, *script, monkeypatch=monkeypatch)
    first = client.post("/api/staff/chat", json={"message": "Where is qb1005?"}, headers=STAFF_HEADERS)
    assert first.status_code == 200
    body = first.json()
    assert set(body) == {"status", "thread_id", "reply", "pending", "tools_used"}
    assert body["status"] == "reply"
    assert body["reply"] == "Order QB-1005 is out_for_delivery."
    assert body["pending"] == []
    assert body["tools_used"] == ["get_order"]


def test_U3b_staff_chat_pauses_on_refund_and_blocks_next_message_with_409(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refund = tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged")
    client, _, store, _ = _backend(tmp_path, refund, monkeypatch=monkeypatch)
    first = client.post(
        "/api/staff/chat",
        json={"message": "Refund the kettle in QB-1003, it is damaged"},
        headers=STAFF_HEADERS,
    )
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "approval_needed"
    assert body["reply"] is None
    assert len(body["pending"]) == 1
    assert body["pending"][0]["order_id"] == "QB-1003"
    assert body["pending"][0]["sku"] == "E-401"
    assert body["pending"][0]["amount"] == 6500
    assert body["pending"][0]["eligible"] is True
    assert store.list_refunds() == []

    blocked = client.post(
        "/api/staff/chat",
        json={"thread_id": body["thread_id"], "message": "Hello?"},
        headers=STAFF_HEADERS,
    )
    assert blocked.status_code == 409
    assert len(blocked.json()["detail"]["pending"]) == 1


def test_U3c_staff_approve_pays_or_rejects_and_handles_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refund = tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged")
    client, _, store, _ = _backend(tmp_path, refund, "Refund paid.", monkeypatch=monkeypatch)
    waiting = client.post(
        "/api/staff/chat",
        json={"message": "Refund the kettle in QB-1003"},
        headers=STAFF_HEADERS,
    ).json()
    thread_id = waiting["thread_id"]

    missing_reason = client.post(
        "/api/staff/approve",
        json={"thread_id": thread_id, "decision": "reject", "reason": "   "},
        headers=STAFF_HEADERS,
    )
    assert missing_reason.status_code == 422

    unknown = client.post(
        "/api/staff/approve",
        json={"thread_id": "unknownchat", "decision": "approve"},
        headers=STAFF_HEADERS,
    )
    assert unknown.status_code == 404

    approved = client.post(
        "/api/staff/approve",
        json={"thread_id": thread_id, "decision": "approve"},
        headers=STAFF_HEADERS,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "reply"
    assert approved.json()["reply"] == "Refund paid."
    assert approved.json()["tools_used"] == ["issue_refund"]
    assert [(r["order_id"], r["sku"], r["amount"]) for r in store.list_refunds()] == [
        ("QB-1003", "E-401", 6500)
    ]

    nothing_left = client.post(
        "/api/staff/approve",
        json={"thread_id": thread_id, "decision": "approve"},
        headers=STAFF_HEADERS,
    )
    assert nothing_left.status_code == 409


def test_U3c_staff_reject_pays_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refund = tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged")
    client, _, store, _ = _backend(
        tmp_path, refund, "Sorry, staff rejected it.", monkeypatch=monkeypatch
    )
    thread_id = client.post(
        "/api/staff/chat",
        json={"message": "Refund the kettle in QB-1003"},
        headers=STAFF_HEADERS,
    ).json()["thread_id"]

    rejected = client.post(
        "/api/staff/approve",
        json={"thread_id": thread_id, "decision": "reject", "reason": "No damage shown"},
        headers=STAFF_HEADERS,
    )
    assert rejected.status_code == 200
    assert rejected.json()["reply"] == "Sorry, staff rejected it."
    assert store.list_refunds() == []


def test_U3d_shared_store_prevents_double_refund_across_staff_and_customer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    staff_refund = tool_call("issue_refund", order_id="QB-1001", sku="F-102", reason="damaged")
    cust_refund = tool_call("request_refund", order_id="QB-1001", sku="F-102", reason="damaged")
    client, _, store, _ = _backend(
        tmp_path,
        staff_refund,
        "Paid RF-0001.",
        cust_refund,
        "Already refunded.",
        monkeypatch=monkeypatch,
    )
    thread_id = client.post(
        "/api/staff/chat",
        json={"message": "Refund milk in QB-1001"},
        headers=STAFF_HEADERS,
    ).json()["thread_id"]
    client.post(
        "/api/staff/approve",
        json={"thread_id": thread_id, "decision": "approve"},
        headers=STAFF_HEADERS,
    )
    assert len(store.list_refunds()) == 1

    headers = _customer_headers(client, "C-101", "4567")
    second = client.post(
        "/api/chat",
        json={"chat_id": "cust-1", "message": "Refund my milk in QB-1001"},
        headers=headers,
    )
    assert second.status_code == 200
    assert len(store.list_refunds()) == 1


def test_U3e_staff_lists_and_log_summary_match_phase1_shapes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticket = tool_call(
        "create_ticket",
        summary="Delivery delayed",
        category="delivery_problem",
        priority="high",
        order_id="QB-1005",
    )
    refund = tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged")
    client, _, _, _ = _backend(
        tmp_path, ticket, "Ticket made.", refund, "Paid.", monkeypatch=monkeypatch
    )

    client.post("/api/staff/chat", json={"message": "Delay on qb1005"}, headers=STAFF_HEADERS)
    waiting = client.post(
        "/api/staff/chat", json={"message": "Refund kettle"}, headers=STAFF_HEADERS
    ).json()

    pending = client.get("/api/staff/pending", headers=STAFF_HEADERS).json()
    assert len(pending) == 1 and pending[0]["thread_id"] == waiting["thread_id"]

    client.post(
        "/api/staff/approve",
        json={"thread_id": waiting["thread_id"], "decision": "approve"},
        headers=STAFF_HEADERS,
    )
    assert client.get("/api/staff/pending", headers=STAFF_HEADERS).json() == []
    tickets = client.get("/api/staff/tickets", headers=STAFF_HEADERS).json()
    refunds = client.get("/api/staff/refunds", headers=STAFF_HEADERS).json()
    summary = client.get("/api/staff/logs/summary", headers=STAFF_HEADERS).json()

    assert [t["order_id"] for t in tickets] == ["QB-1005"]
    assert [(r["order_id"], r["amount"]) for r in refunds] == [("QB-1003", 6500)]
    assert set(summary) == {
        "messages_in",
        "messages_out",
        "tool_calls",
        "tool_errors",
        "blocked",
        "refunds_approved",
        "refunds_rejected",
        "errors",
    }
    assert summary["refunds_approved"] == 1


@pytest.mark.parametrize(("origin", "allowed"), [(SITE, True), ("http://evil.example", False)])
def test_U3f_cors_allows_staff_token_header_from_frontend_origin_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, origin: str, allowed: bool
) -> None:
    client, _, _, _ = _backend(tmp_path, monkeypatch=monkeypatch)
    asked = {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-staff-token,content-type",
    }
    answer = client.options("/api/staff/chat", headers=asked)
    assert (answer.headers.get("access-control-allow-origin") == origin) is allowed
    assert (answer.status_code == 200) is allowed


# U8: Lazy staff service leaves customer bound_tools intact


def test_U8a_customer_app_keeps_customer_tools_until_staff_route_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, model, _, _ = _backend(tmp_path, "Hello!", monkeypatch=monkeypatch)
    assert model.bound_tools == []
    headers = _customer_headers(client)
    answer = client.post(
        "/api/chat", json={"chat_id": "chat-1", "message": "Hi"}, headers=headers
    )
    assert answer.status_code == 200
    assert sorted(model.bound_tools) == sorted(CUSTOMER_TOOL_NAMES)
