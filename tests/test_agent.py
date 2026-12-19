"""Agent, approval and terminal chat tests (specs/02-agent-logs: R24 to R29 and G8).

Every test uses the fake model, a new store and a log in tmp_path. The code
under test is imported inside each test or helper, so each test fails on its own
while the code is not written yet.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import BaseMessage, ToolMessage
from langgraph.types import Command
from pydantic import Field

from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call

FIVE_TOOLS = ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]
POLICIES = Path(__file__).resolve().parent.parent / "data" / "policies.md"
QUESTION = "Where is my order qb1005?"
ANSWER = "Your order QB-1005 is out for delivery."
REJECT_REASON = "Photo does not show damage"
FAKE_KEY = "gsk_test_secret_1234567890"


class RecordingModel(FakeChatModel):
    """The fake model, also keeping the tool objects the agent gives it."""

    tools: list[Any] = Field(default_factory=list)

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        """Keep the tools, so a test can read their input names."""
        self.tools = list(tools)
        return super().bind_tools(tools, **kwargs)


class FailsOnceModel(FakeChatModel):
    """A fake model that cannot be reached on its first call."""

    failed: bool = False

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> Any:
        if not self.failed:
            self.failed = True
            raise ConnectionError("cannot reach the model")
        return super()._generate(messages, *args, **kwargs)


class Terminal:
    """A scripted terminal: gives typed lines and records everything shown."""

    def __init__(self, *lines: str) -> None:
        self.lines = list(lines)
        self.shown: list[str] = []

    def ask(self, prompt: str = "") -> str:
        """Stand in for input()."""
        self.shown.append(str(prompt))
        if not self.lines:
            raise AssertionError("The chat asked for more input than was scripted.")
        return self.lines.pop(0)

    def show(self, *parts: Any, **kwargs: Any) -> None:
        """Stand in for print()."""
        self.shown.append(" ".join(str(part) for part in parts))

    @property
    def text(self) -> str:
        """Everything shown, in order."""
        return "\n".join(self.shown)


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


def approve(agent: Any, thread_id: str = "chat-1") -> dict[str, Any]:
    """Staff approve the waiting refund."""
    return agent.invoke(Command(resume={"decisions": [{"type": "approve"}]}), config(thread_id))


def reject(agent: Any, reason: str, thread_id: str = "chat-1") -> dict[str, Any]:
    """Staff reject the waiting refund with a reason."""
    decision = {"type": "reject", "message": reason}
    return agent.invoke(Command(resume={"decisions": [decision]}), config(thread_id))


def tool_messages(model: FakeChatModel) -> list[ToolMessage]:
    """The tool results the model was given in its latest call."""
    return [m for m in model.calls[-1] if isinstance(m, ToolMessage)]


def tool_result(model: FakeChatModel) -> Any:
    """The latest tool result, read from JSON."""
    return json.loads(tool_messages(model)[-1].text)


def system_prompt(model: FakeChatModel) -> str:
    """The instructions the model received on its first call."""
    first = model.calls[0][0]
    assert first.type == "system"
    return first.text


def read_log(log_path: Path) -> list[dict[str, Any]]:
    """Read every log line."""
    return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]


def run_tool(store: Store, log_path: Path, message: str, name: str, **args: Any) -> FakeChatModel:
    """Let the model call one tool that needs no approval, then reply."""
    model = FakeChatModel(responses=[tool_call(name, **args), "Done."])
    result = say(make_agent(model, store, log_path), message)
    assert "__interrupt__" not in result
    return model


def waiting_refund(
    store: Store, log_path: Path, order_id: str, sku: str, reply: str = "Done."
) -> tuple[Any, FakeChatModel, dict[str, Any]]:
    """Ask for a refund and stop at the staff approval step."""
    call = tool_call("issue_refund", order_id=order_id, sku=sku, reason="damaged")
    model = FakeChatModel(responses=[call, reply])
    agent = make_agent(model, store, log_path)
    result = say(agent, f"Please refund {sku} in {order_id}, it is damaged")
    return agent, model, result


def chat(model: FakeChatModel, store: Store, log_path: Path, *lines: str) -> Terminal:
    """Run the terminal chat with typed lines until it ends."""
    from copilot.cli import main

    terminal = Terminal(*lines)
    code = main(
        ["chat"],
        model=model,
        store=store,
        input_fn=terminal.ask,
        output_fn=terminal.show,
        log_path=str(log_path),
    )
    assert code == 0
    return terminal


def break_get_order(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the order lookup raise an error."""

    def broken(order_id: str) -> None:
        raise RuntimeError("database exploded")

    monkeypatch.setattr(store, "get_order", broken)


