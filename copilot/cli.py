"""The staff terminal: `chat`, `logs`, `triage`, `rebuild-index` and `staff` (R27, L8, T11)."""

import argparse
import sys
from collections.abc import Callable
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver

from copilot.agent import build_agent
from copilot.config import (
    ConfigError,
    db_path,
    get_embeddings,
    get_model,
    get_vector_client,
    help_index,
)
from copilot.guardrails import REFUSAL_REPLY
from copilot.logs import log_event, mask_text, read_events, summarize_logs
from copilot.safety import check_input
from copilot.service import STATUS_APPROVAL, ChatService, PendingRefund, TurnResult, new_chat_id
from copilot.store import Store
from copilot.triage import triage_message

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
LOG_BLOCKED_TEXT_MAX = 200  # G3: characters of a blocked message in the log

Ask = Callable[[str], str]
Show = Callable[..., Any]


def _ask_decision(pending: PendingRefund, input_fn: Ask, output_fn: Show) -> dict[str, str]:
    """Show one waiting refund and ask staff to approve or reject it (G8)."""
    output_fn("Approval needed: refund")
    # G8: the amount comes from the store's own check, never from the AI.
    output_fn(
        f"  Order: {pending.order_id}   Item: {pending.sku}"
        f"   Reason: {pending.reason}   Amount: Rs {pending.amount:,}"
    )
    if not pending.eligible:
        output_fn(f"  The store will refuse this: {pending.message}")  # G8, G10
    answer = ""
    while answer not in ("approve", "reject"):  # G8: ask again for anything else
        answer = input_fn("Approve or reject? ").strip().lower()
    if answer == "approve":
        return {"type": "approve"}
    reason = ""
    while not reason:  # G8: a reject needs a reason
        reason = input_fn("Reason: ").strip()
    return {"type": "reject", "message": reason}


def _settle(
    service: ChatService, result: TurnResult, input_fn: Ask, output_fn: Show
) -> TurnResult:
    """Ask staff about every waiting refund until the copilot has finished (G8)."""
    show_tool = lambda name: output_fn(f"Using {name}...")  # noqa: E731  R27
    while result.status == STATUS_APPROVAL:
        decisions = [_ask_decision(item, input_fn, output_fn) for item in result.pending]
        result = service.decide_all(result.thread_id, decisions, on_tool=show_tool)
    return result


def _answer(
    service: ChatService, line: str, thread_id: str, input_fn: Ask, output_fn: Show
) -> None:
    """Answer one message: show the tools used, then the finished reply (R27)."""
    waiting = service.pending(thread_id)
    if waiting:  # a refund still waits (after an error): staff decide it first
        first = TurnResult(STATUS_APPROVAL, thread_id, None, waiting, [])
        output_fn(f"Copilot: {_settle(service, first, input_fn, output_fn).reply}")
    result = service.send(
        thread_id, line, on_tool=lambda name: output_fn(f"Using {name}...")  # R27
    )
    result = _settle(service, result, input_fn, output_fn)
    output_fn(f"Copilot: {result.reply}")  # R27: the reply appears once, when it is complete


def _chat(service: ChatService, input_fn: Ask, output_fn: Show) -> None:
    """Read messages until "exit" (R27)."""
    thread_id = new_chat_id()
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
                thread_id = new_chat_id()
                output_fn("Started a new chat.")
                continue
            _answer(service, line, thread_id, input_fn, output_fn)
        except (EOFError, KeyboardInterrupt):
            return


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


def _rebuild_index(client: Any, embeddings: Embeddings | None, output_fn: Show) -> int:
    """Build the help index again and print the numbers (K5)."""
    # imported here, so the Phase 1 commands do not load it
    from copilot.knowledge import HelpIndexError, build_index

    try:
        numbers = build_index(
            client if client is not None else get_vector_client(),
            embeddings if embeddings is not None else get_embeddings(),
            collection=help_index(),
        )
    except ConfigError as error:
        output_fn(f"Setup problem: {error}")
        return 1
    except (HelpIndexError, FileNotFoundError) as error:
        output_fn(f"The help index was not built. {error}")
        return 1
    except Exception as error:
        # G18: only the kind of error, because its text could hold the key
        output_fn(
            f"The help index was not built ({type(error).__name__}). "
            "Check your internet and .env, then run it again."
        )
        return 1
    output_fn(f"Pages: {numbers['pages']}")
    output_fn(f"Chunks: {numbers['chunks']}")
    return 0


def _ticket_line(ticket: dict[str, Any]) -> str:
    """One ticket on one line of the list (T11)."""
    return (
        f"{ticket['ticket_id']}  {ticket['priority']:<6}  {ticket['status']:<19}  "
        f"{ticket['reason']:<15}  {ticket['order_id'] or '-':<7}  {ticket['summary']}"
    )


