"""Unified web UI tests: two-tab mode switcher, Staff gate, safety, and structure (specs/phase2/09-unified-ui)."""

import re
from pathlib import Path
from typing import Any

import pytest

from tests.phase2.test_api import Backend

WEB = Path(__file__).resolve().parents[2] / "web"
ALL_FILES = ("index.html", "styles.css", "logic.js", "app.js", "staff_logic.js", "staff.js")
DANGEROUS = (
    "innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "document.write", "new Function",
)  # fmt: skip


def text_of(name: str) -> str:
    """Return the text of one web file."""
    return (WEB / name).read_text(encoding="utf-8")


@pytest.fixture
def client(tmp_path: Path) -> Any:
    """A test client of the unified backend."""
    return Backend(tmp_path).client


# U1: Two-tab mode switcher and serving


def test_U1a_page_has_both_mode_tabs_and_containers(client: Any) -> None:
    page = client.get("/")
    assert page.status_code == 200
    html = page.text
    for part in ("mode-bar", "mode-customer", "mode-staff", "customer-mode", "staff-mode"):
        assert f'id="{part}"' in html, part
    assert "Customer Support" in html
    assert "Staff Copilot" in html
    assert re.search(r'id="mode-customer"[^>]*aria-selected="true"', html)
    assert re.search(r'id="mode-staff"[^>]*aria-selected="false"', html)
    assert re.search(r'id="staff-mode"[^>]*hidden', html)


def test_U1b_static_files_for_staff_are_served_and_use_separate_storage(client: Any) -> None:
    for name in ("staff_logic.js", "staff.js"):
        answer = client.get(f"/static/{name}")
        assert answer.status_code == 200, name
        assert "javascript" in answer.headers["content-type"], name
    staff_js = text_of("staff.js")
    assert "qb-staff-token" in staff_js
    assert "qb-customer-chat" not in staff_js


# U4, U7: Staff workspace structure and accessibility


def test_U4b_staff_gate_and_workspace_ids_and_labels_exist() -> None:
    page = text_of("index.html")
    for part in (
        "staff-gate",
        "staff-token-form",
        "staff-token-input",
        "staff-login-error",
        "staff-unlock-button",
        "staff-workspace",
        "staff-lock",
        "staff-refresh",
        "staff-service-status",
        "staff-service-text",
        "staff-messages",
        "staff-empty-chat",
        "staff-typing",
        "staff-examples",
        "staff-chat-form",
        "staff-message-input",
        "staff-send-button",
        "staff-new-chat",
        "staff-char-count",
        "staff-send-hint",
        "staff-tab-approvals",
        "staff-tab-tickets",
        "staff-tab-refunds",
        "staff-tab-logs",
        "staff-approvals-count",
        "staff-panel-approvals",
        "staff-panel-tickets",
        "staff-panel-refunds",
        "staff-panel-logs",
        "staff-toast",
    ):
        assert f'id="{part}"' in page, part
    for match in re.finditer(r"<(?:input|textarea)([^>]*)>", page):
        name = re.search(r'id="([^"]+)"', match.group(1))
        assert name and f'for="{name.group(1)}"' in page, match.group(0)
    examples = re.findall(r"<button[^>]*data-staff-example[^>]*>", page)
    assert len(examples) >= 4
    assert all('type="button"' in tag for tag in examples)


# U6: Security, XSS, and secret checks across all web files


@pytest.mark.parametrize("name", ALL_FILES)
def test_U6a_no_secret_no_unsafe_dom_and_no_external_urls(name: str) -> None:
    text = text_of(name)
    for secret in ("gsk_", "pcsk_", "API_KEY", "QB-SECRET", "4567", "STAFF_TOKEN", "test-staff-token"):
        assert secret not in text, secret
    without_svg = text.replace("http://www.w3.org/2000/svg", "")
    assert not re.findall(r"(?:https?:)?//[A-Za-z0-9.-]+\.[a-z]{2,}", without_svg)
    if name.endswith(".js"):
        for bad in DANGEROUS:
            assert bad not in text, bad
        assert "document.cookie" not in text
        assert "console." not in text
        for used in re.findall(r"localStorage\.\w+\(([^)]*)\)", text):
            assert "theme" in used.lower()


def test_U6a_index_has_no_inline_handlers_or_scripts() -> None:
    page = text_of("index.html")
    assert not re.search(r"\son[a-z]+=|\sstyle=|<style|<script(?![^>]*src=)", page)


def test_U6b_staff_script_calls_only_staff_and_health_endpoints() -> None:
    staff_js = text_of("staff.js")
    assert "textContent" in staff_js
    assert "sessionStorage" in staff_js
    paths = set(re.findall(r"[\"'](/[a-z][^\"']*)[\"']", staff_js))
    assert paths == {
        "/api/health",
        "/api/staff/verify",
        "/api/staff/chat",
        "/api/staff/approve",
        "/api/staff/pending",
        "/api/staff/tickets",
        "/api/staff/refunds",
        "/api/staff/logs/summary",
    }
