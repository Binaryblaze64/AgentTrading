"""Validated request, evidence and output contracts."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Symbol = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9.\-]{0,9}$")]
Money = Annotated[Decimal, Field(allow_inf_nan=False)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UserRequest(Contract):
    query: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    symbol: Symbol
    task: Literal["fundamentals", "overview"] = "fundamentals"
    intent: Literal["research"] = "research"


class FundamentalAnalysis(Contract):
    symbol: Symbol
    period_end: date
    observed_at: AwareDatetime
    source: str = Field(min_length=1)
    synthetic: bool
    revenue: Money | None = None
    net_income: Money | None = None
    total_debt: Money | None = None
    operating_cash_flow: Money | None = None


class ResearchSummary(Contract):
    text: str = Field(min_length=1, max_length=6000)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class ResearchResult(Contract):
    run_id: str = Field(default_factory=lambda: str(uuid4()))
    request: UserRequest
    status: Literal["complete", "failed"]
    evidence: FundamentalAnalysis | None = None
    summary: ResearchSummary | None = None
    events: list[str]
    error: Literal["provider_failure", "timeout"] | None = None
