"""Message limit and login lock (specs/phase2/08-guardrails-and-evals: G15, G16)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from tests.phase2.helpers import StubSearch, read_log
from tests.phase2.test_api import Backend

MINUTE = 60.0


class Clock:
    """A clock that the test moves."""

    def __init__(self) -> None:
        self.now = 5000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Put the test's clock in the backend."""
    made = Clock()
    monkeypatch.setattr("copilot.api._now", made)
    return made


# G15: 20 messages in 10 minutes


def test_G15a_the_21st_message_is_refused_politely(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path, *["Hello!"] * 21)
    headers = backend.headers()
    assert [backend.say("Hi", headers).status_code for _ in range(20)] == [200] * 20
    refused = backend.say("Hi", headers)
    assert refused.status_code == 429
    assert "please" in refused.json()["detail"].lower()
    assert backend.model.call_count == 20


def test_G15b_after_ten_minutes_it_works_again(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path, *["Hello!"] * 30)
    headers = backend.headers()
    backend.say("Hi", headers)
    clock.now += 5 * MINUTE
    for _ in range(19):
        backend.say("Hi", headers)
    clock.now += 5 * MINUTE - 1
    assert backend.say("Hi", headers).status_code == 429
    clock.now += 1  # the first message is now 10 minutes old
    assert backend.say("Hi", headers).status_code == 200
    assert backend.say("Hi", headers).status_code == 429


def test_G15c_chats_count_together_and_customers_do_not(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path, *["Hello!"] * 22)
    first, second = backend.headers(), backend.headers()  # also two logins of one customer
    for number in range(20):
        backend.say("Hi", first if number % 2 else second, f"chat-{number}")
    assert backend.say("Hi", first, "another").status_code == 429
    assert backend.say("Hi", second, "another").status_code == 429
    assert backend.say("Hi", backend.headers("C-108", "2344")).status_code == 200


def test_G15d_a_refused_message_does_nothing(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path, *["Hello!"] * 21)
    headers = backend.headers()
    for _ in range(20):
        backend.say("Hi", headers)
    for _ in range(5):
        assert backend.say("I want to talk to a person", headers).status_code == 429
    assert backend.desk.open_tickets() == []
    clock.now += 10 * MINUTE  # the refused ones did not count
    assert backend.say("Hi", headers).status_code == 200


def test_G15f_a_refused_message_is_logged(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path, *["Hello!"] * 20)
    headers = backend.headers()
    for _ in range(21):
        backend.say("Hi", headers)
    lines = [line for line in read_log(backend.log_path) if line["event"] == "rate_limited"]
    assert [(line["level"], line["customer_id"]) for line in lines] == [("WARNING", "C-101")]


def _app(tmp_path: Path, **changes: Any) -> Any:
    from fastapi.testclient import TestClient

    from copilot.api import create_app
    from copilot.store import Store
    from copilot.tickets import TicketDesk
    from tests.fakes import FakeChatModel

    parts = {
        "model": FakeChatModel(responses=["Hello!"] * 9),
        "store": Store(today="2026-12-21"),
        "desk": TicketDesk(),
        "search": StubSearch(),
        "log_path": str(tmp_path / "log.jsonl"),
    }
    return TestClient(create_app(**{**parts, **changes}))


def _codes(client: Any, count: int) -> list[int]:
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    headers = {"Authorization": f"Bearer {login['token']}"}
    body = {"chat_id": "chat-1", "message": "Hi"}
    return [client.post("/api/chat", json=body, headers=headers).status_code for _ in range(count)]


def test_G15e_the_number_comes_from_the_argument_or_the_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_MESSAGES_PER_10_MIN", "3")
    assert _codes(_app(tmp_path), 4) == [200, 200, 200, 429]
    assert _codes(_app(tmp_path, max_messages=1), 2) == [200, 429]


def test_G15e_the_setting_is_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot.config import ConfigError, max_messages

    monkeypatch.setenv("MAX_MESSAGES_PER_10_MIN", "")
    assert max_messages() == 20
    for wrong in ("0", "-1", "many", "2.5"):
        monkeypatch.setenv("MAX_MESSAGES_PER_10_MIN", wrong)
        with pytest.raises(ConfigError, match="MAX_MESSAGES_PER_10_MIN"):
            max_messages()


# G16: 5 wrong logins


def _wrong(backend: Backend, times: int, customer_id: str = "C-101") -> list[int]:
    return [backend.login(customer_id, "0000").status_code for _ in range(times)]


def test_G16a_the_id_is_locked_after_5_wrong_logins(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    assert _wrong(backend, 6) == [401] * 5 + [429]
    locked = backend.login()  # the right digits
    assert locked.status_code == 429
    assert "10 minutes" in locked.json()["detail"]


def test_G16b_the_lock_ends_after_ten_minutes(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    for _ in range(5):  # one wrong login a minute
        clock.now += MINUTE
        _wrong(backend, 1)
    clock.now += 10 * MINUTE - 1  # counted from the 5th, not from the first
    assert backend.login().status_code == 429
    clock.now += 1
    assert backend.login().status_code == 200
    assert _wrong(backend, 6) == [401] * 5 + [429]


def test_G16c_old_wrong_logins_do_not_add_up(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    for _ in range(12):
        assert _wrong(backend, 1) == [401]
        clock.now += 3 * MINUTE  # never more than 4 in 10 minutes
    assert backend.login().status_code == 200


def test_G16_question_1_a_right_login_does_not_reset_the_count(
    tmp_path: Path, clock: Clock
) -> None:
    backend = Backend(tmp_path)
    _wrong(backend, 4)
    assert backend.login().status_code == 200
    assert _wrong(backend, 1) == [401]
    assert backend.login().status_code == 429


def test_G16d_others_and_open_sessions_go_on(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path, "Hello!")
    headers = backend.headers()
    _wrong(backend, 6)
    assert backend.login("C-108", "2344").status_code == 200
    assert backend.say("Hi", headers).status_code == 200


def test_G16e_an_unknown_id_looks_the_same(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    known = [backend.login("C-101", "0000") for _ in range(6)]
    unknown = [backend.login("C-999", "0000") for _ in range(6)]
    assert [(a.status_code, a.json()) for a in known] == [
        (a.status_code, a.json()) for a in unknown
    ]


def test_G16f_the_id_counts_in_every_form(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    _wrong(backend, 3, " c-101 ")
    _wrong(backend, 2, "C-101")
    assert backend.login("c-101").status_code == 429


def test_G16f_many_tries_at_once_do_not_pass_the_limit(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(lambda _: _wrong(backend, 1)[0], range(40)))
    assert sorted(codes) == [401] * 5 + [429] * 35


def test_G16_a_locked_login_is_logged(tmp_path: Path, clock: Clock) -> None:
    backend = Backend(tmp_path)
    _wrong(backend, 6)
    events = [(line["event"], line["level"]) for line in read_log(backend.log_path)]
    assert events == [("login", "WARNING")] * 5 + [("rate_limited", "WARNING")]


def test_G16_old_counts_are_forgotten(clock: Clock) -> None:
    from copilot.api import RecentCount

    count = RecentCount(5, 10 * MINUTE)
    for number in range(3000):
        count.add(f"C-{number}")
    clock.now += 10 * MINUTE
    count.add("C-1")
    assert len(count) == 1
