"""Strict contracts for specialist data, interpretations and review artifacts."""

from typing import Literal

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from ..trading.models import Contract, Positive, Nonnegative, Symbol


class AnalysisScope(Contract):
    symbol: Symbol


class Bar(Contract):
    timestamp: AwareDatetime  # End of completed daily bar, never its opening time.
    open: Positive
    high: Positive
    low: Positive
    close: Positive
    volume: Nonnegative

    @model_validator(mode="after")
    def prices(self):
        if (
            not self.low
            <= min(self.open, self.close)
            <= max(self.open, self.close)
            <= self.high
        ):
            raise ValueError("Invalid OHLC range")
        return self


class Article(Contract):
    id: str = Field(min_length=1, max_length=100)
    symbols: tuple[Symbol, ...]
    headline: str = Field(min_length=1, max_length=2000)
    summary: str = Field(default="", max_length=10000)
    url: HttpUrl
    published_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.updated_at < self.published_at:
            raise ValueError("Update predates publication")
        return self


class TechnicalInterpretation(Contract):
    summary: str = Field(min_length=1, max_length=2000)
    citations: tuple[str, ...] = Field(min_length=1, max_length=10)
    risks: tuple[str, ...] = Field(max_length=10)


class ArticleSentiment(Contract):
    evidence_id: str
    sentiment: Literal["positive", "negative", "neutral", "mixed", "uncertain"]
    catalyst: str = Field(max_length=1000)
    risk: str = Field(max_length=1000)


class NewsInterpretation(Contract):
    summary: str = Field(min_length=1, max_length=2000)
    articles: tuple[ArticleSentiment, ...] = Field(min_length=1, max_length=20)


class StrategyDraft(Contract):
    symbol: Symbol
    decision: Literal["BUY", "SELL", "HOLD"]
    quantity: int = Field(ge=0, le=1000000, strict=True)
    limit_price: Positive
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence: tuple[str, ...] = Field(min_length=1, max_length=50)
    rationale: str = Field(min_length=1, max_length=4000)
    fundamental_summary: str = Field(min_length=1, max_length=2000)
    technical_summary: str = Field(min_length=1, max_length=2000)
    sentiment_summary: str = Field(min_length=1, max_length=2000)
    risks: tuple[str, ...] = Field(min_length=1, max_length=20)
    horizon: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def order_shape(self):
        if self.limit_price.as_tuple().exponent < -2:
            raise ValueError("Whole-cent prices required")
        if (self.decision == "HOLD") != (self.quantity == 0):
            raise ValueError("Invalid decision quantity")
        return self


class CriticReview(Contract):
    verdict: Literal["accept", "revise", "reject"]
    issues: tuple[str, ...] = Field(max_length=15)
    citations: tuple[str, ...] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def consistency(self):
        if (self.verdict == "accept") == bool(self.issues):
            raise ValueError("Accept requires no issues; revise/reject requires issues")
        return self
