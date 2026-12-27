"""Conversation history persists; evidence, errors and budgets reset each turn."""

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from .schemas import Evidence, ResearchError, ResearchSummary
from .agents.contracts import AnalysisScope
from .trading.models import Proposal
from datetime import datetime
from .rag.models import RetrievalFilters


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    next: str
    query: str
    run_id: str
    deadline: float
    steps: int
    evidence: dict[str, Evidence]
    errors: list[ResearchError]
    summary: ResearchSummary | None
    status: Literal["running", "complete", "incomplete", "failed"]
    events: list[str]
    scope: AnalysisScope | None
    as_of: datetime
    selected_tasks: tuple[str, ...]
    analyses: dict
    draft: dict | None
    reviews: list[dict]
    revisions: int
    proposal: Proposal | None
    proposal_status: Literal["not_requested", "draft", "accepted", "rejected"]
    retrieval_filters: RetrievalFilters
    deadline_at: datetime
    memory_episode: str | None
    run_settings: dict
