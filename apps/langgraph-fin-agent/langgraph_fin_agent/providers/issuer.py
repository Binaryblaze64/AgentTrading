"""Explicit public-issuer alternatives to restricted vendor datasets.

Sources are curated, dated disclosures, never mislabeled as current quotes or
normalized FMP statements. Additional issuers require verified source entries.
"""

import asyncio
from datetime import datetime, timezone

from .financial import ProviderError
from .web import WebReader

HDFC_RELEASE = "https://www.hdfc.bank.in/content/dam/hdfcbankpws/in/en/pdf/press-release/2026/q4-oct-dec/october/press-release-september-2026.pdf"
HDFC_SYMBOLS = {"HDB", "HDFCBANK.NS", "HDFCBANK.BO"}


class IssuerFallbackProvider:
    def __init__(self, primary, settings, reader=None):
        self.primary = primary
        self.reader = reader or WebReader(
            settings.model_copy(update={"max_bytes": 5_000_000})
        )
        self._lock = asyncio.Lock()
        self._cache = {}

    async def fetch(self, operation, symbol=None, params=None):
        try:
            return await self.primary.fetch(operation, symbol, params)
        except ProviderError as error:
            if error.code != "access_restricted" or symbol not in HDFC_SYMBOLS:
                raise
        if operation in ("quote-short", "market-capitalization"):
            profile = await self.primary.fetch("profile", symbol)
            return profile.model_copy(
                update={
                    "text": "FMP quote/market-cap endpoint access is restricted. These are profile snapshot values, not an executable or timestamp-verified live quote."
                }
            )
        if operation not in (
            "income-statement",
            "balance-sheet-statement",
            "cash-flow-statement",
            "ratios",
            "key-metrics",
        ):
            raise ProviderError("access_restricted")
        async with self._lock:
            if symbol not in self._cache:
                release = await self.reader.read(HDFC_RELEASE)
                self._cache[symbol] = release.model_copy(
                    update={
                        "kind": "issuer-financial-release",
                        "published_at": datetime(2026, 10, 17, tzinfo=timezone.utc),
                        "text": "PUBLIC ISSUER FALLBACK: FMP access is restricted. HDFC Bank earnings release for the quarter/half-year ended 2026-09-30, published 2026-10-17. This is a dated disclosure, not a current quote, normalized vendor statement or full ratio dataset. Preserve INR units, standalone/consolidated scope and period; do not confuse Indian shares with USD ADRs. Missing metrics remain unavailable.\n\n"
                        + (release.text or ""),
                        "records": [
                            {
                                "symbol": symbol,
                                "company": "HDFC Bank Limited",
                                "reporting_period_end": "2026-09-30",
                                "currency": "INR",
                                "vendor_access": "restricted",
                                "alternative": "official_issuer_release",
                            }
                        ],
                    }
                )
            return self._cache[symbol]
