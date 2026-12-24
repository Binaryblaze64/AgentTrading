import socket

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    original = socket.socket.connect

    def blocked(sock, address):
        # Windows asyncio creates a loopback socket pair for its internal wakeup pipe.
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return original(sock, address)
        raise AssertionError("External network forbidden in automated tests")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setenv("AGENTTRADE_LLM_PROVIDER", "mock")
