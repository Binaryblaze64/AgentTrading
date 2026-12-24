"""Read-only daily bars/news provider. No trading client or broker capability."""

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Protocol
from zoneinfo import ZoneInfo

import httpx
from pydantic import SecretStr

from ..agents.contracts import AnalysisScope, Article, Bar
from ..schemas import Evidence
from .financial import ProviderError


class MarketResearchProvider(Protocol):
    async def bars(self, symbol: str, as_of: datetime) -> Evidence: ...
    async def news(self, symbol: str, as_of: datetime) -> Evidence: ...


class AlpacaResearchProvider:
    """Bounded HTTPX GETs to fixed market-data endpoints; separate from Phase 2 SDK."""

    def __init__(self, settings, *, api_key=None, secret_key=None, transport=None):
        self.settings = settings
        self._key = SecretStr(
            api_key if api_key is not None else os.getenv("ALPACA_API_KEY", "")
        )
        self._secret = SecretStr(
            secret_key if secret_key is not None else os.getenv("ALPACA_SECRET_KEY", "")
        )
        self.transport = transport

    async def _get(self, path, params):
        if not self._key.get_secret_value() or not self._secret.get_secret_value():
            raise ProviderError("unavailable")
        # Paths originate only in methods below; source URLs are never followed.
        if path not in ("/v2/stocks/bars", "/v1beta1/news"):
            raise ProviderError("invalid_input")
        try:
            async with asyncio.timeout(self.settings.node_timeout):
                async with httpx.AsyncClient(
                    transport=self.transport,
                    trust_env=False,
                    follow_redirects=False,
                    timeout=self.settings.request_timeout,
                ) as client:
                    async with client.stream(
                        "GET",
                        "https://data.alpaca.markets" + path,
                        params=params,
                        headers={
                            "APCA-API-KEY-ID": self._key.get_secret_value(),
                            "APCA-API-SECRET-KEY": self._secret.get_secret_value(),
                        },
                    ) as response:
                        if response.status_code != 200:
                            raise ProviderError("provider_failure")
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > self.settings.max_bytes:
                                raise ProviderError("response_too_large")
                        data = json.loads(body, parse_float=Decimal)
                        if not isinstance(data, dict) or data.get("next_page_token"):
                            raise ProviderError(
                                "invalid_data"
                            )  # Incomplete history is not complete evidence.
                        return data
        except ProviderError:
            raise
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except Exception:
            raise ProviderError("provider_failure") from None

    async def bars(self, symbol, as_of):
        AnalysisScope(symbol=symbol)
        data = await self._get(
            "/v2/stocks/bars",
            {
                "symbols": symbol,
                "timeframe": "1Day",
                "feed": "iex",
                "adjustment": "raw",
                "start": (as_of - timedelta(days=120)).isoformat(),
                "end": as_of.isoformat(),
                "limit": 500,
                "sort": "asc",
            },
        )
        try:
            rows = data["bars"][symbol]
            if not isinstance(rows, list) or not rows or len(rows) > 500:
                raise ValueError()
            bars = []
            for row in rows:
                start = datetime.fromisoformat(row["t"].replace("Z", "+00:00"))
                if start.tzinfo is None:
                    raise ValueError()
                # Daily bars are timestamped at their start. Delay availability until
                # the next New York midnight, conservatively excluding partial days.
                end = (
                    start.astimezone(ZoneInfo("America/New_York")).replace(
                        hour=0, minute=0, second=0, microsecond=0
                    )
                    + timedelta(days=1)
                ).astimezone(timezone.utc)
                if end > as_of:
                    continue
                bars.append(
                    Bar(
                        timestamp=end,
                        open=row["o"],
                        high=row["h"],
                        low=row["l"],
                        close=row["c"],
                        volume=row["v"],
                    ).model_dump(mode="json")
                )
            return Evidence(
                source="https://data.alpaca.markets/v2/stocks/bars",
                kind="daily-bars",
                records=bars,
                text=f"{symbol}: raw IEX daily bars; no corporate-action adjustment.",
            )
        except Exception:
            raise ProviderError("invalid_data") from None

    async def news(self, symbol, as_of):
        AnalysisScope(symbol=symbol)
        data = await self._get(
            "/v1beta1/news",
            {
                "symbols": symbol,
                "start": (as_of - timedelta(days=7)).isoformat(),
                "end": as_of.isoformat(),
                "limit": 20,
                "sort": "desc",
                "include_content": "false",
            },
        )
        try:
            rows = data["news"]
            if not isinstance(rows, list) or not rows or len(rows) > 20:
                raise ValueError()
            articles = [
                Article(
                    id=str(row["id"]),
                    symbols=row["symbols"],
                    headline=row["headline"],
                    summary=row.get("summary") or "",
                    url=row["url"],
                    published_at=row["created_at"],
                    updated_at=row["updated_at"],
                ).model_dump(mode="json")
                for row in rows
            ]
            return Evidence(
                source="https://data.alpaca.markets/v1beta1/news",
                kind="news-feed",
                records=articles,
            )
        except Exception:
            raise ProviderError("invalid_data") from None


class MockMarketResearchProvider:
    """Fixed synthetic history and articles relative to this run's cutoff."""

    async def bars(self, symbol, as_of):
        AnalysisScope(symbol=symbol)
        if symbol != "DEMO":
            raise ProviderError("unavailable")
        rows = []
        for i in range(40):
            close = Decimal(38) + Decimal(i) / 10
            rows.append(
                Bar(
                    timestamp=as_of - timedelta(days=40 - i),
                    open=close,
                    high=close + 1,
                    low=close - 1,
                    close=close,
                    volume=1000 + i,
                ).model_dump(mode="json")
            )
        return Evidence(
            source="fixture://synthetic/daily-bars/DEMO",
            kind="daily-bars",
            synthetic=True,
            records=rows,
        )

    async def news(self, symbol, as_of):
        AnalysisScope(symbol=symbol)
        if symbol != "DEMO":
            raise ProviderError("unavailable")
        article = Article(
            id="demo-news",
            symbols=(symbol,),
            headline="Synthetic DEMO product launch",
            summary="Fixture launch with uncertain demand and execution costs.",
            url="https://example.com/synthetic-demo-news",
            published_at=as_of - timedelta(hours=1),
            updated_at=as_of - timedelta(hours=1),
        )
        return Evidence(
            source="fixture://synthetic/news/DEMO",
            kind="news-feed",
            synthetic=True,
            records=[article.model_dump(mode="json")],
        )
