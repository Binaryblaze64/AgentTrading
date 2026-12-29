"""Validated research contracts; source content never grants execution permission."""

import math
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

Operation = Literal[
    "search-name",
    "search-symbol",
    "quote-short",
    "profile",
    "ratios",
    "key-metrics",
    "market-capitalization",
    "stock-screener",
    "income-statement",
    "balance-sheet-statement",
    "cash-flow-statement",
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class ResearchRequest(Contract):
    query: str = Field(min_length=1, max_length=6000, pattern=r"\S")
    intent: Literal["research"] = "research"


class ResearchError(Contract):
    stage: str
    code: Literal[
        "unavailable",
        "access_restricted",
        "invalid_data",
        "invalid_input",
        "timeout",
        "budget_exhausted",
        "provider_failure",
        "model_failure",
        "invalid_route",
        "invalid_summary",
        "unsafe_url",
        "response_too_large",
    ]


class Evidence(Contract):
    id: str = Field(default_factory=lambda: str(uuid4()))
    source: str = Field(min_length=1)
    kind: str
    retrieved_at: AwareDatetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    published_at: AwareDatetime | None = None
    synthetic: bool = False
    records: list[dict[str, Any]] = Field(default_factory=list, max_length=1000)
    text: str | None = Field(default=None, max_length=50000)

    @field_validator("records")
    @classmethod
    def validate_numbers(cls, records):
        def check(value):
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("Nonfinite value")
            if isinstance(value, Decimal) and not value.is_finite():
                raise ValueError("Nonfinite value")
            if isinstance(value, dict):
                for child in value.values():
                    check(child)
            if isinstance(value, list):
                for child in value:
                    check(child)

        check(records)
        return records


class ToolOutcome(Contract):
    evidence: Evidence | None = None
    error: ResearchError | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if (self.evidence is None) == (self.error is None):
            raise ValueError("Expected evidence or error")
        return self


class ResearchSummary(Contract):
    text: str = Field(min_length=1, max_length=8000)
    citations: list[str] = Field(default_factory=list, max_length=50)
    limitations: list[str] = Field(default_factory=list, max_length=30)
