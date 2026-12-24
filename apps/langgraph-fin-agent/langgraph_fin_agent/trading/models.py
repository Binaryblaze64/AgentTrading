"""Immutable paper-trading contracts using decimal money and UTC timestamps."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Money = Annotated[Decimal, Field(allow_inf_nan=False)]
Positive = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
Nonnegative = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
Symbol = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9.\-]{0,14}$")]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Contract(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, revalidate_instances="always"
    )


class Proposal(Contract):
    id: str = Field(default_factory=lambda: str(uuid4()))
    version: Literal[1] = 1
    symbol: Symbol
    decision: Literal["BUY", "SELL", "HOLD"]
    quantity: int = Field(ge=0, strict=True)
    limit_price: Positive
    created_at: AwareDatetime = Field(default_factory=utcnow)
    expires_at: AwareDatetime
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence: tuple[str, ...] = ()
    rationale: str = Field(min_length=1, max_length=4000)
    fundamental_summary: str = "Unavailable"
    technical_summary: str = "Unavailable"
    sentiment_summary: str = "Unavailable"
    risks: tuple[str, ...] = ()
    horizon: str = "Unspecified"
    data_timestamp: AwareDatetime

    @model_validator(mode="after")
    def valid(self):
        if self.expires_at <= self.created_at:
            raise ValueError("Expiry must follow creation")
        if self.limit_price.as_tuple().exponent < -2:
            raise ValueError("Whole-cent limit prices required")
        if self.decision == "HOLD" and self.quantity != 0:
            raise ValueError("HOLD quantity must be zero")
        if self.decision != "HOLD" and self.quantity == 0:
            raise ValueError("Trade quantity must be positive")
        return self


class Position(Contract):
    symbol: Symbol
    quantity: Nonnegative
    market_value: Nonnegative
    cost_basis: Nonnegative


class Quote(Contract):
    symbol: Symbol
    bid: Positive
    ask: Positive
    timestamp: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.bid > self.ask:
            raise ValueError("Crossed quote")
        return self


class Order(Contract):
    id: str
    client_order_id: str
    symbol: Symbol
    side: Literal["BUY", "SELL"]
    quantity: Positive
    limit_price: Positive | None
    filled_quantity: Nonnegative = Decimal(0)
    filled_price: Positive | None = None
    status: Literal[
        "accepted", "partially_filled", "filled", "canceled", "rejected", "unknown"
    ]

    @model_validator(mode="after")
    def fills(self):
        if self.filled_quantity > self.quantity:
            raise ValueError("Overfilled order")
        if self.filled_quantity > 0 and self.filled_price is None:
            raise ValueError("Missing fill price")
        if self.status == "filled" and self.filled_quantity != self.quantity:
            raise ValueError("Incomplete filled order")
        return self


class Snapshot(Contract):
    account_id: str
    captured_at: AwareDatetime
    cash: Nonnegative
    buying_power: Nonnegative
    equity: Positive
    daily_pnl: Money
    positions: tuple[Position, ...] = ()
    open_orders: tuple[Order, ...] = ()
    daily_orders: int = Field(default=0, ge=0)
    market_open: bool
    eligible_asset: bool
    account_blocked: bool = False
    quote: Quote


class RiskLimits(Contract):
    allowed_symbols: frozenset[str] = frozenset({"DEMO"})
    max_order_value: Positive = Decimal("1000")
    max_position_value: Positive = Decimal("2000")
    max_exposure_fraction: Positive = Field(default=Decimal("0.8"), le=1)
    max_concentration: Positive = Field(default=Decimal("0.25"), le=1)
    max_positions: int = Field(default=5, ge=1)
    max_daily_loss: Positive = Decimal("500")
    max_daily_orders: int = Field(default=10, ge=1)
    max_quote_age: int = Field(default=60, ge=1)
    max_snapshot_age: int = Field(default=15, ge=1)
    max_price_deviation: Nonnegative = Field(default=Decimal("0.05"), le=1)
    fee_reserve: Nonnegative = Decimal("1")
    approval_seconds: int = Field(default=300, ge=1, le=3600)


class RiskAssessment(Contract):
    approved: bool
    reasons: tuple[str, ...]
    checked_at: AwareDatetime
    estimated_value: Nonnegative
