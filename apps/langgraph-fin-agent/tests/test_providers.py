import asyncio
import json
from decimal import Decimal

import httpx
import pytest

from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.providers.financial import (
    FMPProvider,
    MockFinancialProvider,
    ProviderError,
)
from langgraph_fin_agent.schemas import Evidence, ToolOutcome
from langgraph_fin_agent.tools import build_tools


def provider(handler, **settings):
    return FMPProvider(
        "private-key", Settings(**settings), httpx.MockTransport(handler)
    )


async def test_fmp_header_provenance_and_decimal():
    def handle(request):
        assert request.headers["apikey"] == "private-key"
        assert "private-key" not in str(request.url)
        assert request.url.path == "/stable/income-statement"
        assert request.url.params["symbol"] == "DEMO"
        assert request.url.params["period"] == "quarter"
        return httpx.Response(
            200,
            json=[
                {
                    "symbol": "DEMO",
                    "revenue": 0,
                    "netIncome": None,
                    "customField": "preserved",
                }
            ],
        )

    result = await provider(handle).fetch(
        "income-statement", "DEMO", {"period": "quarter"}
    )
    assert result.records[0]["revenue"] == Decimal(0)
    assert isinstance(result.records[0]["revenue"], Decimal)
    assert result.records[0]["netIncome"] is None
    assert result.records[0]["customField"] == "preserved"
    assert result.published_at is None
    assert result.retrieved_at.tzinfo is not None
    assert "private-key" not in result.model_dump_json()


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_transient_retry(status):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(
            status if len(calls) == 1 else 200, json=[{"symbol": "DEMO", "price": 1}]
        )

    result = await provider(handle).fetch("quote-short", "DEMO")
    assert result.records[0]["price"] == 1
    assert len(calls) == 2


async def test_stable_screener_preserves_tool_name_and_filters():
    def handle(request):
        assert request.url.path == "/stable/company-screener"
        assert request.url.params["marketCapMoreThan"] == "1000000"
        assert "apikey" not in request.url.params
        return httpx.Response(200, json=[{"symbol": "DEMO", "marketCap": 2000000}])

    result = await provider(handle).fetch(
        "stock-screener", params={"marketCapMoreThan": 1000000}
    )
    assert result.kind == "stock-screener"
    assert "company-screener" in result.source


@pytest.mark.parametrize("status", [401, 403, 404, 302])
async def test_permanent_status_no_retry(status):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status)

    with pytest.raises(ProviderError, match="unavailable"):
        await provider(handle).fetch("profile", "DEMO")
    assert len(calls) == 1


async def test_retry_exhausted():
    calls = []

    def handle(request):
        calls.append(request)
        raise httpx.ConnectError("private-key")

    with pytest.raises(ProviderError) as exc:
        await provider(handle, max_attempts=2).fetch("profile", "DEMO")
    assert len(calls) == 2
    assert "private-key" not in str(exc.value)


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b"[]",
        b"not-json",
        b"[null]",
        b'[{"symbol":"WRONG","price":1}]',
        b'[{"symbol":"DEMO","price":"NaN"}]',
        b'[{"symbol":"DEMO","price":Infinity}]',
        b'{"Error Message":"private-key"}',
    ],
)
async def test_bad_financial_payload(body):
    with pytest.raises(ProviderError):
        await provider(lambda _: httpx.Response(200, content=body)).fetch(
            "quote-short", "DEMO"
        )


async def test_body_limit():
    with pytest.raises(ProviderError, match="response_too_large"):
        await provider(
            lambda _: httpx.Response(200, content=b"x" * 101), max_bytes=100
        ).fetch("profile", "DEMO")


async def test_provider_timeout():
    async def slow(_):
        await asyncio.sleep(1)
        return httpx.Response(200)

    with pytest.raises(ProviderError, match="timeout"):
        await provider(slow, node_timeout=0.01).fetch("profile", "DEMO")


async def test_no_key_no_request():
    def forbidden(_):
        raise AssertionError("Unexpected transport")

    with pytest.raises(ProviderError, match="unavailable"):
        await FMPProvider(None, Settings(), httpx.MockTransport(forbidden)).fetch(
            "profile", "DEMO"
        )


async def test_market_cap_error_safe_envelope():
    class Broken:
        async def fetch(self, *args, **kwargs):
            raise RuntimeError("secret")

    financial, _ = build_tools(Broken())
    result = await next(t for t in financial if t.name == "get_market_cap").ainvoke(
        {"symbol": "DEMO"}
    )
    parsed = ToolOutcome.model_validate_json(result)
    assert parsed.error.code == "invalid_data"
    assert parsed.evidence is None
    assert "secret" not in result


async def test_screener_full_parameter_mapping():
    calls = []

    class Recording(MockFinancialProvider):
        async def fetch(self, operation, symbol=None, params=None):
            calls.append(params)
            return await super().fetch(operation, symbol, params)

    financial, _ = build_tools(Recording())
    tool = next(t for t in financial if t.name == "get_stock_screener")
    args = {
        "market_cap_more_than": 1,
        "market_cap_lower_than": 1000000,
        "price_more_than": 1,
        "price_lower_than": 100,
        "beta_more_than": 0,
        "beta_lower_than": 2,
        "volume_more_than": 0,
        "volume_lower_than": 1000,
        "dividend_more_than": 0,
        "dividend_lower_than": 10,
        "is_etf": False,
        "is_fund": False,
        "is_actively_trading": True,
        "sector": "Technology",
        "industry": "Software",
        "country": "US",
        "exchange": "NASDAQ",
        "limit": 10,
    }
    await tool.ainvoke(args)
    assert len(calls[0]) == len(args)
    assert calls[0]["isActivelyTrading"] == "true"
    assert calls[0]["dividendLowerThan"] == 10


@pytest.mark.parametrize(
    "args",
    [{"limit": 0}, {"limit": 1001}, {"price_more_than": 50, "price_lower_than": 1}],
)
async def test_screener_invalid_bounds(args):
    tools, _ = build_tools(MockFinancialProvider())
    result = await next(t for t in tools if t.name == "get_stock_screener").ainvoke(
        args
    )
    assert json.loads(result)["error"]["code"] == "invalid_input"


def test_nonfinite_nested_evidence():
    with pytest.raises(ValueError):
        Evidence(
            source="fixture://data",
            kind="profile",
            records=[{"nested": {"x": float("nan")}}],
        )


async def test_synthetic_screener_honors_filters():
    provider = MockFinancialProvider()
    with pytest.raises(ProviderError, match="unavailable"):
        await provider.fetch("stock-screener", params={"marketCapMoreThan": 99999999})
    with pytest.raises(ProviderError, match="unavailable"):
        await provider.fetch("stock-screener", params={"isEtf": "true"})


async def test_nonfinite_screener_input():
    tools, _ = build_tools(MockFinancialProvider())
    result = await next(t for t in tools if t.name == "get_stock_screener").ainvoke(
        {"beta_more_than": float("nan")}
    )
    assert json.loads(result)["error"]["code"] == "invalid_input"
