"""Company lookup preserves exchange/currency identity; never authorizes a trade."""

import asyncio
import os
import re

from .financial import FMPProvider, ProviderError


async def search_companies(query, settings):
    query = query.strip()
    if not 1 <= len(query) <= 100:
        raise ProviderError("invalid_input")
    if settings.financial_provider == "mock":
        return (
            [
                {
                    "symbol": "DEMO",
                    "name": "Demo Company (synthetic)",
                    "exchange": "MOCK",
                    "currency": "USD",
                }
            ]
            if query.lower() in "demo company"
            else []
        )
    provider = FMPProvider(os.getenv("FMP_API_KEY"), settings)
    results = await asyncio.gather(
        *(
            provider.fetch(op, params={"query": query, "limit": 10})
            for op in ("search-name", "search-symbol")
        ),
        return_exceptions=True,
    )
    items = {}
    for result in results:
        if isinstance(result, Exception):
            continue
        for row in result.records:
            symbol = row.get("symbol", "")
            if not isinstance(symbol, str) or not re.fullmatch(
                r"[A-Z][A-Z0-9.\-]{0,14}", symbol
            ):
                continue
            if not isinstance(row.get("name"), str):
                continue
            items[symbol] = {
                "symbol": symbol,
                "name": row["name"][:200],
                "exchange": str(
                    row.get("exchange") or row.get("exchangeShortName") or "Unknown"
                )[:40],
                "currency": str(row.get("currency") or "Unknown")[:10],
            }
    if all(isinstance(result, Exception) for result in results):
        raise ProviderError("unavailable")
    return sorted(
        items.values(),
        key=lambda row: (
            row["symbol"] != query.upper(),
            row["name"].lower(),
            row["exchange"],
            row["symbol"],
        ),
    )[:20]
