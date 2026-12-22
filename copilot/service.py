"""The chat engine shared by the terminal and the web service (specs/phase1/05-backend).

It runs a customer message, finds a refund that waits for staff, and resumes it
with the staff decision. The terminal (cli.py) and the service (api.py) are thin
front ends on top of it, so they behave the same.
"""

import secrets
import string
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import Command

from copilot.logs import log_event
from copilot.store import Store

SORRY_TEXT = "Sorry, something went wrong and I could not answer. Please try again."  # R28
STATUS_REPLY = "reply"
STATUS_APPROVAL = "approval_needed"

OnTool = Callable[[str], Any]


@dataclass(frozen=True)
class PendingRefund:
    """A refund that waits for staff (B3). The numbers come from the store, never the AI (G8)."""

    thread_id: str
    order_id: str
    sku: str
    reason: str
    amount: int
    eligible: bool
    message: str


@dataclass(frozen=True)
class TurnResult:
    """The answer of one chat step (B2)."""

    status: str
    thread_id: str
    reply: str | None
    pending: list[PendingRefund] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)


class RefundWaiting(Exception):
    """B8: a message came while a refund waits."""

    def __init__(self, pending: list[PendingRefund]) -> None:
        super().__init__("A refund is waiting for staff.")
        self.pending = pending


class NothingWaiting(Exception):
    """B9: a decision came for a chat with no waiting refund."""


class SeveralWaiting(Exception):
    """B10: one decision came for a chat with more than one waiting refund."""

    def __init__(self, pending: list[PendingRefund]) -> None:
        super().__init__("More than one refund is waiting for staff.")
        self.pending = pending


class UnknownChat(Exception):
    """B9: a decision came for a chat the service has never seen."""


def new_chat_id() -> str:
    """A new random chat ID (R26). Letters only, so it is never masked as a number."""
    return "".join(secrets.choice(string.ascii_lowercase) for _ in range(16))


def _check_decisions(decisions: list[dict[str, str]], waiting: list[PendingRefund]) -> None:
    """Check every decision before anything runs, so a bad batch pays nothing (G8)."""
    if len(decisions) != len(waiting):
        raise ValueError("Give exactly one decision for each waiting refund.")
    for decision in decisions:
        kind = decision.get("type")
        if kind not in ("approve", "reject"):
            raise ValueError("A decision must be approve or reject.")
        if kind == "reject" and not str(decision.get("message", "")).strip():
            raise ValueError("A reject needs a reason.")  # G8