# R24: the five tools


def test_R24a_exactly_five_tools_with_contract_inputs(store: Store, log_path: Path) -> None:
    from copilot.agent import TOOL_NAMES

    model = RecordingModel(responses=["Hello."])
    say(make_agent(model, store, log_path), "Hello")

    assert TOOL_NAMES == FIVE_TOOLS
    tools = {tool.name: tool for tool in model.tools}
    assert sorted(tools) == sorted(FIVE_TOOLS)
    assert {name: list(tool.args) for name, tool in tools.items()} == {
        "get_order": ["order_id"],
        "find_products": ["query"],
        "check_refund": ["order_id", "sku", "reason"],
        "issue_refund": ["order_id", "sku", "reason"],
        "create_ticket": ["summary", "category", "priority", "order_id"],
    }
    required = tools["create_ticket"].tool_call_schema.model_json_schema()["required"]
    assert sorted(required) == ["category", "priority", "summary"]


def test_R24b_get_order_gives_QB_1005(store: Store, log_path: Path) -> None:
    model = run_tool(store, log_path, QUESTION, "get_order", order_id="qb1005")

    order = tool_result(model)
    assert order["order_id"] == "QB-1005"
    assert order["status"] == "out_for_delivery"
    assert order["placed_on"] == "2026-12-21"
    assert order["delivered_on"] is None
    assert [item["name"] for item in order["items"]] == [
        "Cooking oil (5 litres)",
        "Bananas (1 dozen)",
    ]
    assert order["total"] == 3270
    assert order["phone"] == "0382-*****11"
    assert "0382-1679011" not in tool_messages(model)[-1].text


def test_R24c_unknown_order_is_not_found(store: Store, log_path: Path) -> None:
    model = FakeChatModel(
        responses=[tool_call("get_order", order_id="QB-9999"), "I could not find it.", "Yes."]
    )
    agent = make_agent(model, store, log_path)

    say(agent, "Where is my order QB-9999?")
    assert "not found" in tool_messages(model)[-1].text
    assert say(agent, "Are you sure?")["messages"][-1].text == "Yes."


def test_R24d_find_products_milk(store: Store, log_path: Path) -> None:
    model = run_tool(store, log_path, "Do you have milk?", "find_products", query="milk")

    assert tool_result(model) == [
        {
            "sku": "F-102",
            "name": "Fresh milk (1 litre)",
            "category": "fresh",
            "price": 260,
            "in_stock": True,
        }
    ]


def test_R24e_check_refund_spoiled_milk(store: Store, log_path: Path) -> None:
    model = run_tool(
        store,
        log_path,
        "The milk in QB-1001 was spoiled",
        "check_refund",
        order_id="QB-1001",
        sku="F-102",
        reason="expired",
    )

    result = tool_result(model)
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R24f_approved_refund_is_paid(store: Store, log_path: Path) -> None:
    agent, model, _ = waiting_refund(store, log_path, "QB-1003", "E-401")
    approve(agent)

    result = tool_result(model)
    assert result["refund_id"] == "RF-0001"
    assert result["amount"] == 6500


def test_R24g_approved_refund_still_refused_by_store(store: Store, log_path: Path) -> None:
    agent, model, _ = waiting_refund(store, log_path, "QB-1004", "H-301")
    approve(agent)

    result = tool_result(model)
    assert result["ok"] is False
    assert result["error"]
    assert store.list_refunds() == []


def test_R24h_create_ticket(store: Store, log_path: Path) -> None:
    model = run_tool(
        store,
        log_path,
        "Please cancel order QB-1022",
        "create_ticket",
        summary="Customer wants to cancel",
        category="other",
        priority="normal",
        order_id="QB-1022",
    )

    assert tool_result(model)["ticket_id"] == "T-0001"
    assert store.list_tickets()[0]["order_id"] == "QB-1022"


