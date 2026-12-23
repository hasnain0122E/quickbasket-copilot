"""Shared by all Phase 2 tests: no test may reach the internet (P6)."""

import socket
from typing import Any

import pytest

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_internet(monkeypatch: pytest.MonkeyPatch) -> None:
    """P6: any connection that leaves this computer fails the test."""
    real_connect = socket.socket.connect

    def local_only(self: socket.socket, address: Any) -> None:
        if isinstance(address, tuple) and address[0] not in LOCAL_HOSTS:
            raise AssertionError(f"A test tried to use the internet: {address[0]}")
        real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)
