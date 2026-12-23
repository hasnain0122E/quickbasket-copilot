"""Frontend tests: serving, safety and structure of the page (specs/06-frontend).

One test per acceptance criterion, named after its ID. The service is made with the
fake model, a new store and a log in tmp_path. The code under test is imported inside
fixtures, so each test fails on its own while the code is not written yet.
"""

import re
from pathlib import Path
from typing import Any

import pytest

from tests.fakes import FakeChatModel

WEB = Path(__file__).resolve().parent.parent / "copilot" / "phase1" / "web"
FILES = ("index.html", "styles.css", "logic.js", "app.js")
TOKEN = "test-staff-token"
DANGEROUS = ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "document.write", "new Function")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """A test client for the service with a fake model."""
    from fastapi.testclient import TestClient

    from copilot.phase1.api import create_app
    from copilot.store import Store

    monkeypatch.setenv("STAFF_TOKEN", TOKEN)
    app = create_app(
        model=FakeChatModel(responses=[]),
        store=Store(today="2026-12-21"),
        log_path=tmp_path / "web.jsonl",
    )
    return TestClient(app)


def text_of(name: str) -> str:
    """The text of one page file (fails if it does not exist)."""
    return (WEB / name).read_text(encoding="utf-8")


def all_text() -> str:
    """The text of every page file."""
    return "\n".join(text_of(name) for name in FILES)


def script_text() -> str:
    """The text of both scripts."""
    return text_of("logic.js") + "\n" + text_of("app.js")


# F1 to F4: serving


def test_F1a_page_is_served_without_token(client: Any) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    title = re.search(r"<title>(.*?)</title>", response.text, re.S)
    assert title and "QuickBasket" in title.group(1)


def test_F1b_style_and_scripts_are_served(client: Any) -> None:
    expected = {"styles.css": "text/css", "app.js": "javascript", "logic.js": "javascript"}

    for name, kind in expected.items():
        response = client.get(f"/static/{name}")
        assert response.status_code == 200, name
        assert kind in response.headers["content-type"], name
        assert response.text.strip(), name


def test_F2a_no_other_website_is_used(client: Any) -> None:
    assert not re.findall(r"(?:https?:)?//[A-Za-z0-9.-]+\.[a-z]{2,}", all_text())
    policy = client.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy


def test_F3a_staff_routes_still_need_the_token(client: Any) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/tickets").status_code == 401
    assert client.get("/tickets", headers={"X-Staff-Token": TOKEN}).status_code == 200


def test_F3b_path_outside_the_folder_is_not_served(client: Any) -> None:
    for path in ("/static/../api.py", "/static/%2e%2e/api.py", "/static/..%2fapi.py"):
        response = client.get(path)
        assert response.status_code != 200, path
        assert "create_app" not in response.text, path


def test_F3c_unknown_static_file_is_404(client: Any) -> None:
    assert client.get("/static/nothing-here.js").status_code == 404


def test_F4a_no_secret_in_page_files() -> None:
    page = all_text()

    for secret in (TOKEN, "GROQ_API_KEY", "gsk_", "QB-SECRET-7731", "Internal reference"):
        assert secret not in page, secret


# F5 to F11: chat


def test_F5a_chat_controls_exist_with_names() -> None:
    page = text_of("index.html")

    for element_id in ("message-input", "send-button", "messages", "typing"):
        assert f'id="{element_id}"' in page, element_id
    assert re.search(r'<label[^>]*for="message-input"', page)
    assert re.search(r'id="send-button"[^>]*>\s*[^<\s]', page) or 'id="send-button"' in page and "aria-label" in page


def test_F9a_script_never_builds_html_from_text() -> None:
    page = script_text()

    for word in DANGEROUS:
        assert word not in page, word
    assert "textContent" in text_of("app.js")


def test_F10a_script_has_no_blocked_branch() -> None:
    # The refusal reply is a normal reply: the script never looks for the refusal text
    # or for a guardrail result. ("Blocked messages" is only the name of a log count, F21.)
    page = script_text().lower()

    assert "guardrail" not in page
    assert "can't help with that" not in page
    assert "refusal" not in page


def test_F11a_examples_exist_and_only_fill_the_box() -> None:
    tags = re.findall(r"<button[^>]*data-example[^>]*>", text_of("index.html"))
    assert len(tags) >= 3
    assert all('type="button"' in tag for tag in tags)

    script = text_of("app.js")
    handler = script[script.index("dataset.example") :][:300]
    assert "sendMessage(" not in handler


# F18, F27, F29, F30: token, theme, accessibility, naming


def test_F18c_token_never_in_long_term_storage() -> None:
    script = text_of("app.js")

    assert "sessionStorage" in script and "qb-token" in script
    for call in re.findall(r"localStorage\.\w+\(([^)]*)\)", script):
        assert "qb-token" not in call
    assert "console." not in script_text()
    assert "qb-token" not in text_of("index.html")


def test_F27a_theme_switch_and_only_theme_in_local_storage() -> None:
    assert 'id="theme-toggle"' in text_of("index.html")
    calls = re.findall(r"localStorage\.\w+\(([^)]*)\)", text_of("app.js"))
    assert calls
    assert all("qb-theme" in call for call in calls)
    assert "prefers-color-scheme" in script_text() + text_of("styles.css")


def test_F29a_names_live_region_and_reduced_motion() -> None:
    page = text_of("index.html")

    assert 'role="log"' in page and 'aria-live="polite"' in page
    assert "prefers-reduced-motion" in text_of("styles.css")
    for match in re.finditer(r"<button([^>]*)>(.*?)</button>", page, re.S):
        attrs, inner = match.groups()
        assert "aria-label" in attrs or inner.strip(), match.group(0)
    for match in re.finditer(r"<(?:input|textarea)([^>]*)>", page):
        attrs = match.group(1)
        identifier = re.search(r'id="([^"]+)"', attrs)
        labelled = identifier and re.search(rf'<label[^>]*for="{identifier.group(1)}"', page)
        assert "aria-label" in attrs or labelled or 'type="hidden"' in attrs, match.group(0)


def test_F30a_page_names_the_store_and_says_staff_tool() -> None:
    page = text_of("index.html").lower()

    assert "quickbasket" in page
    assert "staff tool" in page
