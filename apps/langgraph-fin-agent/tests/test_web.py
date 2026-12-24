import socket

import pytest

from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.providers import web
from langgraph_fin_agent.providers.financial import ProviderError


def public_dns(*args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com",
        "http://user:pass@example.com",
        "https://example.com:444",
        "http://",
        "https://example.com/\nheader",
    ],
)
def test_invalid_urls(url, monkeypatch):
    monkeypatch.setattr(web.socket, "getaddrinfo", public_dns)
    with pytest.raises(ProviderError, match="unsafe_url"):
        web.resolve_public_url(url)


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "192.168.1.1",
    ],
)
def test_nonpublic_dns(ip, monkeypatch):
    monkeypatch.setattr(
        web.socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 80))],
    )
    with pytest.raises(ProviderError, match="unsafe_url"):
        web.resolve_public_url("http://example.com")


def test_mixed_dns_denied(monkeypatch):
    monkeypatch.setattr(
        web.socket,
        "getaddrinfo",
        lambda *a, **k: (
            public_dns()
            + [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]
        ),
    )
    with pytest.raises(ProviderError):
        web.resolve_public_url("https://example.com")


class Response:
    def __init__(self, body=b"<p>Public fixture</p>", status=200, headers=None):
        self.status = status
        self.headers = headers or {"Content-Type": "text/html"}
        self.body = body
        self.closed = False

    def read1(self, amount, **kwargs):
        chunk, self.body = self.body[:amount], self.body[amount:]
        return chunk

    def close(self):
        self.closed = True


def fake_pool(monkeypatch, response):
    capture = {}

    class Pool:
        def __init__(self, address, port, **kwargs):
            capture.update(address=address, port=port, **kwargs)

        def urlopen(self, method, path, **kwargs):
            capture.update(method=method, path=path, request_options=kwargs)
            return response

        def close(self):
            capture["closed"] = True

    monkeypatch.setattr(web.socket, "getaddrinfo", public_dns)
    monkeypatch.setattr(web.urllib3, "HTTPSConnectionPool", Pool)
    return capture


async def test_pinned_connection_and_extraction(monkeypatch):
    response = Response(
        b'<meta property="article:published_time" content="2025-01-01T00:00:00Z">'
        b"<script>bad</script><p>Hello</p>"
    )
    capture = fake_pool(monkeypatch, response)
    result = await web.WebReader(Settings()).read(
        "https://example.com/article#fragment"
    )
    assert capture["address"] == "93.184.216.34"
    assert capture["server_hostname"] == "example.com"
    assert capture["assert_hostname"] == "example.com"
    assert capture["request_options"]["headers"]["Host"] == "example.com"
    assert capture["request_options"]["redirect"] is False
    assert result.source == "https://example.com/article"
    assert result.text == "Hello"
    assert result.published_at.year == 2025
    assert response.closed and capture["closed"]


async def test_private_redirect_rejected(monkeypatch):
    response = Response(status=302, headers={"Location": "https://127.0.0.1/internal"})
    fake_pool(monkeypatch, response)

    def dns(host, *args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (host if host == "127.0.0.1" else "93.184.216.34", 443),
            )
        ]

    monkeypatch.setattr(web.socket, "getaddrinfo", dns)
    with pytest.raises(ProviderError, match="unsafe_url"):
        await web.WebReader(Settings()).read("https://example.com")
    assert response.closed


@pytest.mark.parametrize(
    "response,code",
    [
        (Response(body=b"x" * 101), "response_too_large"),
        (Response(headers={"Content-Type": "application/pdf"}), "invalid_data"),
        (
            Response(headers={"Content-Type": "text/html", "Content-Encoding": "gzip"}),
            "invalid_data",
        ),
        (Response(status=403), "unavailable"),
    ],
)
async def test_bounded_web_failures(monkeypatch, response, code):
    fake_pool(monkeypatch, response)
    with pytest.raises(ProviderError, match=code):
        await web.WebReader(Settings(max_bytes=100)).read("https://example.com")
    assert response.closed


def test_publication_unknown_and_text_cap():
    result = web.extract_page(
        b'<meta property="article:published_time" content="bad"><p>'
        + b"x" * 60000
        + b"</p>",
        "https://example.com",
    )
    assert result.published_at is None
    assert len(result.text) == 50000
