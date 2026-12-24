"""Provider port and synthetic adapter derived from upstream statement-tool semantics.

Upstream: Relari.ai agent-examples, MIT, copyright 2024 Relari.ai.
No upstream transport/client initialization is imported.
"""

from datetime import datetime, timezone
from typing import Any, Protocol

from .schemas import FundamentalAnalysis


class FinancialProvider(Protocol):
    async def fundamentals(self, symbol: str) -> FundamentalAnalysis:
        """Return dated statement evidence or raise; never substitute zero."""
        ...


def parse_statement(symbol: str, row: dict[str, Any]) -> FundamentalAnalysis:
    """Normalize FMP-style field names while preserving absent and zero values."""
    if row.get("symbol") != symbol or "error" in row or "Error Message" in row:
        raise ValueError("Invalid statement response")
    return FundamentalAnalysis(
        symbol=symbol,
        period_end=row["date"],
        observed_at=row["observed_at"],
        source=row["source"],
        synthetic=row["synthetic"],
        revenue=row.get("revenue"),
        net_income=row.get("netIncome"),
        total_debt=row.get("totalDebt"),
        operating_cash_flow=row.get("operatingCashFlow"),
    )


class MockFinancialProvider:
    """Fixed synthetic fixture for DEMO only; never impersonates real company data."""

    async def fundamentals(self, symbol: str) -> FundamentalAnalysis:
        if symbol != "DEMO":
            raise ValueError("Mock data exists only for DEMO")
        return parse_statement(
            symbol,
            {
                "symbol": "DEMO",
                "date": "2025-12-31",
                "observed_at": datetime(2026, 1, 15, tzinfo=timezone.utc),
                "source": "fixture://synthetic/demo/annual-2025",
                "synthetic": True,
                "revenue": "1000000",
                "netIncome": "100000",
                "totalDebt": "0",
                "operatingCashFlow": None,
            },
        )
