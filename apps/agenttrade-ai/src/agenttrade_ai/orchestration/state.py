"""Each node owns separate typed result fields; events append in execution order."""

import operator
from typing import Annotated, Literal, TypedDict

from ..schemas import FundamentalAnalysis, ResearchSummary, UserRequest


class ResearchState(TypedDict, total=False):
    request: UserRequest
    route: Literal["fundamental", "summary"]
    evidence: FundamentalAnalysis
    summary: ResearchSummary
    events: Annotated[list[str], operator.add]