class ChatService:
    """Runs chats for one agent and one store. One object per running program."""

    def __init__(self, agent: Any, store: Store, log_path: str) -> None:
        self._agent = agent
        self._store = store
        self._log_path = str(log_path)
        self._seen: set[str] = set()  # B1c, B9b
        self._waiting: dict[str, int] = {}  # B11: chat -> order in which it started to wait
        self._counter = 0
        self._locks: dict[str, threading.Lock] = {}  # B22
        self._guard = threading.Lock()

    # Waiting refunds

    def pending(self, thread_id: str) -> list[PendingRefund]:
        """The refunds that wait in one chat, read from the saved state (B3)."""
        state = self._agent.get_state(self._config(thread_id))
        waiting: list[PendingRefund] = []
        for interrupt in state.interrupts:
            for action in interrupt.value["action_requests"]:
                args = action["args"]
                # G8: the amount comes from the store's own check, never from the AI.
                check = self._store.check_refund(
                    args.get("order_id", ""), args.get("sku", ""), args.get("reason", "")
                )
                eligible = bool(check["eligible"])
                waiting.append(
                    PendingRefund(
                        thread_id=thread_id,
                        order_id=str(args.get("order_id", "")),
                        sku=str(args.get("sku", "")),
                        reason=str(args.get("reason", "")),
                        amount=int(check["amount"]) if eligible else 0,
                        eligible=eligible,
                        message=str(check["message"]),
                    )
                )
        return waiting

    def all_pending(self) -> list[PendingRefund]:
        """Every waiting refund of every chat, oldest first (B11)."""
        with self._guard:
            order = sorted(self._waiting, key=lambda thread_id: self._waiting[thread_id])
        everything: list[PendingRefund] = []
        for thread_id in order:
            everything.extend(self._refresh_waiting(thread_id))
        return everything

    # Messages and decisions

    def send(self, thread_id: str, text: str, on_tool: OnTool | None = None) -> TurnResult:
        """Run one customer message (B1). Refused while a refund waits (B8)."""
        with self._lock_for(thread_id):
            self._seen.add(thread_id)
            waiting = self.pending(thread_id)
            if waiting:
                raise RefundWaiting(waiting)  # B8: the AI is not asked, nothing is logged
            payload = {"messages": [{"role": "user", "content": text}]}
            return self._run(thread_id, payload, on_tool, approved=0)

    def decide_one(
        self, thread_id: str, decision: dict[str, str], on_tool: OnTool | None = None
    ) -> TurnResult:
        """Decide the one refund that waits in a chat (B5, B9, B10)."""
        return self._decide(thread_id, [decision], on_tool, single=True)

    def decide_all(
        self, thread_id: str, decisions: list[dict[str, str]], on_tool: OnTool | None = None
    ) -> TurnResult:
        """Decide every waiting refund of a chat, one decision each (G8)."""
        return self._decide(thread_id, decisions, on_tool, single=False)

    def _decide(
        self,
        thread_id: str,
        decisions: list[dict[str, str]],
        on_tool: OnTool | None,
        single: bool,
    ) -> TurnResult:
        """Check, then resume, under the chat's lock so one refund is decided once (B7, B22)."""
        with self._lock_for(thread_id):
            if thread_id not in self._seen:
                raise UnknownChat(thread_id)  # B9
            waiting = self.pending(thread_id)
            if not waiting:
                self._refresh_waiting(thread_id)
                raise NothingWaiting()  # B9
            if single and len(waiting) > 1:
                raise SeveralWaiting(waiting)  # B10
            _check_decisions(decisions, waiting)
            approved = sum(1 for decision in decisions if decision["type"] == "approve")
            return self._run(
                thread_id, Command(resume={"decisions": decisions}), on_tool, approved
            )

    # Running the agent

    def _run(
        self, thread_id: str, payload: Any, on_tool: OnTool | None, approved: int
    ) -> TurnResult:
        """Stream the agent, collect the tools used and build the turn result (B2, B4)."""
        config = self._config(thread_id)
        tools_used: list[str] = []
        for _ in range(approved):
            # B4: issue_refund is listed only in the step where staff approve it.
            tools_used.append("issue_refund")
            self._tell(on_tool, "issue_refund")
        try:
            for chunk in self._agent.stream(payload, config, stream_mode="updates"):
                for message in (chunk.get("model") or {}).get("messages", []):
                    if not isinstance(message, AIMessage):
                        continue
                    for call in message.tool_calls:
                        if call["name"] != "issue_refund":  # B4: not before approval
                            tools_used.append(call["name"])
                            self._tell(on_tool, call["name"])
            waiting = self.pending(thread_id)
            self._refresh_waiting(thread_id)
            if waiting:
                return TurnResult(STATUS_APPROVAL, thread_id, None, waiting, tools_used)
            # G3, G6, G9: read the finished chat, so block and limit replies show and a leak never does.
            reply = self._agent.get_state(config).values["messages"][-1].text
            return TurnResult(STATUS_REPLY, thread_id, reply, [], tools_used)
        except Exception as error:  # R28, B21: the service never crashes
            log_event(
                self._log_path,
                "error",
                "ERROR",
                thread_id=thread_id,
                where="model",
                error=f"{type(error).__name__}: {error}",
            )
            self._refresh_waiting(thread_id)
            return TurnResult(STATUS_REPLY, thread_id, SORRY_TEXT, [], tools_used)

    @staticmethod
    def _tell(on_tool: OnTool | None, name: str) -> None:
        """Tell the front end that a tool was used (R27)."""
        if on_tool is not None:
            on_tool(name)

    def _refresh_waiting(self, thread_id: str) -> list[PendingRefund]:
        """Remember in which order chats started to wait; forget chats that no longer wait (B11)."""
        waiting = self.pending(thread_id)
        with self._guard:
            if waiting and thread_id not in self._waiting:
                self._counter += 1
                self._waiting[thread_id] = self._counter
            elif not waiting:
                self._waiting.pop(thread_id, None)
        return waiting

    def _lock_for(self, thread_id: str) -> threading.Lock:
        """The lock of one chat, made on first use (B22)."""
        with self._guard:
            return self._locks.setdefault(thread_id, threading.Lock())

    @staticmethod
    def _config(thread_id: str) -> dict[str, Any]:
        """The run settings for one chat (R26)."""
        return {"configurable": {"thread_id": thread_id}}
