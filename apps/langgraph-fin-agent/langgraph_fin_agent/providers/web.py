"""Bounded public webpage reading, retaining upstream BeautifulSoup extraction."""

import asyncio
import ipaddress
import socket
import time
import threading
from datetime import datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

import certifi
import urllib3
from bs4 import BeautifulSoup

from ..config import Settings
from ..schemas import Evidence
from .financial import ProviderError


def resolve_public_url(url: str) -> tuple[str, str, int, str]:
    """Validate every DNS answer and pin the selected public address for connection."""
    if len(url) > 4096 or any(ord(c) < 33 for c in url):
        raise ProviderError("unsafe_url")
    try:
        parts = urlsplit(url)
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username
            or parts.password
        ):
            raise ValueError()
        port = parts.port or (443 if parts.scheme == "https" else 80)
        if port != (443 if parts.scheme == "https" else 80):
            raise ValueError()
        host = parts.hostname.encode("idna").decode("ascii")
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        }
        if not addresses or any(
            not ipaddress.ip_address(ip).is_global for ip in addresses
        ):
            raise ValueError()
        clean = urlunsplit(
            (parts.scheme, parts.netloc, parts.path or "/", parts.query, "")
        )
        return clean, sorted(addresses)[0], port, host
    except (ValueError, UnicodeError, OSError):
        raise ProviderError("unsafe_url") from None


def extract_page(html: bytes, source: str) -> Evidence:
    soup = BeautifulSoup(html, "html.parser")
    published = None
    tag = soup.find("meta", attrs={"property": "article:published_time"})
    if tag and tag.get("content"):
        try:
            candidate = datetime.fromisoformat(tag["content"].replace("Z", "+00:00"))
            if candidate.tzinfo is not None:
                published = candidate
        except ValueError:
            pass
    for element in soup(["script", "style"]):
        element.decompose()
    lines = (
        line.strip() for line in soup.get_text(separator="\n", strip=True).splitlines()
    )
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    text = "\n".join(chunk for chunk in chunks if chunk)[:50000]
    return Evidence(source=source, kind="webpage", text=text, published_at=published)


def extract_pdf(body: bytes, source: str) -> Evidence:
    """Extract bounded public PDF text; no URLs or embedded actions are executed."""
    if not body.lstrip().startswith(b"%PDF-"):
        raise ProviderError("invalid_data")
    try:
        return _extract_pdf(body, source)
    except ProviderError:
        raise
    except Exception:
        raise ProviderError("invalid_data") from None


def _extract_pdf(body: bytes, source: str) -> Evidence:
    from io import BytesIO
    from pypdf import PdfReader

    document = PdfReader(BytesIO(body))
    if document.is_encrypted or len(document.pages) > 100:
        raise ProviderError("invalid_data")
    chunks = []
    size = 0
    for page in document.pages:
        # Avoid inflating an oversized page content stream for text extraction.
        contents = page.get_contents()
        if contents is not None and len(contents.get_data()) > 5_000_000:
            raise ProviderError("response_too_large")
        text = page.extract_text() or ""
        chunks.append(text[: 50000 - size])
        size += len(chunks[-1]) + 1
        if size >= 50000:
            break
    text = "\n".join(chunks)[:50000]
    if not text.strip():
        raise ProviderError("invalid_data")
    return Evidence(source=source, kind="public-pdf", text=text)


class WebReader:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def read(self, url: str) -> Evidence:
        cancelled = threading.Event()
        try:
            async with asyncio.timeout(self.settings.node_timeout):
                return await asyncio.to_thread(self._read, url, cancelled)
        except TimeoutError:
            raise ProviderError("timeout") from None
        except ProviderError:
            raise
        except Exception:
            raise ProviderError("provider_failure") from None
        finally:
            cancelled.set()

    def _read(self, url: str, cancelled: threading.Event) -> Evidence:
        deadline = time.monotonic() + self.settings.node_timeout
        for hop in range(self.settings.max_redirects + 1):
            clean, address, port, host = resolve_public_url(url)
            if cancelled.is_set() or time.monotonic() > deadline:
                raise ProviderError("timeout")
            parts = urlsplit(clean)
            options = dict(
                timeout=urllib3.Timeout(
                    connect=self.settings.request_timeout,
                    read=self.settings.request_timeout,
                ),
                retries=False,
            )
            if parts.scheme == "https":
                pool = urllib3.HTTPSConnectionPool(
                    address,
                    port,
                    assert_hostname=host,
                    server_hostname=host,
                    cert_reqs="CERT_REQUIRED",
                    ca_certs=certifi.where(),
                    **options,
                )
            else:
                pool = urllib3.HTTPConnectionPool(address, port, **options)
            try:
                path = urlunsplit(("", "", parts.path, parts.query, ""))
                response = pool.urlopen(
                    "GET",
                    path,
                    headers={
                        "Host": f"[{host}]" if ":" in host else host,
                        "Accept-Encoding": "identity",
                        "User-Agent": "AgentTradeResearch/0.1",
                    },
                    redirect=False,
                    assert_same_host=False,
                    preload_content=False,
                )
                try:
                    if response.status in (301, 302, 303, 307, 308):
                        location = response.headers.get("Location")
                        if not location or hop == self.settings.max_redirects:
                            raise ProviderError("unsafe_url")
                        url = urljoin(clean, location)
                        continue
                    if response.status != 200:
                        raise ProviderError("unavailable")
                    if (
                        response.headers.get("Content-Encoding", "identity").lower()
                        != "identity"
                    ):
                        raise ProviderError("invalid_data")
                    content_type = response.headers.get("Content-Type", "").lower()
                    if not any(
                        kind in content_type
                        for kind in ("text/html", "application/pdf")
                    ):
                        raise ProviderError("invalid_data")
                    body = bytearray()
                    while True:
                        if cancelled.is_set() or time.monotonic() > deadline:
                            raise ProviderError("timeout")
                        chunk = response.read1(8192, decode_content=False)
                        if not chunk:
                            break
                        body.extend(chunk)
                        if len(body) > self.settings.max_bytes:
                            raise ProviderError("response_too_large")
                    if "application/pdf" in content_type:
                        return extract_pdf(bytes(body), clean)
                    return extract_page(bytes(body), clean)
                finally:
                    response.close()
            finally:
                pool.close()
        raise ProviderError("unavailable")


class MockWebReader:
    async def read(self, url: str) -> Evidence:
        if url != "https://example.com":
            raise ProviderError("unavailable")
        return Evidence(
            source="fixture://synthetic/web/example",
            kind="webpage",
            synthetic=True,
            text="Synthetic company event. This is a fixture, not current news.",
        )
