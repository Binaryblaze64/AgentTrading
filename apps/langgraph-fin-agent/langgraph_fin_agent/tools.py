"""Original tool names/arguments, now backed by injectable validated read providers.

Derived from Relari.ai agent-examples, MIT, copyright 2024 Relari.ai.
Return contracts intentionally change to evidence/error envelopes with artifacts.
"""

import asyncio
import os
from typing import Literal, Optional

from langchain_core.tools import tool

from .config import Settings
from .budgets import active_tool_budget
from .providers.financial import (
    FinancialProvider,
    FMPProvider,
    MockFinancialProvider,
    ProviderError,
)
from .providers.web import WebReader
from .schemas import Evidence, ResearchError, ToolOutcome


def build_tools(
    provider: FinancialProvider | None = None, web_reader=None, settings=None
):
    """Bind providers without exposing them or credentials as LLM tool arguments."""
    settings = settings or Settings()
    provider = (
        provider
        if provider is not None
        else (
            MockFinancialProvider()
            if settings.financial_provider == "mock"
            else FMPProvider(os.getenv("FMP_API_KEY"), settings)
        )
    )
    web_reader = web_reader if web_reader is not None else WebReader(settings)
    if isinstance(provider, FMPProvider):
        from .providers.issuer import IssuerFallbackProvider

        provider = IssuerFallbackProvider(provider, settings)

    async def outcome(stage, call):
        budget = active_tool_budget.get()
        if budget is not None:
            if budget.remaining <= 0:
                result = ToolOutcome(
                    error=ResearchError(stage=stage, code="budget_exhausted")
                )
                return result.model_dump_json(), result
            budget.remaining -= (
                1  # No await before reservation: atomic in this event loop.
            )
        try:
            async with asyncio.timeout(settings.node_timeout):
                evidence = Evidence.model_validate(await call())
            result = ToolOutcome(evidence=evidence)
        except TimeoutError:
            result = ToolOutcome(error=ResearchError(stage=stage, code="timeout"))
        except ProviderError as exc:
            result = ToolOutcome(error=ResearchError(stage=stage, code=exc.code))
        except Exception:
            result = ToolOutcome(error=ResearchError(stage=stage, code="invalid_data"))
        return result.model_dump_json(), result

    @tool(response_format="content_and_artifact")
    async def generate_single_line_item_query(
        ticker: str,
        statement: Literal[
            "income-statement", "balance-sheet-statement", "cash-flow-statement"
        ] = "income-statement",
        period: Literal["annual", "quarter"] = "annual",
    ) -> tuple[str, ToolOutcome]:
        """Generate a single line item query for a given ticker."""
        return await outcome(
            "generate_single_line_item_query",
            lambda: provider.fetch(statement, ticker, {"period": period}),
        )

    @tool(response_format="content_and_artifact")
    async def get_stock_price(symbol: str) -> tuple[str, ToolOutcome]:
        """Fetch the current stock price for a given symbol."""
        return await outcome(
            "get_stock_price", lambda: provider.fetch("quote-short", symbol)
        )

    @tool(response_format="content_and_artifact")
    async def get_company_profile(symbol: str) -> tuple[str, ToolOutcome]:
        """Fetch the company profile for a given symbol."""
        return await outcome(
            "get_company_profile", lambda: provider.fetch("profile", symbol)
        )

    @tool(response_format="content_and_artifact")
    async def get_financial_ratios(
        symbol: str, period: Literal["annual", "quarter"] = "annual"
    ) -> tuple[str, ToolOutcome]:
        """Fetch financial ratios for a given symbol."""
        return await outcome(
            "get_financial_ratios",
            lambda: provider.fetch("ratios", symbol, {"period": period}),
        )

    @tool(response_format="content_and_artifact")
    async def get_key_metrics(
        symbol: str, period: Literal["annual", "quarter"] = "annual"
    ) -> tuple[str, ToolOutcome]:
        """Fetch key metrics for a given symbol."""
        return await outcome(
            "get_key_metrics",
            lambda: provider.fetch("key-metrics", symbol, {"period": period}),
        )

    @tool(response_format="content_and_artifact")
    async def get_market_cap(symbol: str) -> tuple[str, ToolOutcome]:
        """Fetch the current market cap for a given symbol."""
        return await outcome(
            "get_market_cap", lambda: provider.fetch("market-capitalization", symbol)
        )

    @tool(response_format="content_and_artifact")
    async def get_stock_screener(
        market_cap_more_than: Optional[int] = None,
        market_cap_lower_than: Optional[int] = None,
        price_more_than: Optional[float] = None,
        price_lower_than: Optional[float] = None,
        beta_more_than: Optional[float] = None,
        beta_lower_than: Optional[float] = None,
        volume_more_than: Optional[int] = None,
        volume_lower_than: Optional[int] = None,
        dividend_more_than: Optional[float] = None,
        dividend_lower_than: Optional[float] = None,
        is_etf: Optional[bool] = None,
        is_fund: Optional[bool] = None,
        is_actively_trading: Optional[bool] = None,
        sector: Optional[str] = None,
        industry: Optional[str] = None,
        country: Optional[str] = None,
        exchange: Optional[str] = None,
        limit: int = 10,
    ) -> tuple[str, ToolOutcome]:
        """Fetch stocks based on screening criteria."""
        values = dict(locals())
        # Preserve upstream snake_case-to-camelCase mapping for every filter.
        params = {
            "".join(
                word.capitalize() if i else word for i, word in enumerate(k.split("_"))
            ): str(v).lower() if isinstance(v, bool) else v
            for k, v in values.items()
            if v is not None and k not in ("provider", "outcome")
        }
        if not 1 <= limit <= 1000:
            result = ToolOutcome(
                error=ResearchError(stage="get_stock_screener", code="invalid_input")
            )
            return result.model_dump_json(), result
        for low, high in [
            (market_cap_more_than, market_cap_lower_than),
            (price_more_than, price_lower_than),
            (beta_more_than, beta_lower_than),
            (volume_more_than, volume_lower_than),
            (dividend_more_than, dividend_lower_than),
        ]:
            if low is not None and high is not None and low > high:
                result = ToolOutcome(
                    error=ResearchError(
                        stage="get_stock_screener", code="invalid_input"
                    )
                )
                return result.model_dump_json(), result
        return await outcome(
            "get_stock_screener",
            lambda: provider.fetch("stock-screener", params=params),
        )

    @tool(response_format="content_and_artifact")
    async def read_webpage(url: str) -> tuple[str, ToolOutcome]:
        """Read text content from a given webpage URL."""
        return await outcome("read_webpage", lambda: web_reader.read(url))

    return [
        get_stock_price,
        get_company_profile,
        get_financial_ratios,
        get_key_metrics,
        get_market_cap,
        get_stock_screener,
        generate_single_line_item_query,
    ], [read_webpage]


# Compatibility names for callers importing the original tools. The application builds
# fresh bindings after explicit configuration; these defaults do not make network calls.
FINANCIAL_TOOLS, WEB_TOOLS = build_tools()
(
    get_stock_price,
    get_company_profile,
    get_financial_ratios,
    get_key_metrics,
    get_market_cap,
    get_stock_screener,
    generate_single_line_item_query,
) = FINANCIAL_TOOLS
read_webpage = WEB_TOOLS[0]
