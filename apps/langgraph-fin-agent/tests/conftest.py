import socket

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    original = socket.socket.connect
    original_ex = socket.socket.connect_ex
    original_dns = socket.getaddrinfo

    def blocked(sock, address):
        # Windows asyncio creates a loopback socket pair for its internal wakeup pipe.
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return original(sock, address)
        raise AssertionError("External network forbidden in automated tests")

    def blocked_ex(sock, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return original_ex(sock, address)
        raise AssertionError("External network forbidden in automated tests")

    def blocked_dns(host, *args, **kwargs):
        if host in (
            "localhost",
            "127.0.0.1",
            "::1",
            b"localhost",
            b"127.0.0.1",
            b"::1",
        ):
            return original_dns(host, *args, **kwargs)
        raise AssertionError("External DNS forbidden in automated tests")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked_ex)
    monkeypatch.setattr(socket, "getaddrinfo", blocked_dns)
    monkeypatch.setenv("AGENTTRADE_LLM_PROVIDER", "mock")


@pytest.fixture
def db_path():
    """Workspace-local synthetic databases; default mkdir avoids Windows temp ACL issues."""
    from pathlib import Path
    from uuid import uuid4

    path = Path(__file__).resolve().parents[1] / ".test-data" / str(uuid4())
    path.mkdir(parents=True)
    return path
