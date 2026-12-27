"""The customer backend (specs/phase2/05-customer-agent, A1, A2, A8 to A12;
G15 and G16 are in specs/phase2/08-guardrails-and-evals).

Start it with: uv run uvicorn copilot.api:create_app --factory
The customer always comes from the session token (A3). Sessions and chats live
in memory, so the backend runs as one copy.
"""

import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field

from copilot import config
from copilot.agent import build_agent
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
from copilot.logs import summarize_logs
from copilot.phase1.api import (
    ApproveRequest,
    PendingResponse,
    TurnResponse,
    _conflict,
    _turn,
    require_staff,
)
from copilot.phase1.api import (
    ChatRequest as StaffChatRequest,
)
from copilot.service import (
    ChatService,
    NothingWaiting,
    RefundWaiting,
    SeveralWaiting,
    UnknownChat,
    new_chat_id,
)
from copilot.store import Store
from copilot.tickets import TicketDesk

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
CHAT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"  # spec section 5; no ":" as in thread names
WRONG_LOGIN = "Wrong customer ID or digits."  # A1: the same for both
NOT_LOGGED_IN = "Please log in first."  # A10: one text for every 401
TOKEN_BYTES = 32  # A2
LOG_ID_MAX = 20  # a typed customer ID is cut in the log
REPLY_PROMISE = "Our team replies within 24 hours."  # T9
LIMIT_SECONDS = 600.0  # G15, G16: 10 minutes
WRONG_LOGINS_MAX = 5  # G16
TOO_MANY_MESSAGES = (  # G15
    "You have sent many messages in a short time. Please wait a few minutes and try again."
)
TOO_MANY_LOGINS = "Too many wrong tries. Please wait 10 minutes and try again."  # G16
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


def _now() -> float:
    """Seconds on a clock that never goes back. Tests replace it."""
    return time.monotonic()


class RecentCount:
    """Counts what each customer ID did in the last minutes (G15, G16). In memory only."""

    def __init__(self, most: int, seconds: float) -> None:
        self._most = most
        self._seconds = seconds
        self._times: dict[str, deque[float]] = {}
        self._next_clean = _now() + seconds
        self._lock = threading.Lock()

    def __len__(self) -> int:
        """Return how many IDs are remembered."""
        return len(self._times)

    def full(self, key: str) -> bool:
        """Say if this ID has reached the limit."""
        with self._lock:
            return len(self._recent(key)) >= self._most

    def add(self, key: str) -> bool:
        """Count one more, or return False when the limit is reached. One step for all threads."""
        with self._lock:
            self._forget_old()
            recent = self._recent(key)
            if len(recent) >= self._most:
                return False
            recent.append(_now())
            self._times[key] = recent
            return True

    def restart_when_full(self, key: str) -> None:
        """Make a full count last the whole time from now (G16: locked for 10 minutes)."""
        with self._lock:
            if len(self._recent(key)) >= self._most:
                self._times[key] = deque([_now()] * self._most)

    def _recent(self, key: str) -> deque[float]:
        """The times of this ID that still count."""
        times = self._times.get(key, deque())
        while times and _now() - times[0] >= self._seconds:
            times.popleft()
        return times

    def _forget_old(self) -> None:
        """Drop IDs with nothing recent, so the memory cannot grow for ever."""
        if _now() < self._next_clean:
            return
        self._times = {key: times for key in list(self._times) if (times := self._recent(key))}
        self._next_clean = _now() + self._seconds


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


class StaffDesk:
    """Lazily builds the Phase 1 staff agent and ChatService on first staff call (U8)."""

    def __init__(self, model: BaseChatModel, store: Store, log_path: str) -> None:
        self._model = model
        self._store = store
        self._log_path = log_path
        self._service: ChatService | None = None
        self._lock = threading.Lock()

    def service(self) -> ChatService:
        """Return the shared ChatService for staff, creating it once when first needed."""
        with self._lock:
            if self._service is None:
                agent = build_agent(
                    self._model, self._store, InMemorySaver(), log_path=self._log_path
                )
                self._service = ChatService(agent, self._store, self._log_path)
            return self._service


