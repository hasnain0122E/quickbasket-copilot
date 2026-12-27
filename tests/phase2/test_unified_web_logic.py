"""Pure logic tests for web/staff_logic.js run under Node (specs/phase2/09-unified-ui: U4-a, U2-c)."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RUNNER = Path(__file__).resolve().parent / "js" / "run_staff_logic.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")

PENDING = {
    "thread_id": "qkzmwhgdtyabxcpe",
    "order_id": "QB-1003",
    "sku": "E-401",
    "reason": "damaged",
    "amount": 6500,
    "eligible": True,
    "message": "Eligible for a refund of Rs 6500.",
}
REFUSED = {
    **PENDING,
    "order_id": "QB-1004",
    "sku": "H-301",
    "amount": 0,
    "eligible": False,
    "message": "Too late: delivered more than 7 days ago.",
}
SECOND = {**PENDING, "order_id": "QB-1001", "sku": "F-102", "reason": "expired", "amount": 520}


def call(name: str, *args: Any) -> Any:
    """Run one function of web/staff_logic.js and return its JSON output."""
    done = subprocess.run(
        [NODE or "node", str(RUNNER), name, json.dumps(list(args))],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else None


def turn(**changes: Any) -> dict[str, Any]:
    base = {"status": "reply", "thread_id": "abc", "reply": "Hi", "pending": [], "tools_used": []}
    return {**base, **changes}


def test_U4a_chat_body_send_rules_and_counter() -> None:
    assert call("buildChatBody", "Hello", None) == {"message": "Hello"}
    assert call("buildChatBody", "Hello", "abc") == {"message": "Hello", "thread_id": "abc"}
    assert call("canSend", "Hello", False, []) is True
    assert call("canSend", "  \n ", False, []) is False
    assert call("canSend", "Hello", True, []) is False
    assert call("canSend", "Hello", False, [PENDING]) is False
    assert "waiting" in call("sendBlockedReason", "Hello", False, [PENDING]).lower()
    assert call("countState", 1000) == {"text": "1000 / 1000", "warn": False}
    assert call("countState", 1001) == {"text": "1001 / 1000", "warn": True}
    assert call("shortId", PENDING["thread_id"]) == "qkzmwh"


def test_U4a_turn_reduction_tools_and_cards() -> None:
    after = call(
        "reduceTurn",
        {"threadId": None, "waiting": []},
        turn(status="approval_needed", reply=None, pending=[PENDING], tools_used=["get_order"]),
    )
    assert after["needsApproval"] is True
    assert after["waiting"] == [PENDING]
    assert after["toolLabels"] == ["get_order"]

    lines = "\n".join(call("cardLines", PENDING))
    for part in ("QB-1003", "E-401", "damaged", "Rs 6,500", "Nothing is paid"):
        assert part in lines
    assert "The store will refuse" in "\n".join(call("cardLines", REFUSED))
    assert call("formatRs", 6500) == "Rs 6,500"
    assert call("formatRs", 520) == "Rs 520"


def test_U4a_approval_flow_reject_rules_and_token_headers() -> None:
    assert call("canDecide", "") is False
    assert call("canDecide", "staff-secret") is True
    assert call("staffHeaders", "staff-secret") == {"X-Staff-Token": "staff-secret"}
    assert call("staffHeaders", "") == {}
    assert call("nextApproveStep", "idle") == "confirm"
    assert call("nextApproveStep", "confirm") == "sending"
    assert call("approveLabel", PENDING, "idle") == "Approve"
    assert call("approveLabel", PENDING, "confirm") == "Confirm approve Rs 6,500"
    assert call("approveLabel", REFUSED, "idle") == "Approve anyway"
    assert call("canReject", "   ") is False
    assert call("canReject", "No damage") is True
    assert call("decisionBody", "abc", "reject", "  No damage ") == {
        "thread_id": "abc",
        "decision": "reject",
        "reason": "No damage",
    }
    assert call("decisionBody", "abc", "approve", "ignored") == {
        "thread_id": "abc",
        "decision": "approve",
    }


def test_U2c_U4a_errors_polling_lists_and_conflicts() -> None:
    assert call("errorMessage", 401) == "The staff token was not accepted."
    for status in (0, 404, 409, 422, 500):
        msg = call("errorMessage", status)
        assert isinstance(msg, str) and 10 < len(msg) < 120
    assert call("shouldPoll", False, "t", True) is True
    assert call("shouldPoll", True, "t", True) is False
    assert call("shouldPoll", False, "t", False) is False
    assert call("shouldPoll", False, "", True) is False
    assert call("belongsToCurrentChat", "abc", "abc") is True
    assert call("belongsToCurrentChat", "abc", "xyz") is False
    assert call("ticketOrder", {"order_id": None}) == "-"
    assert call("totalPaid", [{"amount": 6500}, {"amount": 520}]) == 7020
    assert call("emptyText", "refunds") == "No refunds yet"
    assert call("emptyText", "tickets") == "No tickets yet"
    assert call("emptyText", "pending") == "No refunds are waiting for staff"
    detail = {"message": "Waiting", "pending": [PENDING, SECOND]}
    assert call("conflictPending", detail) == [PENDING, SECOND]
    assert "terminal" in call("conflictNotice", detail).lower()
    summary = {
        "messages_in": 1,
        "messages_out": 2,
        "tool_calls": 3,
        "tool_errors": 4,
        "blocked": 5,
        "refunds_approved": 6,
        "refunds_rejected": 7,
        "errors": 8,
    }
    assert call("summaryRows", summary) == [
        ["Messages in", 1],
        ["Messages out", 2],
        ["Tool calls", 3],
        ["Tool errors", 4],
        ["Blocked messages", 5],
        ["Refunds approved", 6],
        ["Refunds rejected", 7],
        ["Errors", 8],
    ]
