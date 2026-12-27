"""Strict memory contracts; historical observations are not current authorization."""

from typing import Literal
from pydantic import AwareDatetime, Field, model_validator
from ..schemas import Evidence, ResearchSummary, ResearchError
from ..trading.models import (
    Contract,
    Money,
    Nonnegative,
    Positive,
    Position,
    Proposal,
    Symbol,
)


class MemoryScope(Contract):
    owner: str = Field(min_length=1, max_length=100, pattern=r"^[\w@. -]+$")
    account: str = Field(min_length=1, max_length=100, pattern=r"^[\w@. -]+$")


class Episode(Contract):
    run_id: str = Field(min_length=1, max_length=128)
    query: str = Field(max_length=6000)
    as_of: AwareDatetime
    symbol: Symbol | None = None
    status: Literal["complete", "incomplete", "failed"]
    evidence: tuple[Evidence, ...] = ()
    summary: ResearchSummary | None = None
    proposal: Proposal | None = None
    analyses: dict = Field(default_factory=dict)
    reviews: tuple[dict, ...] = ()
    errors: tuple[ResearchError, ...] = ()


class PortfolioSnapshot(Contract):
    id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(min_length=1, max_length=128)
    backend: Literal["mock", "alpaca-paper"]
    started_at: AwareDatetime
    captured_at: AwareDatetime
    cash: Nonnegative
    buying_power: Nonnegative
    equity: Positive
    positions: tuple[Position, ...] = Field(max_length=1000)
    realized_pnl: Money | None = None
    unrealized_pnl: Money | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.captured_at < self.started_at or len(
            {p.symbol for p in self.positions}
        ) != len(self.positions):
            raise ValueError("Invalid portfolio observation")
        return self


class ReflectionDraft(Contract):
    summary: str = Field(min_length=1, max_length=2000)
    observations: tuple[str, ...] = Field(min_length=1, max_length=8)
    mistakes: tuple[str, ...] = Field(max_length=8)
    lessons: tuple[str, ...] = Field(max_length=8)
    uncertainties: tuple[str, ...] = Field(min_length=1, max_length=8)
    references: tuple[str, ...] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def bounded(self):
        if any(
            not x.strip() or len(x) > 1000
            for x in self.observations
            + self.mistakes
            + self.lessons
            + self.uncertainties
        ):
            raise ValueError("Invalid reflection text")
        if len(set(self.references)) != len(self.references):
            raise ValueError("Duplicate reflection references")
        return self