def create_app(
    model: BaseChatModel | None = None,
    store: Store | None = None,
    desk: TicketDesk | None = None,
    search: Any = None,
    customers: Customers | None = None,
    log_path: str | None = None,
    frontend_origin: str | None = None,
    max_messages: int | None = None,
    staff_token: str | None = None,
) -> FastAPI:
    """Make the backend. Whatever is None is made from the settings."""
    log_path = log_path if log_path is not None else config.log_path()
    people = customers if customers is not None else load_customers()
    the_desk = desk if desk is not None else TicketDesk(config.db_path())
    the_model = model if model is not None else config.get_model()
    the_store = store if store is not None else Store(db_path=config.db_path())  # X3
    agent = build_customer_agent(
        the_model,
        the_store,
        the_desk,
        search if search is not None else _help_search(),
        people,
        log_path=log_path,
    )
    chats = ChatDesk(agent, Handover(the_desk, people, log_path, the_model), log_path)
    staff_desk = StaffDesk(the_model, the_store, log_path)

    app = FastAPI(title="QuickBasket Customer Assistant")
    app.state.sessions = {}  # A2: token -> customer ID
    app.state.staff_token = staff_token if staff_token is not None else config.staff_token()  # U2
    sent = RecentCount(  # G15
        max_messages if max_messages is not None else config.max_messages(), LIMIT_SECONDS
    )
    wrong_logins = RecentCount(WRONG_LOGINS_MAX, LIMIT_SECONDS)  # G16
    login_lock = threading.Lock()  # G16: check and count are one step
    app.add_middleware(  # A10, U3-f: only our website, from a browser
        CORSMiddleware,
        allow_origins=[frontend_origin or config.frontend_origin()],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Staff-Token"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """A8: the backend is running."""
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginRequest) -> LoginResponse:
        """A1, A2, G16: check the ID and the digits, and start a session."""
        customer_id = normalize_customer_id(body.customer_id)
        counted_id = customer_id[:LOG_ID_MAX]  # a very long ID must not fill the memory
        with login_lock:
            locked = wrong_logins.full(counted_id)  # G16: also with the right digits
            ok = not locked and check_login(people, body.customer_id, body.last4)
            if not ok and not locked:
                wrong_logins.add(counted_id)
                wrong_logins.restart_when_full(counted_id)
        if locked:
            log_customer_event(log_path, "rate_limited", counted_id, level="WARNING")
            raise HTTPException(429, detail=TOO_MANY_LOGINS)
        level = "INFO" if ok else "WARNING"
        log_customer_event(log_path, "login", counted_id, level=level, ok=ok)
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
        """A9, G15: answer one message of the logged-in customer."""
        if not sent.add(customer):  # G15: before a ticket is made or the AI is called
            thread_id = thread_name(customer, body.chat_id)
            log_customer_event(log_path, "rate_limited", customer, thread_id, level="WARNING")
            raise HTTPException(429, detail=TOO_MANY_MESSAGES)
        return ChatResponse(
            chat_id=body.chat_id, **chats.answer(customer, body.chat_id, body.message)
        )

    @app.get("/api/tickets")
    def tickets(customer: Customer) -> dict[str, list[dict[str, Any]]]:
        """T10: the customer's own tickets."""
        return {"tickets": the_desk.for_customer(customer)}

    # Keep the Phase 2 OpenAPI schema focused on customer routes (T13a); staff routes stay X-Staff-Token gated.
    staff_routes = APIRouter(
        prefix="/api/staff", dependencies=[Depends(require_staff)], include_in_schema=False
    )

    @staff_routes.post("/verify")
    def staff_verify() -> dict[str, bool]:
        """U2: confirm the staff token before unlocking the Staff Copilot tab."""
        return {"ok": True}

    @staff_routes.post("/chat")
    def staff_chat(body: StaffChatRequest) -> TurnResponse:
        """U3: run one Phase 1 staff copilot chat turn."""
        thread_id = body.thread_id or new_chat_id()
        try:
            return _turn(staff_desk.service().send(thread_id, body.message))
        except RefundWaiting as waiting:
            raise _conflict(waiting.pending) from None

    @staff_routes.post("/approve")
    def staff_approve(body: ApproveRequest) -> TurnResponse:
        """U3: decide the one waiting refund in a Phase 1 staff chat."""
        decision = (
            {"type": "approve"}
            if body.decision == "approve"
            else {"type": "reject", "message": (body.reason or "").strip()}
        )
        try:
            return _turn(staff_desk.service().decide_one(body.thread_id, decision))
        except UnknownChat:
            raise HTTPException(404, detail="Chat not found.") from None
        except NothingWaiting:
            raise HTTPException(409, detail="No refund is waiting in this chat.") from None
        except SeveralWaiting as several:
            raise _conflict(several.pending) from None

    @staff_routes.get("/pending")
    def staff_pending() -> list[PendingResponse]:
        """U3: waiting refunds across Phase 1 staff chats, oldest first."""
        return [PendingResponse(**asdict(item)) for item in staff_desk.service().all_pending()]

    @staff_routes.get("/tickets")
    def staff_tickets() -> list[dict[str, Any]]:
        """U3: Phase 1 tickets stored in the shared Store."""
        return the_store.list_tickets()

    @staff_routes.get("/refunds")
    def staff_refunds() -> list[dict[str, Any]]:
        """U3: paid refunds stored in the shared Store."""
        return the_store.list_refunds()

    @staff_routes.get("/logs/summary")
    def staff_logs_summary() -> dict[str, int]:
        """U3: the 8 summary counts from the log file."""
        return summarize_logs(log_path)

    app.include_router(staff_routes)

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        """W1 to W8: the customer page. It holds no data, so it needs no token."""
        return FileResponse(WEB_DIR / "index.html", headers=PAGE_HEADERS)

    # Only the page's own files; a path outside the folder is never served.
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app
