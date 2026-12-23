"""The decisions of the customer page (specs/phase2/07-customer-web-chat).

Node runs web/logic.js. The tests skip with a reason when Node is not installed.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from copilot.api import CHAT_ID_PATTERN
from copilot.tickets import detect_handover

RUNNER = Path(__file__).resolve().parent / "js" / "run_logic.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")

FEE = "Delivery times and fees › Delivery fee"
HOURS = "Delivery times and fees › Delivery hours"
POLICY = "Refund policy › How refunds are paid"


def call(name: str, *args: Any) -> Any:
    """Run one part of logic.js and give its JSON result."""
    done = subprocess.run(
        [NODE or "node", str(RUNNER), name, json.dumps(list(args))],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


# W1: login


def test_W1c_the_login_is_checked_before_sending() -> None:
    assert call("loginProblem", " c-101 ", "4567") == ""
    assert "customer ID" in call("loginProblem", "  ", "4567")
    for digits in ("", "456", "45678", "45a7", "４５６７"):
        assert "4 digits" in call("loginProblem", "C-101", digits), digits


def test_W1b_a_wrong_login_shows_the_backends_text() -> None:
    wrong = "Wrong customer ID or digits."
    assert call("errorText", "login", 401, wrong) == wrong


# W2, W7: sending and errors


def test_W7b_a_lost_session_asks_to_log_in_again() -> None:
    assert call("errorText", "chat", 401, "Please log in first.") == "Please log in again."


def test_W2d_every_failure_is_one_short_sentence() -> None:
    assert "connection" in call("errorText", "chat", 0, None).lower()
    for status in (404, 422, 500, 503):
        text = call("errorText", "chat", status, [{"msg": "secret detail"}])
        assert text and "secret" not in text and str(status) not in text


def test_W2e_too_many_messages_shows_the_polite_text() -> None:
    assert call("errorText", "chat", 429, "Please wait a moment.") == "Please wait a moment."
    assert call("errorText", "login", 429, None)


def test_W2a_and_W2b_when_a_message_can_be_sent() -> None:
    assert call("canSend", "Hello", False) is True
    assert call("canSend", "Hello", True) is False
    assert call("canSend", " \n ", False) is False
    assert call("countState", 1000)["warn"] is False
    assert call("countState", 1001)["warn"] is True


def test_W2_the_waiting_note() -> None:
    assert "typing" in call("waitingText", 0)
    assert "typing" in call("waitingText", 14)
    assert "up to a minute" in call("waitingText", 15)


# W3: sources


@pytest.mark.parametrize(
    "reply",
    [
        f"It is Rs 150.\n\nFrom: {FEE}",
        "It is Rs 150.\n*Source: Delivery times and fees – Delivery fee*",
        "Rs 150 hai.\n\n**From:** delivery times and fees > delivery fee",
    ],
)
def test_W3a_the_named_page_is_the_source(reply: str) -> None:
    assert call("sourceGroups", reply, [FEE, HOURS, POLICY]) == {
        "named": [FEE],
        "checked": [HOURS, POLICY],
    }


def test_W3a_a_title_without_a_heading_names_its_parts() -> None:
    groups = call("sourceGroups", "In 3 days. From: Refund policy", [FEE, POLICY])
    assert groups == {"named": [POLICY], "checked": [FEE]}


@pytest.mark.parametrize(
    ("reply", "source"),
    [
        (
            "Fresh items usi din aate hain. (From: Aam sawalat – Delivery kab hogi?)",
            "Aam sawalat (FAQ in Roman Urdu) › Delivery kab hogi?",
        ),
        (
            "جی ہاں، ہم کلِفٹن میں ڈیلیوری کرتے ہیں۔ (سورس: Delivery areas › Areas we deliver to)",
            "Delivery areas › Areas we deliver to",
        ),
    ],
)
def test_W3a_names_as_the_real_ai_writes_them(reply: str, source: str) -> None:
    other = "Delivery areas › Areas we do not deliver to yet"
    groups = call("sourceGroups", reply, [source, other])
    assert groups == {"named": [source], "checked": [other]}


def test_W3b_not_found_only_has_checked_pages() -> None:
    reply = "I could not find a refund policy for that in our help center."
    assert call("sourceGroups", reply, [FEE, POLICY]) == {"named": [], "checked": [FEE, POLICY]}


def test_W3c_no_sources() -> None:
    assert call("sourceGroups", "Hello!", []) == {"named": [], "checked": []}


# W4: tickets under an answer


def test_W4a_the_ticket_leaves_the_text_and_becomes_a_slip() -> None:
    reply = "A person will help.\n\nTicket T-0002 (status: open). Our team replies within 24 hours."
    ticket = {"ticket_id": "T-0002", "status": "open"}
    assert call("splitTickets", reply, ticket) == {
        "text": "A person will help.",
        "tickets": [ticket],
    }


def test_W4a_two_tickets_give_two_slips() -> None:
    reply = (
        "Done.\n\nTicket T-0001 (status: open). Ticket T-0002 (status: in_progress). "
        "Our team replies within 24 hours."
    )
    split = call("splitTickets", reply, {"ticket_id": "T-0002", "status": "in_progress"})
    assert split["text"] == "Done."
    assert [t["ticket_id"] for t in split["tickets"]] == ["T-0001", "T-0002"]


def test_W4a_a_ticket_is_never_lost() -> None:
    ticket = {"ticket_id": "T-0003", "status": "open"}
    assert call("splitTickets", "Another text.", ticket) == {
        "text": "Another text.",
        "tickets": [ticket],
    }
    assert call("splitTickets", "Hello!", None) == {"text": "Hello!", "tickets": []}


# W5: my tickets


def _ticket(**changes: Any) -> dict[str, Any]:
    base = {
        "ticket_id": "T-0001",
        "status": "open",
        "summary": "Broken blender",
        "order_id": "QB-1008",
        "staff_reply": "",
    }
    return {**base, **changes}


def test_W5a_a_ticket_shows_every_part() -> None:
    view = call("ticketView", _ticket(status="waiting_on_customer", staff_reply="Send a photo"))
    assert view["number"] == "T-0001"
    assert view["summary"] == "Broken blender"
    assert view["order"] == "QB-1008"
    assert view["reply"] == "Send a photo"


def test_W5a_every_status_has_plain_words() -> None:
    names = ["open", "in_progress", "waiting_on_customer", "resolved", "closed"]
    texts = [call("statusText", name) for name in names]
    assert len(set(texts)) == 5
    assert all(text and "_" not in text for text in texts)


def test_W5a_newest_first() -> None:
    rows = [_ticket(ticket_id=f"T-{n}") for n in ("0002", "10000", "0009")]
    assert [t["ticket_id"] for t in call("sortTickets", rows)] == ["T-10000", "T-0009", "T-0002"]


def test_W5b_no_reply_yet() -> None:
    assert call("ticketView", _ticket())["reply"] == "Our team has not replied yet."
    for status in ("resolved", "closed"):
        assert call("ticketView", _ticket(status=status))["reply"] == ""


# W6, W7: person, new chat, reload


def test_W6a_the_button_asks_for_a_person() -> None:
    assert detect_handover(call("PERSON_MESSAGE")) == "asked_for_human"


def test_W7c_a_new_chat_id_is_accepted_and_different() -> None:
    first, second = call("newChatId", list(range(16))), call("newChatId", [255] * 16)
    assert first != second
    assert re.fullmatch(CHAT_ID_PATTERN, first) and re.fullmatch(CHAT_ID_PATTERN, second)


def test_W7d_the_saved_tab_is_read_back_or_ignored() -> None:
    saved = {
        "token": "t",
        "customerId": "C-101",
        "name": "Ayesha",
        "chatId": "chat-1",
        "entries": [{"who": "me", "text": "Hi"}],
    }
    assert call("readSaved", json.dumps(saved)) == saved
    broken = [None, "", "{", "[]", '"x"', json.dumps({**saved, "token": ""})]
    broken.append(json.dumps({**saved, "entries": "x"}))
    for text in broken:
        assert call("readSaved", text) is None, text


# W8: text is never page code


def test_W8c_bold_and_italic_become_pieces_of_text() -> None:
    assert call("replyParts", "Ticket **T-0001** is *open* now") == [
        {"text": "Ticket ", "style": "plain"},
        {"text": "T-0001", "style": "bold"},
        {"text": " is ", "style": "plain"},
        {"text": "open", "style": "italic"},
        {"text": " now", "style": "plain"},
    ]


@pytest.mark.parametrize("text", ["<img src=x onerror=alert(1)>", "2 * 3 * 4 = 24", "a ** b"])
def test_W8c_everything_else_stays_as_it_is(text: str) -> None:
    assert call("replyParts", text) == [{"text": text, "style": "plain"}]
