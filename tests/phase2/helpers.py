"""Shared parts of the Phase 2 chat and backend tests."""

import json
from pathlib import Path
from typing import Any

from copilot.store import Store
from tests.fakes import FakeChatModel

FEE_SOURCE = "Delivery times and fees › Delivery fee"
FEE = {
    "found": True,
    "results": [
        {"text": "Rs 150", "source": FEE_SOURCE, "file": "03-delivery-times-and-fees.md", "score": 0.92}
    ],
    "error": None,
}
NOT_FOUND = {"found": False, "results": [], "error": None}
UNREACHABLE = {"found": False, "results": [], "error": "The help center cannot be reached right now."}


class StubSearch:
    """A help search that gives the same answer every time."""

    def __init__(self, answer: dict[str, Any] | None = None) -> None:
        self.answer = answer or FEE
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        """Record the question and return the answer."""
        self.queries.append(query)
        return self.answer


class Chat:
    """One customer assistant with a scripted AI, its own store, desk and log."""

    def __init__(self, tmp_path: Path, *responses: Any, search: Any = None) -> None:
        from copilot.customer_agent import build_customer_agent, load_customers
        from copilot.tickets import TicketDesk

        self.model = FakeChatModel(responses=list(responses))
        self.store = Store(today="2026-12-21")
        self.desk = TicketDesk()
        self.search = search or StubSearch()
        self.log_path = tmp_path / "log.jsonl"
        self.agent = build_customer_agent(
            self.model,
            self.store,
            self.desk,
            self.search,
            load_customers(),
            log_path=str(self.log_path),
        )

    def say(self, message: str, customer_id: str = "C-101", chat_id: str = "chat-1") -> dict[str, Any]:
        """Send one message."""
        from copilot.customer_agent import chat_once

        return chat_once(self.agent, customer_id, chat_id, message)

    def tool_result(self, call: int = -1) -> Any:
        """Return the last tool result that the AI saw in one of its calls."""
        texts = [m.text for m in self.model.calls[call] if m.type == "tool"]
        return json.loads(texts[-1])

    def log(self) -> list[dict[str, Any]]:
        """Return every log line."""
        return read_log(self.log_path)


def read_log(path: Path) -> list[dict[str, Any]]:
    """Return every line of a log."""
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