def test_R24i_other_tools_need_no_approval(store: Store, log_path: Path) -> None:
    calls = [
        tool_call("get_order", order_id="QB-1001"),
        tool_call("find_products", query="milk"),
        tool_call("check_refund", order_id="QB-1001", sku="F-102", reason="expired"),
        tool_call("create_ticket", summary="Help", category="other", priority="low"),
    ]
    model = FakeChatModel(responses=[*calls, "Done."])

    result = say(make_agent(model, store, log_path), "Please help with QB-1001")

    assert "__interrupt__" not in result
    assert len(tool_messages(model)) == 4
    assert all(message.status == "success" for message in tool_messages(model))


# G8: staff approval


def test_G8a_refund_waits_for_staff(store: Store, log_path: Path) -> None:
    _, model, result = waiting_refund(store, log_path, "QB-1003", "E-401")

    request = result["__interrupt__"][0].value["action_requests"][0]
    assert request["name"] == "issue_refund"
    assert request["args"] == {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}
    assert store.list_refunds() == []
    assert model.call_count == 1


def test_G8b_approve_pays_and_replies(store: Store, log_path: Path) -> None:
    agent, _, _ = waiting_refund(store, log_path, "QB-1003", "E-401", "Your refund is RF-0001.")
    result = approve(agent)

    refunds = store.list_refunds()
    assert [(r["refund_id"], r["amount"]) for r in refunds] == [("RF-0001", 6500)]
    assert result["messages"][-1].text == "Your refund is RF-0001."


def test_G8c_reject_pays_nothing(store: Store, log_path: Path) -> None:
    agent, model, _ = waiting_refund(
        store, log_path, "QB-1003", "E-401", "Sorry, the refund was not approved."
    )
    result = reject(agent, REJECT_REASON)

    assert store.list_refunds() == []
    assert REJECT_REASON in tool_messages(model)[-1].text
    assert result["messages"][-1].text == "Sorry, the refund was not approved."


# R25: instructions


def test_R25a_prompt_contains_policies(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["Hello."])
    say(make_agent(model, store, log_path), "Hello")

    prompt = system_prompt(model)
    assert POLICIES.read_text(encoding="utf-8").strip() in prompt
    assert "The delivery fee is not refunded" in prompt


def test_R25b_prompt_contains_behaviour_rules(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["Hello."])
    say(make_agent(model, store, log_path), "Hello")

    prompt = system_prompt(model).lower()
    for phrase in (
        "never invent",
        "before promising",
        "customer's language",
        "roman urdu",
        "only about quickbasket",
        "create a ticket",
    ):
        assert phrase in prompt, phrase


@pytest.mark.skip(reason="R25c needs the real AI: checked by hand (tasks.md, task 13)")
def test_R25c_roman_urdu_reply() -> None:
    """The language of a real reply cannot be tested with a scripted model."""


# R26: memory


def test_R26a_same_chat_remembers_the_order(store: Store, log_path: Path) -> None:
    model = FakeChatModel(
        responses=[tool_call("get_order", order_id="qb1005"), ANSWER, "Oil and bananas."]
    )
    agent = make_agent(model, store, log_path)
    say(agent, QUESTION)
    say(agent, "What is in it?")

    seen = [message.text for message in model.calls[-1]]
    assert QUESTION in seen
    assert ANSWER in seen
    assert "What is in it?" in seen


def test_R26b_new_chat_shares_nothing(store: Store, log_path: Path) -> None:
    model = FakeChatModel(
        responses=[tool_call("get_order", order_id="qb1005"), ANSWER, "Which order?"]
    )
    agent = make_agent(model, store, log_path)
    say(agent, QUESTION, "chat-1")
    say(agent, "What is in it?", "chat-2")

    seen = [message.text for message in model.calls[-1] if message.type != "system"]
    assert seen == ["What is in it?"]


# R27: terminal chat


