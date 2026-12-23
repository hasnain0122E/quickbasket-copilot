"""The customer page: serving, safety, structure and W6 (specs/phase2/07-customer-web-chat)."""

import re
from pathlib import Path
from typing import Any

import pytest

from tests.phase2.test_api import Backend

WEB = Path(__file__).resolve().parents[2] / "web"
FILES = ("index.html", "styles.css", "logic.js", "app.js")
DANGEROUS = (
    "innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "document.write", "new Function",
)  # fmt: skip


def text_of(name: str) -> str:
    """Return the text of one page file."""
    return (WEB / name).read_text(encoding="utf-8")


@pytest.fixture
def client(tmp_path: Path) -> Any:
    """A test client of the backend."""
    return Backend(tmp_path).client


# W8: serving and safety


def test_W8f_the_page_needs_no_token(client: Any) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "QuickBasket" in page.text
    for name, kind in (("styles.css", "css"), ("logic.js", "javascript"), ("app.js", "javascript")):
        answer = client.get(f"/static/{name}")
        assert answer.status_code == 200, name
        assert kind in answer.headers["content-type"], name


def test_W8f_the_backend_works_as_before(client: Any) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/tickets").status_code == 401
    assert client.get("/docs").status_code == 200


def test_W8f_only_the_page_files_are_served(client: Any) -> None:
    for path in ("/static/../copilot/api.py", "/static/%2e%2e/.env", "/static/..%2f.env"):
        assert client.get(path).status_code == 404, path


def test_W8b_the_security_headers(client: Any) -> None:
    headers = client.get("/").headers
    policy = headers["content-security-policy"]
    for part in (
        "default-src 'self'", "script-src 'self'", "style-src 'self'",
        "connect-src 'self'", "frame-ancestors 'none'",
    ):  # fmt: skip
        assert part in policy
    assert "unsafe" not in policy
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["cache-control"] == "no-store"


@pytest.mark.parametrize("name", FILES)
def test_W8a_no_secret_and_no_other_address(name: str) -> None:
    text = text_of(name)
    for secret in ("gsk_", "pcsk_", "API_KEY", "QB-SECRET", "4567", "STAFF_TOKEN"):
        assert secret not in text, secret
    without_svg = text.replace("http://www.w3.org/2000/svg", "")
    assert not re.findall(r"(?:https?:)?//[A-Za-z0-9.-]+\.[a-z]{2,}", without_svg)


def test_W8a_the_script_calls_only_our_backend() -> None:
    paths = set(re.findall(r"[\"'](/[a-z][^\"']*)[\"']", text_of("app.js")))
    assert paths == {"/api/login", "/api/logout", "/api/chat", "/api/tickets"}


def test_W8c_text_never_goes_in_as_code() -> None:
    script = text_of("logic.js") + text_of("app.js")
    for word in DANGEROUS:
        assert word not in script, word
    assert "textContent" in text_of("app.js")
    page = text_of("index.html")
    assert not re.search(r"\son[a-z]+=|\sstyle=|<style|<script(?![^>]*src=)", page)


def test_W7_the_login_is_only_kept_in_the_tab() -> None:
    script = text_of("app.js")
    assert "sessionStorage" in script
    assert "document.cookie" not in script
    assert "console." not in script
    for used in re.findall(r"localStorage\.\w+\(([^)]*)\)", script):
        assert "theme" in used.lower()


# W1 to W7: the parts of the page


def test_W_every_part_is_there_with_a_name() -> None:
    page = text_of("index.html")
    for part in (
        "login-form", "customer-id", "last4", "login-error", "messages", "typing",
        "chat-form", "message-input", "send-button", "person-button", "new-chat",
        "tickets-button", "ticket-list", "refresh-tickets", "logout",
    ):  # fmt: skip
        assert f'id="{part}"' in page, part
    for text in ("Talk to a person", "New chat", "My tickets", "Log out"):
        assert text in page
    assert 'name="viewport"' in page
    assert 'role="log"' in page and 'role="alert"' in page
    assert "prefers-reduced-motion" in text_of("styles.css")
    for match in re.finditer(r"<(?:input|textarea)([^>]*)>", page):
        name = re.search(r'id="([^"]+)"', match.group(1))
        assert name and f'for="{name.group(1)}"' in page, match.group(0)


# W6: talk to a person


def test_W6b_the_ticket_has_the_customers_last_messages(tmp_path: Path) -> None:
    backend = Backend(tmp_path, *["Yes."] * 6)
    headers = backend.headers()
    for text in ("too old", "my eggs", "were broken", "call 0300-1234567", "the rider was rude"):
        backend.say(text, headers)
    backend.say("I want to talk to a person", headers)
    ticket = backend.desk.get("T-0001")
    assert ticket["reason"] == "asked_for_human"
    summary = ticket["chat_summary"]
    order = ("my eggs", "were broken", "call", "the rider was rude", "I want to talk to a person")
    places = [summary.index(part) for part in order]
    assert places == sorted(places)
    assert "too old" not in summary
    assert "0300-1234567" not in summary


def test_W6c_another_chat_is_not_on_the_ticket(tmp_path: Path) -> None:
    backend = Backend(tmp_path, "Yes.", "Our team will help.")
    headers = backend.headers()
    backend.say("my eggs were broken", headers, "chat-1")
    backend.say("I want to talk to a person", headers, "chat-2")
    assert backend.desk.get("T-0001")["chat_summary"] == "I want to talk to a person"