def _show_ticket(ticket: dict[str, Any], output_fn: Show) -> None:
    """Every field of one ticket (T11)."""
    for name, value in ticket.items():
        output_fn(f"{name}: {'-' if value in (None, '') else value}")


def _run_staff(
    args: argparse.Namespace, desk: Any, store: Store | None, output_fn: Show, log_path: str
) -> int:
    """Run one staff command on the customer tickets (T11). Gives 1 when it is refused."""
    # imported here, so the Phase 1 commands do not load it
    from copilot.customer_agent import log_customer_event
    from copilot.tickets import TicketDesk, approve_refund_ticket, reject_refund_ticket

    desk = desk if desk is not None else TicketDesk(db_path())
    if args.action == "tickets":
        waiting = desk.open_tickets()
        for row in waiting:
            output_fn(_ticket_line(row))
        if not waiting:
            output_fn("No open tickets.")
        return 0
    if args.action == "ticket":
        ticket = desk.get(args.ticket_id)
        if ticket is None:
            output_fn(f"Not done: There is no ticket {args.ticket_id}.")
            return 1
        _show_ticket(ticket, output_fn)
        return 0

    if args.action == "reply":
        done = desk.reply(args.ticket_id, args.text)
    elif args.action == "status":
        done = desk.set_status(args.ticket_id, args.status)
    elif args.action == "approve":
        the_store = store if store is not None else Store(db_path=db_path())
        done = approve_refund_ticket(desk, the_store, args.ticket_id)
    else:
        done = reject_refund_ticket(desk, args.ticket_id, args.reason)
    if not done["ok"]:
        output_fn(f"Not done: {done['error']}")
        return 1
    ticket = desk.get(args.ticket_id)
    number, customer_id = ticket["ticket_id"], ticket["customer_id"]
    if "refund_id" in done:
        log_customer_event(
            log_path, "refund_paid", customer_id,
            refund_id=done["refund_id"], amount=done["amount"],
        )  # fmt: skip
        output_fn(f"Paid Rs {done['amount']:,}. Refund number: {done['refund_id']}.")
    # T12: only the number and the status, never the text of a reply
    log_customer_event(
        log_path, "ticket_updated", customer_id, ticket_id=number, status=ticket["status"]
    )
    output_fn(f"{number} is now {ticket['status']}.")
    return 0


def _add_staff_commands(commands: Any) -> None:
    """The words of the staff commands (T11)."""
    staff = commands.add_parser("staff", help="work on the customer tickets")
    actions = staff.add_subparsers(dest="action", required=True)
    actions.add_parser("tickets", help="list the open tickets, urgent first")
    for name, extra, about in (
        ("ticket", None, "show one ticket"),
        ("reply", "text", "answer the customer"),
        ("status", "status", "change the status"),
        ("approve", None, "pay the refund of a ticket"),
        ("reject", "reason", "refuse the refund of a ticket"),
    ):
        action = actions.add_parser(name, help=about)
        action.add_argument("ticket_id", help="for example T-0001")
        if extra is not None:
            action.add_argument(extra)


def _parse(argv: list[str] | None) -> argparse.Namespace:
    """Read the command words."""
    parser = argparse.ArgumentParser(prog="python -m copilot.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("chat", help="chat with the copilot")
    logs = commands.add_parser("logs", help="show the log summary")
    logs.add_argument("--last", type=int, help="show the last N log lines instead")
    triage = commands.add_parser("triage", help="sort one customer message")
    triage.add_argument("message", help="the customer message")
    commands.add_parser("rebuild-index", help="build the help center index again")
    _add_staff_commands(commands)
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    model: BaseChatModel | None = None,
    store: Store | None = None,
    client: Any = None,
    embeddings: Embeddings | None = None,
    desk: Any = None,
    input_fn: Ask = input,
    output_fn: Show = print,
    log_path: str = DEFAULT_LOG_PATH,
) -> int:
    """Run one command and give the exit code."""
    args = _parse(argv)
    if args.command == "logs":
        _show_logs(log_path, args.last, output_fn)
        return 0
    if args.command == "rebuild-index":  # K5: needs no chat model
        return _rebuild_index(client, embeddings, output_fn)
    if args.command == "staff":  # T11: needs no chat model
        return _run_staff(args, desk, store, output_fn, log_path)
    try:
        # R29: the model comes from the settings unless one is passed in.
        chat_model = model if model is not None else get_model()
        chat_store = None if args.command == "triage" else (store or Store(db_path=db_path()))
    except ConfigError as error:
        output_fn(f"Setup problem: {error}")  # R29: a clear message, without the key
        return 1
    if args.command == "triage":
        return _run_triage(args.message, chat_model, output_fn, log_path)
    assert chat_store is not None
    agent = build_agent(chat_model, chat_store, InMemorySaver(), log_path=log_path)
    _chat(ChatService(agent, chat_store, log_path), input_fn, output_fn)
    return 0


if __name__ == "__main__":
    # R25: Urdu replies must print on any Windows terminal.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
