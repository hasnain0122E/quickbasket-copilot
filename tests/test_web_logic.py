"""Frontend logic tests: Node runs copilot/web/logic.js (specs/06-frontend).

Each test calls one pure function of logic.js through tests/js/run_logic.js and
checks the result against the spec. Expected values come from the spec, never from
running the code. The tests skip with a reason when Node is not installed.
"""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RUNNER = Path(__file__).resolve().parent / "js" / "run_logic.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")

PENDING = {
    "thread_id": "abc",
    "order_id": "QB-1003",
    "sku": "E-401",
    "reason": "damaged",
    "amount": 6500,
    "eligible": True,
    "message": "Eligible: damaged item.",
}
REFUSED = {**PENDING, "order_id": "QB-1004", "sku": "H-301", "amount": 0, "eligible": False,
           "message": "Too late: delivered more than 7 days ago."}
SECOND = {**PENDING, "order_id": "QB-1001", "sku": "F-102", "reason": "expired", "amount": 520}


def call(name: str, *args: Any) -> Any:
    """Run one function of logic.js and give its JSON result."""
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
    """A turn result of the service (B2)."""
    base = {"status": "reply", "thread_id": "abc", "reply": "Hi", "pending": [], "tools_used": []}
    return {**base, **changes}


def test_F5b_chat_body() -> None:
    assert call("buildChatBody", "Hello", None) == {"message": "Hello"}
    assert call("buildChatBody", "Hello", "abc") == {"message": "Hello", "thread_id": "abc"}


def test_F6a_empty_cannot_send() -> None:
    assert call("canSend", "Hello", False, []) is True
    for empty in ("", "   ", "\n \t"):
        assert call("canSend", empty, False, []) is False


def test_F6b_counter_warns_over_1000() -> None:
    assert call("countState", 37) == {"text": "37 / 1000", "warn": False}
    assert call("countState", 1000)["warn"] is False
    assert call("countState", 1001) == {"text": "1001 / 1000", "warn": True}
    assert call("canSend", "a" * 1001, False, []) is True


def test_F7a_next_message_carries_the_id() -> None:
    state = call("reduceTurn", {"threadId": None, "waiting": []}, turn(thread_id="qkzmwh"))

    assert state["threadId"] == "qkzmwh"
    assert call("buildChatBody", "Next", state["threadId"])["thread_id"] == "qkzmwh"


def test_F7b_new_chat_has_no_id() -> None:
    assert "thread_id" not in call("buildChatBody", "First message", None)
    assert call("shortId", "qkzmwhgdtyabxcpe") == "qkzmwh"
    assert call("shortId", None) == ""


def test_F8a_tool_labels_in_order() -> None:
    assert call("toolLabels", ["get_order", "get_order"]) == ["get_order", "get_order"]
    assert call("toolLabels", ["check_refund", "get_order"]) == ["check_refund", "get_order"]
    assert call("toolLabels", []) == []


def test_F12a_card_lines() -> None:
    lines = call("cardLines", PENDING)
    text = "\n".join(lines)

    for part in ("QB-1003", "E-401", "damaged", "Rs 6,500", PENDING["message"]):
        assert part in text, part
    assert "nothing is paid" in text.lower()
    assert "will refuse" not in text.lower()


def test_F12b_rupee_format() -> None:
    assert call("formatRs", 6500) == "Rs 6,500"
    assert call("formatRs", 520) == "Rs 520"
    assert call("formatRs", 1100) == "Rs 1,100"
    assert call("formatRs", 0) == "Rs 0"


def test_F13a_waiting_blocks_sending() -> None:
    assert call("canSend", "Any news?", False, [PENDING]) is False
    assert "waiting" in call("sendBlockedReason", "Any news?", False, [PENDING]).lower()
    assert call("sendBlockedReason", "Hello", False, []) == ""
    assert call("canSend", "Any news?", False, []) is True
    assert call("canSend", "Hello", True, []) is False


def test_F14a_ineligible_card_and_label() -> None:
    text = "\n".join(call("cardLines", REFUSED))

    assert "The store will refuse this" in text
    assert REFUSED["message"] in text
    assert call("approveLabel", REFUSED, "idle") == "Approve anyway"
    assert call("approveLabel", PENDING, "idle") == "Approve"


def test_F15a_no_token_cannot_decide() -> None:
    assert call("canDecide", "") is False
    assert call("canDecide", None) is False
    assert call("canDecide", "test-staff-token") is True


def test_F15b_reject_needs_a_reason() -> None:
    assert call("canReject", "") is False
    assert call("canReject", "   ") is False
    assert call("canReject", "Photo does not show damage") is True
    assert call("decisionBody", "abc", "reject", "  Photo does not show damage ") == {
        "thread_id": "abc",
        "decision": "reject",
        "reason": "Photo does not show damage",
    }


