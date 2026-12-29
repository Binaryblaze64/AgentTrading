"""Preserve all upstream financial capabilities behind one read-only interface."""

import asyncio
import json
import re
import math
from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import httpx
from pydantic import SecretStr

from ..config import Settings
from ..schemas import Evidence, Operation

OPERATIONS = {
    "search-name",
    "search-symbol",
    "quote-short",
    "profile",
    "ratios",
    "key-metrics",
    "market-capitalization",
    "stock-screener",
    "income-statement",
    "balance-sheet-statement",
    "cash-flow-statement",
}
MONEY_FIELDS = {
    "price",
    "marketCap",
    "mktCap",
    "revenue",
    "netIncome",
    "totalDebt",
    "operatingCashFlow",
    "freeCashFlow",
    "totalAssets",
    "totalLiabilities",
    "cashAndCashEquivalents",
    "grossProfit",
    "operatingIncome",
    "netProfitMargin",
    "grossProfitMargin",
    "operatingProfitMargin",
    "debtEquityRatio",
    "peRatio",
    "pbRatio",
    "returnOnEquity",
}


class ProviderError(Exception):
    """Only a fixed public error code crosses the provider boundary."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class FinancialProvider(Protocol):
    async def fetch(
        self,
        operation: Operation,
        symbol: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> Evidence: ...


def validate_query(operation: str, symbol: str | None, params: dict) -> None:
    if operation not in OPERATIONS:
        raise ProviderError("invalid_input")
    if operation.startswith("search-"):
        if (
            not isinstance(params.get("query"), str)
            or not 1 <= len(params["query"].strip()) <= 100
        ):
            raise ProviderError("invalid_input")
        if not 1 <= params.get("limit", 10) <= 20:
            raise ProviderError("invalid_input")
    if operation not in ("stock-screener", "search-name", "search-symbol") and (
        symbol is None or not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", symbol)
    ):
        raise ProviderError("invalid_input")
    if any(key.lower() in ("apikey", "api_key", "authorization") for key in params):
        raise ProviderError("invalid_input")
    if any(
        isinstance(value, float) and not math.isfinite(value)
        for value in params.values()
    ):
        raise ProviderError("invalid_input")
    if "period" in params and params["period"] not in ("annual", "quarter"):
        raise ProviderError("invalid_input")


def normalize_records(payload: Any, symbol: str | None) -> list[dict]:
    """Retain every provider field; validate records and preserve null versus zero."""
    if not isinstance(payload, list) or not payload or len(payload) > 1000:
        raise ProviderError("unavailable" if payload == [] else "invalid_data")
    records = []
    for item in payload:
        if (
            not isinstance(item, dict)
            or not item
            or "error" in item
            or "Error Message" in item
        ):
            raise ProviderError("invalid_data")
        if symbol is not None and item.get("symbol") != symbol:
            raise ProviderError("invalid_data")
        row = dict(item)
        for key in MONEY_FIELDS & row.keys():
            if row[key] is not None:
                try:
                    if isinstance(row[key], bool):
                        raise ValueError()
                    row[key] = Decimal(str(row[key]))
                    if not row[key].is_finite():
                        raise ValueError()
                except (ValueError, InvalidOperation):
                    raise ProviderError("invalid_data") from None
        records.append(row)
    return records


class FMPProvider:
    """Bounded reads on FMP's stable API, preserving agent-facing operations."""

    def __init__(self, api_key: str | None, settings: Settings, transport=None):
        self._key = SecretStr(api_key or "")
        self.settings = settings
        self.transport = transport

    async def fetch(self, operation: Operation, symbol=None, params=None) -> Evidence:
        params = dict(params or {})
        validate_query(operation, symbol, params)
        if not self._key.get_secret_value():
            raise ProviderError("unavailable")
        # Credentials are sent only in a documented header, never in evidence URLs.
        endpoint = "company-screener" if operation == "stock-screener" else operation
        url = "https://financialmodelingprep.com/stable/" + endpoint
        if symbol is not None:
            params["symbol"] = symbol
        try:
            async with asyncio.timeout(self.settings.node_timeout):
                async with httpx.AsyncClient(
                    transport=self.transport,
                    trust_env=False,
                    follow_redirects=False,
                    timeout=self.settings.request_timeout,
                ) as client:
                    for attempt in range(self.settings.max_attempts):
                        try:
                            async with client.stream(
                                "GET",
                                url,
                                params=params,
                                headers={
                                    "apikey": self._key.get_secret_value(),
                                    "Accept-Encoding": "identity",
                                },
                            ) as response:
                                if response.status_code in (429, 500, 502, 503, 504):
                                    if attempt + 1 == self.settings.max_attempts:
                                        raise ProviderError("unavailable")
                                elif response.status_code == 402:
                                    raise ProviderError("access_restricted")
                                elif response.status_code != 200:
                                    raise ProviderError("unavailable")
                                else:
                                    if (
                                        response.headers.get(
                                            "content-encoding", "identity"
                                        ).lower()
                                        != "identity"
                                    ):
                                        raise ProviderError("invalid_data")
                                    data = bytearray()
                                    async for chunk in response.aiter_bytes(
                                        chunk_size=8192
                                    ):
                                        data.extend(chunk)
                                        if len(data) > self.settings.max_bytes:
                                            raise ProviderError("response_too_large")
                                    payload = json.loads(
                                        data,
                                        parse_float=Decimal,
                                        parse_constant=lambda _: (_ for _ in ()).throw(
                                            ValueError()
                                        ),
                                    )
                                    return Evidence(
                                        source=url
                                        + ("?" + urlencode(params) if params else ""),
                                        kind=operation,
                                        records=[]
                                        if operation.startswith("search-")
                                        and payload == []
                                        else normalize_records(payload, symbol),
                                    )
                        except (httpx.TimeoutException, httpx.NetworkError):
                            if attempt + 1 == self.settings.max_attempts:
                                raise ProviderError("unavailable") from None
                        await asyncio.sleep(0.1 * 2**attempt)
        except TimeoutError:
            raise ProviderError("timeout") from None
        except ProviderError:
            raise
        except Exception:
            raise ProviderError("invalid_data") from None
        raise ProviderError("unavailable")


