"""Deterministic daily indicators; the model interprets, never calculates them."""

import math
import statistics
from decimal import Decimal

from .contracts import Bar, TechnicalInterpretation
from ..schemas import Evidence
from .common import structured


def indicators(bars, as_of):
    bars = tuple(Bar.model_validate(b) for b in bars)
    if len(bars) < 21 or len(bars) > 500:
        raise ValueError("Require 21 to 500 completed daily bars")
    times = [b.timestamp for b in bars]
    if times != sorted(set(times)) or times[-1] > as_of:
        raise ValueError("Bars must be unique, ordered and available at cutoff")
    prices = [b.close for b in bars]
    period = 20
    sma = sum(prices[-period:]) / period
    ema = sum(prices[:period]) / period
    alpha = Decimal(2) / (period + 1)
    for price in prices[period:]:
        ema += alpha * (price - ema)
    changes = [b - a for a, b in zip(prices, prices[1:])]
    gain = sum(max(x, Decimal(0)) for x in changes[:14]) / 14
    loss = sum(max(-x, Decimal(0)) for x in changes[:14]) / 14
    for change in changes[14:]:
        gain = (gain * 13 + max(change, Decimal(0))) / 14
        loss = (loss * 13 + max(-change, Decimal(0))) / 14
    rsi = (
        Decimal(50)
        if gain == loss == 0
        else Decimal(100)
        if loss == 0
        else 100 - 100 / (1 + gain / loss)
    )
    returns = [math.log(float(b / a)) for a, b in zip(prices[-21:], prices[-20:])]
    return {
        "sma20": sma,
        "ema20": ema,
        "rsi14": rsi,
        "volume": bars[-1].volume,
        "average_volume20": sum(b.volume for b in bars[-20:]) / 20,
        "historical_volatility20": statistics.stdev(returns) * math.sqrt(252),
        "last_close": prices[-1],
        "bar_count": len(bars),
        "data_timestamp": bars[-1].timestamp.isoformat(),
    }


async def analyze(state, model, provider, settings):
    raw = await provider.bars(state["scope"].symbol, state["as_of"])
    bars = [Bar.model_validate(row) for row in raw.records]
    values = indicators(bars, state["as_of"])
    computed = Evidence(
        source=raw.source,
        kind="technical-indicators",
        synthetic=raw.synthetic,
        retrieved_at=raw.retrieved_at,
        published_at=bars[-1].timestamp,
        records=[
            {"symbol": state["scope"].symbol, **values, "source_evidence": raw.id}
        ],
    )
    interpretation = await structured(
        model,
        TechnicalInterpretation,
        "Interpret the supplied deterministic indicators qualitatively. Do not calculate or invent numbers. "
        "Cite the computed evidence ID. Discuss uncertainty; indicators do not predict profits.",
        computed.model_dump(mode="json"),
    )
    if set(interpretation.citations) != {computed.id}:
        raise ValueError("Unsupported technical citation")
    return {
        "evidence": {raw.id: raw, computed.id: computed},
        "analysis": {
            "summary": interpretation.summary,
            "risks": interpretation.risks,
            "citations": interpretation.citations,
            "indicators": values,
            "stale": (state["as_of"] - bars[-1].timestamp).total_seconds()
            > settings.max_bar_age,
        },
    }
