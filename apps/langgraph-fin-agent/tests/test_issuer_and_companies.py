import asyncio
from io import BytesIO

import httpx
import pytest
from pypdf import PdfWriter

from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.schemas import Evidence
from langgraph_fin_agent.providers.financial import FMPProvider, ProviderError
from langgraph_fin_agent.providers.issuer import IssuerFallbackProvider, HDFC_RELEASE
from langgraph_fin_agent.providers.web import extract_pdf
from langgraph_fin_agent.providers.companies import search_companies


class Restricted:
    async def fetch(self, operation, symbol=None, params=None):
        if operation == "profile":
            return Evidence(
                source="https://financialmodelingprep.com/stable/profile",
                kind="profile",
                records=[{"symbol": symbol, "price": 10}],
            )
        raise ProviderError("access_restricted")


class Reader:
    def __init__(self):
        self.calls = 0

    async def read(self, url):
        self.calls += 1
        assert url == HDFC_RELEASE
        await asyncio.sleep(0)
        return Evidence(
            source=url,
            kind="public-pdf",
            text="Synthetic test disclosure, amounts in INR.",
        )


async def test_fallback_preserves_source_period_and_deduplicates_parallel_reads():
    reader = Reader()
    provider = IssuerFallbackProvider(Restricted(), Settings(), reader)
    a, b = await asyncio.gather(
        provider.fetch("income-statement", "HDB"), provider.fetch("ratios", "HDB")
    )
    assert a.id == b.id and reader.calls == 1
    assert a.kind == "issuer-financial-release" and a.source == HDFC_RELEASE
    assert a.published_at.isoformat().startswith("2026-10-17")
    assert a.records[0]["reporting_period_end"] == "2026-09-30"
    assert "not a current quote" in a.text
    assert "FMP access is restricted" in a.text


async def test_profile_snapshot_is_not_labeled_as_live_quote():
    result = await IssuerFallbackProvider(Restricted(), Settings()).fetch(
        "quote-short", "HDB"
    )
    assert result.kind == "profile"
    assert "not an executable" in result.text


async def test_fallback_does_not_hide_other_failures_or_invent_other_issuers():
    with pytest.raises(ProviderError, match="access_restricted"):
        await IssuerFallbackProvider(Restricted(), Settings()).fetch(
            "income-statement", "OTHER"
        )

    class Failed:
        async def fetch(self, *args):
            raise ProviderError("invalid_data")

    with pytest.raises(ProviderError, match="invalid_data"):
        await IssuerFallbackProvider(Failed(), Settings()).fetch(
            "income-statement", "HDB"
        )


async def test_fmp_402_is_explicit_and_not_retried():
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(402, json={"detail": "private provider detail"})

    provider = FMPProvider("synthetic-key", Settings(), httpx.MockTransport(respond))
    with pytest.raises(ProviderError, match="^access_restricted$"):
        await provider.fetch("ratios", "HDB")
    assert len(calls) == 1


async def test_search_keeps_distinct_listings_and_deduplicates(monkeypatch):
    async def fetch(self, operation, symbol=None, params=None):
        assert params == {"query": "HDFC Bank", "limit": 10}
        return Evidence(
            source="https://financialmodelingprep.com/stable/search-name",
            kind=operation,
            records=[
                {
                    "symbol": "HDB",
                    "name": "HDFC Bank Limited",
                    "exchange": "NYSE",
                    "currency": "USD",
                },
                {
                    "symbol": "HDFCBANK.NS",
                    "name": "HDFC Bank Limited",
                    "exchange": "NSE",
                    "currency": "INR",
                },
                {"symbol": "bad symbol", "name": "Invalid"},
            ],
        )

    monkeypatch.setattr(FMPProvider, "fetch", fetch)
    results = await search_companies(" HDFC Bank ", Settings())
    assert {r["symbol"] for r in results} == {"HDB", "HDFCBANK.NS"}
    assert {r["currency"] for r in results} == {"USD", "INR"}


async def test_search_empty_results_are_not_provider_failure():
    provider = FMPProvider(
        "synthetic-key",
        Settings(),
        httpx.MockTransport(lambda request: httpx.Response(200, json=[])),
    )
    assert (
        await provider.fetch("search-name", params={"query": "No match"})
    ).records == []


def test_pdf_rejects_empty_and_excessive_pages():
    for count in (1, 101):
        writer = PdfWriter()
        for _ in range(count):
            writer.add_blank_page(width=100, height=100)
        stream = BytesIO()
        writer.write(stream)
        with pytest.raises(ProviderError, match="invalid_data"):
            extract_pdf(stream.getvalue(), "https://example.org/report.pdf")
