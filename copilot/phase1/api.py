"""The backend service: the copilot over HTTP (specs/phase1/05-backend, B1 to B24).

It uses the same agent, guardrails, staff approval and log as the terminal,
through ChatService. State lives in memory and the service runs as one copy.
"""

import secrets
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field, model_validator

from copilot.agent import build_agent
from copilot.config import ConfigError, db_path, get_model, staff_token
from copilot.logs import summarize_logs
from copilot.service import (
    ChatService,
    NothingWaiting,
    PendingRefund,
    RefundWaiting,
    SeveralWaiting,
    TurnResult,
    UnknownChat,
    new_chat_id,
)
from copilot.store import Store

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
WEB_DIR = Path(__file__).resolve().parent / "web"  # F1: the page's own files
# F2, F3: the page may load only from this service, and nothing may frame it.
PAGE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
THREAD_ID_PATTERN = r"^[A-Za-z]{1,64}$"  # B24: 1 to 64 letters
UNAUTHORIZED = "A valid staff token is required."  # B17: one fixed text for every 401
WAITING_TEXT = "A refund is waiting for staff."


class ChatRequest(BaseModel):
    """The body of POST /chat (B1, B24)."""

    thread_id: str | None = Field(default=None, pattern=THREAD_ID_PATTERN)
    message: str


class ApproveRequest(BaseModel):
    """The body of POST /approve (B5, B24)."""

    thread_id: str = Field(pattern=THREAD_ID_PATTERN)
    decision: Literal["approve", "reject"]
    reason: str | None = None

    @model_validator(mode="after")
    def reject_needs_a_reason(self) -> "ApproveRequest":
        """B5, G8: a reject needs a reason that is not empty."""
        if self.decision == "reject" and not (self.reason or "").strip():
            raise ValueError("A reject needs a reason.")
        return self


class PendingResponse(BaseModel):
    """A refund waiting for staff: exactly the 7 keys of B3."""

    thread_id: str
    order_id: str
    sku: str
    reason: str
    amount: int
    eligible: bool
    message: str


class TurnResponse(BaseModel):
    """The turn result: exactly the 5 keys of B2."""

    status: str
    thread_id: str
    reply: str | None
    pending: list[PendingResponse]
    tools_used: list[str]


def _pending_dicts(pending: list[PendingRefund]) -> list[dict[str, Any]]:
    """Waiting refunds as plain dicts."""
    return [asdict(item) for item in pending]


def _turn(result: TurnResult) -> TurnResponse:
    """Turn the engine's result into the answer of B2."""
    return TurnResponse(
        status=result.status,
        thread_id=result.thread_id,
        reply=result.reply,
        pending=[PendingResponse(**item) for item in _pending_dicts(result.pending)],
        tools_used=result.tools_used,
    )


def _conflict(pending: list[PendingRefund]) -> HTTPException:
    """409 that holds the waiting refunds (B8, B10)."""
    return HTTPException(409, detail={"message": WAITING_TEXT, "pending": _pending_dicts(pending)})


def require_staff(
    request: Request, x_staff_token: Annotated[str | None, Header()] = None
) -> None:
    """B16, B17: refuse a staff request without the right token, always with the same 401."""
    expected: str = request.app.state.staff_token
    given = x_staff_token or ""
    # B17: with no token in the settings, everything is refused (closed by default).
    if not expected or not secrets.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(401, detail=UNAUTHORIZED)  # B18: the text never holds a token


def create_app(
    model: BaseChatModel | None = None,
    store: Store | None = None,
    log_path: str | Path = DEFAULT_LOG_PATH,
) -> FastAPI:
    """Make a service with its own store, agent, chats and staff token (B23)."""
    chat_model = model if model is not None else get_model()
    the_store = store if store is not None else Store(db_path=db_path())  # X3
    path = str(log_path)
    checkpointer = InMemorySaver()
    agent = build_agent(chat_model, the_store, checkpointer, log_path=path)

    app = FastAPI(title="QuickBasket Support Copilot")
    app.state.store = the_store
    app.state.agent = agent
    app.state.checkpointer = checkpointer
    app.state.service = ChatService(agent, the_store, path)
    app.state.log_path = path
    app.state.staff_token = staff_token()  # B16: read once, here

    open_routes = APIRouter()
    staff_routes = APIRouter(dependencies=[Depends(require_staff)])

    @open_routes.get("/health")
    def health() -> dict[str, str]:
        """B15: the service is running."""
        return {"status": "ok"}

    @open_routes.post("/chat")
    def chat(body: ChatRequest, request: Request) -> TurnResponse:
        """B1, B8, B19: send a customer message."""
        thread_id = body.thread_id or new_chat_id()
        try:
            return _turn(request.app.state.service.send(thread_id, body.message))
        except RefundWaiting as waiting:
            raise _conflict(waiting.pending) from None  # B8

    @staff_routes.post("/approve")
    def approve(body: ApproveRequest, request: Request) -> TurnResponse:
        """B5 to B10: staff decide the one refund that waits in a chat."""
        decision = (
            {"type": "approve"}
            if body.decision == "approve"
            else {"type": "reject", "message": (body.reason or "").strip()}
        )
        try:
            return _turn(request.app.state.service.decide_one(body.thread_id, decision))
        except UnknownChat:
            raise HTTPException(404, detail="Chat not found.") from None  # B9
        except NothingWaiting:
            raise HTTPException(409, detail="No refund is waiting in this chat.") from None  # B9
        except SeveralWaiting as several:
            raise _conflict(several.pending) from None  # B10

    @staff_routes.get("/pending")
    def pending(request: Request) -> list[PendingResponse]:
        """B11: every refund that waits for staff, oldest first."""
        waiting = request.app.state.service.all_pending()
        return [PendingResponse(**item) for item in _pending_dicts(waiting)]

    @staff_routes.get("/tickets")
    def tickets(request: Request) -> list[dict[str, Any]]:
        """B12: the store's tickets."""
        return request.app.state.store.list_tickets()

    @staff_routes.get("/refunds")
    def refunds(request: Request) -> list[dict[str, Any]]:
        """B13: the store's refunds."""
        return request.app.state.store.list_refunds()

    @staff_routes.get("/logs/summary")
    def logs_summary(request: Request) -> dict[str, int]:
        """B14: the 8 counts of the log."""
        return summarize_logs(request.app.state.log_path)

    @open_routes.get("/", include_in_schema=False)
    def page() -> FileResponse:
        """F1: the staff page. It holds no data, so it needs no token."""
        return FileResponse(WEB_DIR / "index.html", headers=PAGE_HEADERS)

    app.include_router(open_routes)
    app.include_router(staff_routes)
    # F1, F3: the page's files only; StaticFiles never serves a path outside its folder.
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app


def main() -> int:
    """Run the service on 127.0.0.1 with one worker (B16, spec section 6)."""
    import uvicorn

    try:
        model = get_model()
    except ConfigError as error:
        print(f"Setup problem: {error}")
        return 1
    uvicorn.run(create_app(model), host="127.0.0.1", port=8001)
    return 0


if __name__ == "__main__":
    sys.exit(main())
