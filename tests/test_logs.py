"""Log tests (specs/02-agent-logs: L1 to L8).

Every log is in tmp_path and every model is the fake one. The code under test is
imported inside each test or helper, so each test fails on its own while the
code is not written yet.
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from langgraph.types import Command

from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call

QUESTION = "Where is my order qb1005?"
ANSWER = "Your order QB-1005 is out for delivery."
REJECT_REASON = "Photo does not show damage"
FAKE_KEY = "gsk_test_secret_1234567890"
SUMMARY_KEYS = (
    "messages_in",
    "messages_out",
    "tool_calls",
    "tool_errors",
    "blocked",
    "refunds_approved",
    "refunds_rejected",
    "errors",
)


@pytest.fixture
def store() -> Store:
    """A new store for each test."""
    return Store(today="2026-12-21")


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    """A log file in a temporary folder."""
    return tmp_path / "copilot.jsonl"


def make_agent(model: FakeChatModel, store: Store, log_path: Path) -> Any:
    """Build the agent under test."""
    from copilot.agent import build_agent

    return build_agent(model, store, log_path=str(log_path))


def config(thread_id: str) -> dict[str, Any]:
    """The run settings for one chat."""
    return {"configurable": {"thread_id": thread_id}}


def say(agent: Any, text: str, thread_id: str = "chat-1") -> dict[str, Any]:
    """Send one customer message."""
    return agent.invoke({"messages": [{"role": "user", "content": text}]}, config(thread_id))


def read_log(log_path: Path) -> list[dict[str, Any]]:
    """Read every log line."""
    return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]


def lines_of(log_path: Path, event: str) -> list[dict[str, Any]]:
    """The log lines of one event."""
    return [line for line in read_log(log_path) if line["event"] == event]


def one_line(log_path: Path, event: str) -> dict[str, Any]:
    """The only log line of one event."""
    found = lines_of(log_path, event)
    assert len(found) == 1, f"expected one {event} line, got {len(found)}"
    return found[0]


def talk(store: Store, log_path: Path, message: str, reply: str = "Hello.") -> None:
    """One message and one reply, with no tools."""
    say(make_agent(FakeChatModel(responses=[reply]), store, log_path), message)


def look_up(store: Store, log_path: Path, order_id: str) -> None:
    """One question that uses get_order once."""
    model = FakeChatModel(responses=[tool_call("get_order", order_id=order_id), ANSWER])
    say(make_agent(model, store, log_path), f"Where is my order {order_id}?")


def decide_refund(store: Store, log_path: Path, decision: dict[str, str]) -> None:
    """Ask for a refund of the QB-1003 kettle and send the staff decision."""
    call = tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged")
    agent = make_agent(FakeChatModel(responses=[call, "Done."]), store, log_path)
    say(agent, "Please refund the kettle in QB-1003, it is damaged")
    agent.invoke(Command(resume={"decisions": [decision]}), config("chat-1"))


def break_get_order(store: Store, monkeypatch: pytest.MonkeyPatch, error: str) -> None:
    """Make the order lookup raise an error."""

    def broken(order_id: str) -> None:
        raise RuntimeError(error)

    monkeypatch.setattr(store, "get_order", broken)


def line(event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """A hand-written log line in the format of TECH-REQUIREMENTS section 6."""
    base = {"time": "2026-12-21T14:05:09", "level": level, "event": event, "thread_id": "chat-1"}
    return {**base, **fields}


def write_lines(log_path: Path, lines: list[dict[str, Any]]) -> None:
    """Write hand-written log lines."""
    log_path.write_text("".join(json.dumps(item) + "\n" for item in lines), encoding="utf-8")


def show_logs(log_path: Path, *args: str) -> str:
    """Run the logs command and return everything it shows."""
    from copilot.cli import main

    shown: list[str] = []
    code = main(
        ["logs", *args],
        output_fn=lambda *parts, **kwargs: shown.append(" ".join(str(p) for p in parts)),
        log_path=str(log_path),
    )
    assert code == 0
    return "\n".join(shown)


def numbered_lines(count: int) -> list[dict[str, Any]]:
    """Messages whose text is line-01, line-02 and so on."""
    return [line("message_in", text=f"line-{n:02d}", chars=7) for n in range(1, count + 1)]


# L1: one log, one line per event


def test_L1a_question_logs_three_lines_in_order(store: Store, log_path: Path) -> None:
    look_up(store, log_path, "qb1005")

    lines = read_log(log_path)
    assert [item["event"] for item in lines] == ["message_in", "tool_call", "message_out"]
    assert all(isinstance(item, dict) for item in lines)


def test_L1b_folder_and_log_are_made(tmp_path: Path) -> None:
    from copilot.logs import log_event

    path = tmp_path / "new" / "deeper" / "copilot.jsonl"

    written = log_event(str(path), "message_in", text="Hi", chars=2, thread_id="chat-1")

    assert path.exists()
    assert read_log(path) == [written]


# L2: what every line has


def test_L2a_line_has_time_level_event_chat(
    store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import copilot.logs

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return cls(2026, 12, 21, 14, 5, 9, tzinfo=tz)

    monkeypatch.setattr(copilot.logs, "datetime", FixedClock)

    talk(store, log_path, "Hello")

    first = one_line(log_path, "message_in")
    assert first["time"] == "2026-12-21T14:05:09"
    assert first["level"] == "INFO"
    assert first["thread_id"] == "chat-1"


def test_L2b_each_chat_has_its_own_id(store: Store, log_path: Path) -> None:
    agent = make_agent(FakeChatModel(responses=["One.", "Two."]), store, log_path)

    say(agent, "First", "chat-a")
    say(agent, "Second", "chat-b")

    assert [(item["event"], item["thread_id"]) for item in read_log(log_path)] == [
        ("message_in", "chat-a"),
        ("message_out", "chat-a"),
        ("message_in", "chat-b"),
        ("message_out", "chat-b"),
    ]


# L3: events


def test_L3a_message_in_text_and_chars(store: Store, log_path: Path) -> None:
    talk(store, log_path, QUESTION)

    item = one_line(log_path, "message_in")
    assert item["text"] == QUESTION
    assert item["chars"] == 25


def test_L3b_message_out_has_reply(store: Store, log_path: Path) -> None:
    talk(store, log_path, QUESTION, reply=ANSWER)

    item = one_line(log_path, "message_out")
    assert item["level"] == "INFO"
    assert item["text"] == ANSWER


def test_L3c_error_line(store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    break_get_order(store, monkeypatch, "database exploded")

    look_up(store, log_path, "qb1005")

    item = one_line(log_path, "error")
    assert item["level"] == "ERROR"
    assert item["where"] == "get_order"
    assert "database exploded" in item["error"]


def test_L3d_summary_reads_feature_3_events(log_path: Path) -> None:
    from copilot.logs import summarize_logs

    write_lines(
        log_path,
        [
            line("guardrail_blocked", "WARNING", rule="jailbreak", text="x"),
            line("prompt_leak_blocked", "WARNING"),
            line("chat_flagged", "WARNING", ticket_id="T-0001"),
        ],
    )

    summary = summarize_logs(str(log_path))

    assert summary["blocked"] == 2
    assert sum(summary.values()) == 2


# L4: privacy and length


def test_L4a_phone_masked_in_message(store: Store, log_path: Path) -> None:
    talk(store, log_path, "My number is 0300-1234567")

    assert one_line(log_path, "message_in")["text"] == "My number is [PHONE]"
    assert "0300-1234567" not in log_path.read_text(encoding="utf-8")


def test_L4b_nested_values_masked(log_path: Path) -> None:
    from copilot.logs import log_event

    written = log_event(
        str(log_path),
        "tool_call",
        args={"emails": ["a@b.com"], "group": {"cnic": "42101-1234567-1"}},
    )

    assert written["args"] == {"emails": ["[EMAIL]"], "group": {"cnic": "[CNIC]"}}
    assert read_log(log_path) == [written]


def test_L4c_499_characters_kept(store: Store, log_path: Path) -> None:
    talk(store, log_path, "a" * 499)

    assert one_line(log_path, "message_in")["text"] == "a" * 499


def test_L4d_500_characters_kept(store: Store, log_path: Path) -> None:
    talk(store, log_path, "a" * 500)

    assert one_line(log_path, "message_in")["text"] == "a" * 500


def test_L4e_501_characters_cut(store: Store, log_path: Path) -> None:
    talk(store, log_path, "a" * 500 + "z")

    item = one_line(log_path, "message_in")
    assert item["text"] == "a" * 500
    assert item["chars"] == 501


def test_L4f_long_reply_cut(store: Store, log_path: Path) -> None:
    talk(store, log_path, "Hello", reply="b" * 500 + "z")

    assert one_line(log_path, "message_out")["text"] == "b" * 500


def test_L4g_api_key_never_logged(
    store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", FAKE_KEY)
    break_get_order(store, monkeypatch, f"bad key {FAKE_KEY}")
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1005"), "Sorry."])

    say(make_agent(model, store, log_path), f"My key is {FAKE_KEY}")

    assert one_line(log_path, "error")
    assert FAKE_KEY not in log_path.read_text(encoding="utf-8")


# L5: tool calls


def test_L5a_tool_call_details(store: Store, log_path: Path) -> None:
    look_up(store, log_path, "QB-1005")

    item = one_line(log_path, "tool_call")
    assert item["tool"] == "get_order"
    assert item["args"] == {"order_id": "QB-1005"}
    assert item["ok"] is True
    assert item["ms"] >= 0


def test_L5b_not_found_is_ok_true(store: Store, log_path: Path) -> None:
    from copilot.logs import summarize_logs

    look_up(store, log_path, "QB-9999")

    assert one_line(log_path, "tool_call")["ok"] is True
    assert summarize_logs(str(log_path))["tool_errors"] == 0


# L6: staff decisions


def test_L6a_approve_is_logged(store: Store, log_path: Path) -> None:
    decide_refund(store, log_path, {"type": "approve"})

    item = one_line(log_path, "approval")
    assert item["tool"] == "issue_refund"
    assert item["decision"] == "approve"


def test_L6b_reject_and_reason_are_logged(store: Store, log_path: Path) -> None:
    decide_refund(store, log_path, {"type": "reject", "message": REJECT_REASON})

    item = one_line(log_path, "approval")
    assert item["tool"] == "issue_refund"
    assert item["decision"] == "reject"
    assert item["reason"] == REJECT_REASON
    assert lines_of(log_path, "tool_call") == []


# L7: summary


def test_L7a_counts(log_path: Path) -> None:
    from copilot.logs import summarize_logs

    approval = {"tool": "issue_refund", "reason": ""}
    write_lines(
        log_path,
        [
            line("message_in", text="a", chars=1),
            line("message_in", text="b", chars=1),
            line("message_out", text="c"),
            line("message_out", text="d"),
            line("tool_call", tool="get_order", args={}, ok=True, ms=1),
            line("tool_call", tool="get_order", args={}, ok=False, ms=1),
            line("error", "ERROR", where="get_order", error="boom"),
            line("guardrail_blocked", "WARNING", rule="empty", text=""),
            line("prompt_leak_blocked", "WARNING"),
            line("chat_flagged", "WARNING", ticket_id="T-0001"),
            line("approval", decision="approve", **approval),
            line("approval", decision="auto", **approval),
            line("approval", decision="reject", **approval),
        ],
    )

    assert summarize_logs(str(log_path)) == {
        "messages_in": 2,
        "messages_out": 2,
        "tool_calls": 2,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 2,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L7b_exactly_eight_keys(log_path: Path) -> None:
    from copilot.logs import summarize_logs

    write_lines(log_path, [line("message_in", text="a", chars=1)])

    assert sorted(summarize_logs(str(log_path))) == sorted(SUMMARY_KEYS)


def test_L7c_missing_file_gives_zeros(tmp_path: Path) -> None:
    from copilot.logs import summarize_logs

    summary = summarize_logs(str(tmp_path / "nothing.jsonl"))

    assert summary == dict.fromkeys(SUMMARY_KEYS, 0)


# L8: seeing the log


def test_L8a_logs_shows_summary(log_path: Path) -> None:
    write_lines(log_path, numbered_lines(3))

    text = show_logs(log_path)

    for key in SUMMARY_KEYS:
        count = 3 if key == "messages_in" else 0
        assert re.search(rf"{key}\D*\b{count}\b", text), key


def test_L8b_last_20_of_25(log_path: Path) -> None:
    write_lines(log_path, numbered_lines(25))

    text = show_logs(log_path, "--last", "20")

    assert re.findall(r"line-\d\d", text) == [f"line-{n:02d}" for n in range(6, 26)]
    first = next(row for row in text.splitlines() if "line-06" in row)
    for part in ("14:05:09", "INFO", "message_in"):
        assert part in first


def test_L8c_last_20_of_3(log_path: Path) -> None:
    write_lines(log_path, numbered_lines(3))

    text = show_logs(log_path, "--last", "20")

    assert re.findall(r"line-\d\d", text) == ["line-01", "line-02", "line-03"]


# Edge case (spec section 5)


def test_edge_masked_before_cut(store: Store, log_path: Path) -> None:
    talk(store, log_path, "x" * 495 + " 0300-1234567")

    text = one_line(log_path, "message_in")["text"]
    assert len(text) == 500
    assert "0300" not in text