def test_F15c_approve_needs_two_steps() -> None:
    assert call("nextApproveStep", "idle") == "confirm"
    assert call("nextApproveStep", "confirm") == "sending"
    assert call("nextApproveStep", "sending") == "sending"
    assert call("approveLabel", PENDING, "confirm") == "Confirm approve Rs 6,500"
    assert call("decisionBody", "abc", "approve", "ignored") == {
        "thread_id": "abc",
        "decision": "approve",
    }


def test_F16a_reply_turn_clears_the_card() -> None:
    before = {"threadId": "abc", "waiting": [PENDING]}

    after = call("reduceTurn", before, turn(reply="Your refund RF-0001 is approved.",
                                            tools_used=["issue_refund"]))

    assert after["waiting"] == []
    assert after["needsApproval"] is False
    assert after["reply"] == "Your refund RF-0001 is approved."
    assert after["toolLabels"] == ["issue_refund"]


def test_F16b_second_refund_shows_a_card() -> None:
    before = {"threadId": "abc", "waiting": [PENDING]}

    after = call("reduceTurn", before, turn(status="approval_needed", reply=None,
                                            pending=[SECOND], tools_used=["issue_refund"]))

    assert after["needsApproval"] is True
    assert after["waiting"] == [SECOND]
    assert after["reply"] is None


def test_F17a_other_chat_is_not_the_current_one() -> None:
    assert call("belongsToCurrentChat", "abc", "abc") is True
    assert call("belongsToCurrentChat", "abc", "xyz") is False
    assert call("belongsToCurrentChat", None, "xyz") is False


def test_F18b_token_only_in_header() -> None:
    assert call("staffHeaders", "test-staff-token") == {"X-Staff-Token": "test-staff-token"}
    assert call("staffHeaders", "") == {}
    assert "test-staff-token" not in json.dumps(call("decisionBody", "abc", "approve", "x"))
    assert "test-staff-token" not in json.dumps(call("buildChatBody", "Hello", "abc"))


def test_F19a_401_message() -> None:
    assert call("errorMessage", 401, "A valid staff token is required.") == (
        "The staff token was not accepted."
    )


def test_F20a_two_cards_in_order() -> None:
    after = call("reduceTurn", {"threadId": None, "waiting": []},
                 turn(status="approval_needed", reply=None, pending=[PENDING, SECOND]))

    assert [item["order_id"] for item in after["waiting"]] == ["QB-1003", "QB-1001"]


def test_F21a_ticket_refund_and_summary_rows() -> None:
    assert call("ticketOrder", {"order_id": None}) == "-"
    assert call("ticketOrder", {"order_id": "QB-1022"}) == "QB-1022"
    assert call("totalPaid", [{"amount": 6500}, {"amount": 520}]) == 7020
    assert call("totalPaid", []) == 0
    summary = {"messages_in": 1, "messages_out": 2, "tool_calls": 3, "tool_errors": 4,
               "blocked": 5, "refunds_approved": 6, "refunds_rejected": 7, "errors": 8}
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


def test_F22a_empty_words() -> None:
    assert call("emptyText", "refunds") == "No refunds yet"
    assert call("emptyText", "tickets") == "No tickets yet"
    assert call("emptyText", "pending") == "No refunds are waiting for staff"


def test_F23a_no_polling_when_hidden() -> None:
    assert call("shouldPoll", False, "test-staff-token") is True
    assert call("shouldPoll", True, "test-staff-token") is False
    assert call("shouldPoll", False, "") is False


def test_F24a_two_waiting_say_use_the_terminal() -> None:
    detail = {"message": "A refund is waiting for staff.", "pending": [PENDING, SECOND]}

    assert call("conflictPending", detail) == [PENDING, SECOND]
    assert "terminal" in call("conflictNotice", detail).lower()
    one = {"message": "A refund is waiting for staff.", "pending": [PENDING]}
    assert "terminal" not in call("conflictNotice", one).lower()
    assert call("conflictPending", "No refund is waiting in this chat.") == []


def test_F25a_every_error_is_a_short_sentence() -> None:
    details = {
        0: None,
        401: "A valid staff token is required.",
        404: "Chat not found.",
        409: "No refund is waiting in this chat.",
        422: [{"loc": ["body", "message"], "msg": "Field required", "type": "missing"}],
        500: {"unexpected": True},
    }

    for status, detail in details.items():
        message = call("errorMessage", status, detail)
        assert isinstance(message, str) and 10 < len(message) < 120, status
        assert "{" not in message and "[" not in message and "Field required" not in message
    assert "reach" in call("errorMessage", 0, None).lower()
    assert "not known" in call("errorMessage", 404, "Chat not found.").lower()


def test_F26a_health_failure_is_not_running() -> None:
    assert call("healthState", 200) == {"running": True, "text": "Service running"}
    for status in (0, 500, 503):
        assert call("healthState", status) == {"running": False, "text": "Service not reachable"}