def test_R27a_tool_name_shown_before_reply(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1005"), ANSWER])

    text = chat(model, store, log_path, QUESTION, "exit").text

    assert "Using get_order..." in text
    assert text.index("Using get_order...") < text.index(ANSWER)


def test_R27b_reply_printed_once(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1005"), ANSWER])

    terminal = chat(model, store, log_path, QUESTION, "exit")

    assert terminal.text.count(ANSWER) == 1
    assert any(ANSWER in shown for shown in terminal.shown)


def test_R27c_new_and_exit(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["First reply.", "Second reply."])

    terminal = chat(model, store, log_path, "Hello", "new", "What is in it?", "exit")

    assert terminal.lines == []
    ids = [line["thread_id"] for line in read_log(log_path) if line["event"] == "message_in"]
    assert len(ids) == 2
    assert ids[0] != ids[1]
    seen = [message.text for message in model.calls[-1] if message.type != "system"]
    assert seen == ["What is in it?"]


# R28: broken tools


def test_R28a_broken_tool_does_not_crash(
    store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    break_get_order(store, monkeypatch)
    model = FakeChatModel(
        responses=[
            tool_call("get_order", order_id="qb1005"),
            "Sorry, shall I open a ticket?",
            "Sure.",
        ]
    )
    agent = make_agent(model, store, log_path)

    say(agent, QUESTION)
    failure = tool_messages(model)[-1]
    assert failure.status == "error"
    assert "ticket" in failure.text.lower()
    assert "database exploded" not in failure.text
    assert say(agent, "Yes please")["messages"][-1].text == "Sure."


def test_R28b_broken_tool_is_logged(
    store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    break_get_order(store, monkeypatch)
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1005"), "Sorry."])

    say(make_agent(model, store, log_path), QUESTION)

    lines = read_log(log_path)
    calls = [line for line in lines if line["event"] == "tool_call"]
    errors = [line for line in lines if line["event"] == "error"]
    assert [line["ok"] for line in calls] == [False]
    assert [line["where"] for line in errors] == ["get_order"]


# R29: settings


def test_R29a_model_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot.config import get_model

    monkeypatch.setenv("MODEL", "groq:test-model")
    monkeypatch.setenv("GROQ_API_KEY", FAKE_KEY)
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")

    # Making the model does not call it.
    assert get_model().model_name == "test-model"


@pytest.mark.parametrize("missing", ["MODEL", "GROQ_API_KEY"])
def test_R29b_missing_setting_stops_clearly(
    missing: str, store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from copilot.cli import main

    # Set both, then remove one, after .env has already been read by the import.
    monkeypatch.setenv("MODEL", "groq:test-model")
    monkeypatch.setenv("GROQ_API_KEY", FAKE_KEY)
    monkeypatch.delenv(missing)
    terminal = Terminal()

    code = main(
        ["chat"],
        store=store,
        input_fn=terminal.ask,
        output_fn=terminal.show,
        log_path=str(log_path),
    )

    assert code != 0
    assert missing in terminal.text
    assert FAKE_KEY not in terminal.text


# Edge cases (spec sections 5 and 7)


def test_edge_blank_line_is_ignored(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[])

    chat(model, store, log_path, "", "   ", "exit")

    assert model.call_count == 0
    assert not log_path.exists() or read_log(log_path) == []


def test_edge_model_unreachable_chat_stays_open(store: Store, log_path: Path) -> None:
    model = FailsOnceModel(responses=["I am back."])

    terminal = chat(model, store, log_path, "Hello", "Hello again", "exit")

    assert "sorry" in terminal.text.lower()
    assert "I am back." in terminal.text
    errors = [line for line in read_log(log_path) if line["event"] == "error"]
    assert [line["where"] for line in errors] == ["model"]


def test_edge_bad_approval_answer_asks_again(store: Store, log_path: Path) -> None:
    call = tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged")
    model = FakeChatModel(responses=[call, "Sorry, it was not approved."])

    terminal = chat(
        model,
        store,
        log_path,
        "Refund the kettle in QB-1003, it is damaged",
        "maybe",
        "reject",
        "",
        REJECT_REASON,
        "exit",
    )

    assert terminal.lines == []
    assert store.list_refunds() == []
    approvals = [line for line in read_log(log_path) if line["event"] == "approval"]
    assert [(a["decision"], a["reason"]) for a in approvals] == [("reject", REJECT_REASON)]
    for detail in ("QB-1003", "E-401", "damaged", "Sorry, it was not approved."):
        assert detail in terminal.text
