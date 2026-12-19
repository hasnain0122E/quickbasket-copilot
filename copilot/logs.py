"""The log: one JSON line per event, with personal data hidden (L1, L2, L4, L7)."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.config import secret_values
from copilot.safety import mask_pii

# L7: the summary has exactly these 8 counts.
SUMMARY_KEYS = (
    "messages_in",
    "messages_out",
    "tool_calls",
    "tool_errors",
    "blocked",
    "refunds_approved",
    "refunds_rejected",
    "errors",
)


def mask_text(text: str) -> str:
    """Remove the API key and personal data from a text (L4)."""
    for secret in secret_values():
        text = text.replace(secret, "[KEY]")  # L4: the API key is never logged
    return mask_pii(text)  # L4: R5 labels


def _masked(value: Any) -> Any:
    """Hide personal data in every text, also inside dicts and lists (L4)."""
    if isinstance(value, str):
        return mask_text(value)  # L4
    if isinstance(value, dict):
        return {key: _masked(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_masked(item) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    # L4: anything else (an error, for example) is written as text, so mask that text.
    return mask_text(str(value))


def log_event(path: str, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Write one event as a JSON line and return it as a dict (L1, L2, L4)."""
    # L2: every line has the time (like 2026-12-21T14:05:09), a level and the event name.
    line: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
    }
    # L2: the chat's ID, when there is a chat.
    thread_id = fields.pop("thread_id", None)
    if thread_id is not None:
        line["thread_id"] = thread_id
    line.update(fields)
    line = _masked(line)  # L4

    log_file = Path(path)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    # L1: everything goes into one file, one line per event (JSON Lines).
    with log_file.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def read_events(path: str) -> list[dict[str, Any]]:
    """Read the events of a log. A missing file has none."""
    log_file = Path(path)
    if not log_file.is_file():
        return []
    events: list[dict[str, Any]] = []
    for text in log_file.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(text)
        except json.JSONDecodeError:
            continue  # A blank or half-written line must not stop the summary.
        if isinstance(item, dict):
            events.append(item)
    return events


def summarize_logs(path: str) -> dict[str, int]:
    """Count what happened in a log. A missing file gives all zeros (L7)."""
    summary = dict.fromkeys(SUMMARY_KEYS, 0)
    for item in read_events(path):
        event = item.get("event")
        if event == "message_in":
            summary["messages_in"] += 1  # L7
        elif event == "message_out":
            summary["messages_out"] += 1  # L7
        elif event == "tool_call":
            summary["tool_calls"] += 1  # L7
            if item.get("ok") is False:
                summary["tool_errors"] += 1  # L7: tool calls with ok false
        elif event in ("guardrail_blocked", "prompt_leak_blocked"):
            summary["blocked"] += 1  # L7: both kinds of blocked message
        elif event == "approval" and item.get("tool") == "issue_refund":
            if item.get("decision") in ("approve", "auto"):
                summary["refunds_approved"] += 1  # L7
            elif item.get("decision") == "reject":
                summary["refunds_rejected"] += 1  # L7
        if item.get("level") == "ERROR":
            summary["errors"] += 1  # L7: every line with level ERROR
    return summary
