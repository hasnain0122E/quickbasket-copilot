"""The customer backend (specs/phase2/05-customer-agent, A1, A2, A8 to A12).

Start it with: uv run uvicorn copilot.api:create_app --factory
The customer always comes from the session token (A3). Sessions and chats live
in memory, so the backend runs as one copy.
"""

import secrets
import threading
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from copilot import config
from copilot.customer_agent import (
    SORRY_REPLY,
    Customers,
    Handover,
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
    log_customer_event,
    messages_of_chat,
    normalize_customer_id,
    thread_name,
    ticket_of,
)
from copilot.knowledge import HelpSearch
from copilot.store import Store
from copilot.tickets import TicketDesk

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
CHAT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"  # spec section 5; no ":" as in thread names
WRONG_LOGIN = "Wrong customer ID or digits."  # A1: the same for both
NOT_LOGGED_IN = "Please log in first."  # A10: one text for every 401
TOKEN_BYTES = 32  # A2
LOG_ID_MAX = 20  # a typed customer ID is cut in the log
REPLY_PROMISE = "Our team replies within 24 hours."  # T9
WEB_DIR = Path(__file__).resolve().parent.parent / "web"  # the customer page
PAGE_HEADERS = {  # W8: only our own scripts, styles and connections; no other site may frame it
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class LoginRequest(BaseModel):
    """What a customer types to log in (A1)."""

    customer_id: str
    last4: str


class LoginResponse(BaseModel):
    """A new session (A2)."""

    token: str
    customer_id: str
    name: str


class ChatRequest(BaseModel):
    """One chat message. It never says who the customer is (A3)."""

    chat_id: str = Field(pattern=CHAT_ID_PATTERN)
    message: str


class ChatResponse(BaseModel):
    """The answer to one message (A9)."""

    chat_id: str
    reply: str
    sources: list[str]
    ticket: dict[str, str] | None


def _token_in(authorization: str | None) -> str:
    """Return the token of an "Authorization: Bearer <token>" header, or ""."""
    kind, _, token = (authorization or "").partition(" ")
    return token.strip() if kind.lower() == "bearer" else ""


def logged_in(request: Request, authorization: Annotated[str | None, Header()] = None) -> str:
    """Return the customer ID of the session, or refuse with 401 (A3, A10)."""
    customer_id = request.app.state.sessions.get(_token_in(authorization))
    if customer_id is None:
        raise HTTPException(401, detail=NOT_LOGGED_IN)
    return customer_id


Customer = Annotated[str, Depends(logged_in)]


class ChatDesk:
    """Answers chat messages, one at a time in each chat."""

    def __init__(self, agent: Any, handover: Handover, log_path: str) -> None:
        self._agent = agent
        self._handover = handover
        self._log_path = log_path
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._locks_guard = threading.Lock()

    def answer(self, customer_id: str, chat_id: str, message: str) -> dict[str, Any]:
        """Hand over when the words ask for it (T4), let the assistant answer, add T9."""
        thread_id = thread_name(customer_id, chat_id)
        with self._locks_guard:
            lock = self._locks[thread_id]
        with lock:
            by_words = self._hand_over(customer_id, chat_id, message)
            try:
                answer = chat_once(self._agent, customer_id, chat_id, message)
            except Exception as error:  # A11: for example, the AI model cannot be reached
                self._log_error(customer_id, thread_id, "assistant", error)
                ticket = by_words or self._handover.open_for_failure(
                    customer_id, thread_id, "assistant", message, use_ai=False
                )
                answer = {"reply": SORRY_REPLY, "sources": [], "ticket": ticket}
        return _with_tickets(answer, by_words)

    def _hand_over(self, customer_id: str, chat_id: str, message: str) -> dict[str, str] | None:
        """Make the ticket that the words of a message ask for, before the AI runs (T4)."""
        thread_id = thread_name(customer_id, chat_id)
        try:
            earlier = messages_of_chat(self._agent, customer_id, chat_id)  # W6
            made = self._handover.open_for_message(customer_id, thread_id, message, earlier)
            return ticket_of(made)
        except Exception as error:  # A11: a broken desk must not stop the answer
            self._log_error(customer_id, thread_id, "ticket_desk", error)
            return None

    def _log_error(self, customer_id: str, thread_id: str, where: str, error: Exception) -> None:
        log_customer_event(
            self._log_path, "error", customer_id, thread_id, level="ERROR",
            where=where, error=f"{type(error).__name__}: {error}",
        )  # fmt: skip


def _with_tickets(answer: dict[str, Any], by_words: dict[str, str] | None) -> dict[str, Any]:
    """T9: end the reply with every ticket of this message."""
    shown = {ticket["ticket_id"]: ticket for ticket in (by_words, answer["ticket"]) if ticket}
    if not shown:
        return answer
    lines = [f"Ticket {ticket['ticket_id']} (status: {ticket['status']})." for ticket in shown.values()]
    reply = f"{answer['reply']}\n\n{' '.join(lines)} {REPLY_PROMISE}"
    return {**answer, "reply": reply, "ticket": answer["ticket"] or by_words}


def _help_search() -> HelpSearch:
    """Make the real help search from the settings."""
    return HelpSearch(
        config.get_vector_client(),
        config.get_embeddings(),
        collection=config.help_index(),
        min_score=config.min_score(),
    )


def create_app(
    model: BaseChatModel | None = None,
    store: Store | None = None,
    desk: TicketDesk | None = None,
    search: Any = None,
    customers: Customers | None = None,
    log_path: str = DEFAULT_LOG_PATH,
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Make the backend. Whatever is None is made from the settings."""
    people = customers if customers is not None else load_customers()
    the_desk = desk if desk is not None else TicketDesk(config.db_path())
    the_model = model if model is not None else config.get_model()
    agent = build_customer_agent(
        the_model,
        store if store is not None else Store(db_path=config.db_path()),  # X3
        the_desk,
        search if search is not None else _help_search(),
        people,
        log_path=log_path,
    )
    chats = ChatDesk(agent, Handover(the_desk, people, log_path, the_model), log_path)

    app = FastAPI(title="QuickBasket Customer Assistant")
    app.state.sessions = {}  # A2: token -> customer ID
    app.state.max_messages = max_messages  # G15: used in Feature 8
    app.add_middleware(  # A10: only our website, from a browser
        CORSMiddleware,
        allow_origins=[frontend_origin or config.frontend_origin()],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """A8: the backend is running."""
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginRequest) -> LoginResponse:
        """A1, A2: check the ID and the digits, and start a session."""
        ok = check_login(people, body.customer_id, body.last4)
        customer_id = normalize_customer_id(body.customer_id)
        level = "INFO" if ok else "WARNING"
        log_customer_event(log_path, "login", customer_id[:LOG_ID_MAX], level=level, ok=ok)
        if not ok:
            raise HTTPException(401, detail=WRONG_LOGIN)
        token = secrets.token_urlsafe(TOKEN_BYTES)
        app.state.sessions[token] = customer_id
        return LoginResponse(token=token, customer_id=customer_id, name=people[customer_id]["name"])

    @app.post("/api/logout")
    def logout(
        customer: Customer, authorization: Annotated[str | None, Header()] = None
    ) -> dict[str, bool]:
        """A2: the token stops working."""
        app.state.sessions.pop(_token_in(authorization), None)
        return {"ok": True}

    @app.post("/api/chat")
    def chat(body: ChatRequest, customer: Customer) -> ChatResponse:
        """A9: answer one message of the logged-in customer."""
        return ChatResponse(
            chat_id=body.chat_id, **chats.answer(customer, body.chat_id, body.message)
        )

    @app.get("/api/tickets")
    def tickets(customer: Customer) -> dict[str, list[dict[str, Any]]]:
        """T10: the customer's own tickets."""
        return {"tickets": the_desk.for_customer(customer)}

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        """W1 to W8: the customer page. It holds no data, so it needs no token."""
        return FileResponse(WEB_DIR / "index.html", headers=PAGE_HEADERS)

    # Only the page's own files; a path outside the folder is never served.
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app
