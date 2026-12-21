"""The staff terminal: `chat`, `logs`, `logs --last N` and `triage "message"` (R27, L8)."""

import argparse
import secrets
import string
import sys
from collections.abc import Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.config import ConfigError, get_model
from copilot.guardrails import REFUSAL_REPLY
from copilot.logs import log_event, mask_text, read_events, summarize_logs
from copilot.safety import check_input
from copilot.store import Store
from copilot.triage import triage_message

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
LOG_BLOCKED_TEXT_MAX = 200  # G3: characters of a blocked message in the log
SORRY = "Copilot: Sorry, something went wrong and I could not answer. Please try again."

Ask = Callable[[str], str]
Show = Callable[..., Any]


def _new_chat_id() -> str:
    """A new random chat ID (R26). Letters only, so it is never masked as a number."""
    return "".join(secrets.choice(string.ascii_lowercase) for _ in range(16))


def _ask_decision(
    action: dict[str, Any], store: Store, input_fn: Ask, output_fn: Show
) -> dict[str, str]:
    """Show one waiting refund and ask staff to approve or reject it (G8)."""
    args = action["args"]
    # G8: the amount comes from the store's own check, never from the AI.
    check = store.check_refund(
        args.get("order_id", ""), args.get("sku", ""), args.get("reason", "")
    )
    output_fn("Approval needed: refund")
    output_fn(
        f"  Order: {args.get('order_id', '?')}   Item: {args.get('sku', '?')}"
        f"   Reason: {args.get('reason', '?')}   Amount: Rs {check['amount']:,}"
    )
    if not check["eligible"]:
        output_fn(f"  The store will refuse this: {check['message']}")  # G8, G10
    answer = ""
    while answer not in ("approve", "reject"):  # G8: ask again for anything else
        answer = input_fn("Approve or reject? ").strip().lower()
    if answer == "approve":
        return {"type": "approve"}
    reason = ""
    while not reason:  # G8: a reject needs a reason
        reason = input_fn("Reason: ").strip()
    return {"type": "reject", "message": reason}


def _answer(
    agent: Any, store: Store, line: str, thread_id: str, input_fn: Ask, output_fn: Show
) -> None:
    """Answer one message: show the tools used, then the finished reply (R27)."""
    config = {"configurable": {"thread_id": thread_id}}
    payload: Any = {"messages": [{"role": "user", "content": line}]}
    while payload is not None:
        actions: list[dict[str, Any]] = []
        for chunk in agent.stream(payload, config, stream_mode="updates"):
            if "__interrupt__" in chunk:
                actions = chunk["__interrupt__"][0].value["action_requests"]
                continue
            for message in (chunk.get("model") or {}).get("messages", []):
                if not isinstance(message, AIMessage):
                    continue
                for call in message.tool_calls:
                    # R27: show each tool; a refund is shown only once it is approved.
                    if call["name"] != "issue_refund":
                        output_fn(f"Using {call['name']}...")
        payload = None
        if actions:
            decisions = [
                _ask_decision(action, store, input_fn, output_fn) for action in actions
            ]
            for decision in decisions:
                if decision["type"] == "approve":
                    output_fn("Using issue_refund...")  # R27
            payload = Command(resume={"decisions": decisions})
    # G3, G6, G9: read the finished chat, so block and limit replies show and a leak never does.
    reply = agent.get_state(config).values["messages"][-1].text
    output_fn(f"Copilot: {reply}")  # R27: the reply appears once, when it is complete


def _chat(agent: Any, store: Store, input_fn: Ask, output_fn: Show, log_path: str) -> None:
    """Read messages until "exit" (R27)."""
    thread_id = _new_chat_id()
    output_fn('Type a message. "new" starts a new chat, "exit" ends.')
    while True:
        try:
            line = input_fn("You: ")
            command = line.strip().lower()
            if not command:
                continue  # A blank line is ignored.
            if command == "exit":  # R27
                return
            if command == "new":  # R26, R27
                thread_id = _new_chat_id()
                output_fn("Started a new chat.")
                continue
            _answer(agent, store, line, thread_id, input_fn, output_fn)
        except (EOFError, KeyboardInterrupt):
            return
        except Exception as error:  # R28: the chat never crashes
            log_event(
                log_path,
                "error",
                "ERROR",
                thread_id=thread_id,
                where="model",
                error=f"{type(error).__name__}: {error}",
            )
            output_fn(SORRY)


def _format_line(event: dict[str, Any]) -> str:
    """One log line in an easy-to-read form (L8)."""
    head = ("time", "level", "event", "thread_id")
    details = "  ".join(f"{key}={value}" for key, value in event.items() if key not in head)
    return f"{event.get('time')}  {event.get('level')}  {event.get('event')}  {details}".rstrip()


def _show_logs(log_path: str, last: int | None, output_fn: Show) -> None:
    """Print the summary, or the last few lines (L8)."""
    if last is None:
        for key, count in summarize_logs(log_path).items():
            output_fn(f"{key}: {count}")  # L7, L8
        return
    events = read_events(log_path)
    for event in events[-last:] if last > 0 else []:  # L8
        output_fn(_format_line(event))


def _run_triage(message: str, model: Any, output_fn: Show, log_path: str) -> int:
    """Print the six triage lines, or the refusal reply for a blocked message (G1 to G3)."""
    rule = check_input(message)  # G1, G2: before the AI, like a chat message
    if rule is not None:
        log_event(
            log_path,
            "guardrail_blocked",
            "WARNING",
            rule=rule,  # G3
            text=mask_text(message)[:LOG_BLOCKED_TEXT_MAX],  # G3: mask first, then cut
        )
        output_fn(REFUSAL_REPLY)
        return 0
    result = triage_message(message, model)
    for name, value in result.model_dump().items():
        if value is None:
            value = "none"  # R19: no order ID
        elif isinstance(value, bool):
            value = "true" if value else "false"
        output_fn(f"{name}: {value}")
    return 0


def _parse(argv: list[str] | None) -> argparse.Namespace:
    """Read the command words."""
    parser = argparse.ArgumentParser(prog="python -m copilot.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("chat", help="chat with the copilot")
    logs = commands.add_parser("logs", help="show the log summary")
    logs.add_argument("--last", type=int, help="show the last N log lines instead")
    triage = commands.add_parser("triage", help="sort one customer message")
    triage.add_argument("message", help="the customer message")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    model: BaseChatModel | None = None,
    store: Store | None = None,
    input_fn: Ask = input,
    output_fn: Show = print,
    log_path: str = DEFAULT_LOG_PATH,
) -> int:
    """Run one command and give the exit code."""
    args = _parse(argv)
    if args.command == "logs":
        _show_logs(log_path, args.last, output_fn)
        return 0
    try:
        # R29: the model comes from the settings unless one is passed in.
        chat_model = model if model is not None else get_model()
        chat_store = None if args.command == "triage" else (store or Store())
    except ConfigError as error:
        output_fn(f"Setup problem: {error}")  # R29: a clear message, without the key
        return 1
    if args.command == "triage":
        return _run_triage(args.message, chat_model, output_fn, log_path)
    assert chat_store is not None
    agent = build_agent(chat_model, chat_store, log_path=log_path)
    _chat(agent, chat_store, input_fn, output_fn, log_path)
    return 0


if __name__ == "__main__":
    # R25: Urdu replies must print on any Windows terminal.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