class MockFinancialProvider:
    """Synthetic fixtures for every original capability; no real-company impersonation."""

    async def fetch(self, operation: Operation, symbol=None, params=None) -> Evidence:
        params = dict(params or {})
        validate_query(operation, symbol, params)
        if symbol not in (None, "DEMO"):
            raise ProviderError("unavailable")
        fields = {
            "quote-short": {"price": "42", "volume": 100},
            "profile": {"companyName": "Fictional Demo Inc.", "price": "42"},
            "ratios": {"netProfitMargin": "0.10", "debtEquityRatio": None},
            "key-metrics": {"peRatio": "12", "marketCap": "420000"},
            "market-capitalization": {"marketCap": "420000"},
            "stock-screener": {
                "companyName": "Fictional Demo Inc.",
                "marketCap": "420000",
            },
            "income-statement": {"revenue": "1000000", "netIncome": "100000"},
            "balance-sheet-statement": {"totalAssets": "500000", "totalDebt": "0"},
            "cash-flow-statement": {"operatingCashFlow": None, "freeCashFlow": "20000"},
        }
        row = {"symbol": "DEMO", "date": "2025-12-31", **fields[operation]}
        if operation == "stock-screener":
            row.update(
                price="42",
                beta="1",
                volume=100,
                dividend="0",
                isEtf=False,
                isFund=False,
                isActivelyTrading=True,
                sector="Technology",
                industry="Software",
                country="US",
                exchange="NASDAQ",
            )
            for key, value in params.items():
                if key == "limit":
                    continue
                if key.endswith("MoreThan") or key.endswith("LowerThan"):
                    suffix = "MoreThan" if key.endswith("MoreThan") else "LowerThan"
                    actual = Decimal(str(row[key[: -len(suffix)]]))
                    threshold = Decimal(str(value))
                    if (suffix == "MoreThan" and actual < threshold) or (
                        suffix == "LowerThan" and actual > threshold
                    ):
                        raise ProviderError("unavailable")
                elif str(row.get(key)).lower() != str(value).lower():
                    raise ProviderError("unavailable")
        if "period" in params:
            row["period"] = params["period"]
        return Evidence(
            source=f"fixture://synthetic/{operation}/DEMO",
            kind=operation,
            synthetic=True,
            records=normalize_records([row], symbol),
        )
