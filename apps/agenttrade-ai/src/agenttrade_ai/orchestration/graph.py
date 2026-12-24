"""Acyclic research graph; no execution tools or trading edges."""

import asyncio
from functools import partial

from langgraph.graph import END, START, StateGraph

from ..agents.fundamental import analyze
from ..agents.summary import summarize
from ..agents.supervisor import supervise
from ..config import Settings
from ..llm import SummaryModel, build_summary_model
from ..providers import FinancialProvider, MockFinancialProvider
from ..schemas import ResearchResult, UserRequest
from .state import ResearchState


def build_graph(provider: FinancialProvider, model: SummaryModel):
    """Compile fresh state without shared conversation/checkpoint history."""
    graph = StateGraph(ResearchState)
    graph.add_node("supervisor", supervise)
    graph.add_node("fundamental", partial(analyze, provider=provider))
    graph.add_node("summary", partial(summarize, model=model))
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        lambda state: state["route"],
        {"fundamental": "fundamental", "summary": "summary"},
    )
    graph.add_edge("fundamental", "summary")
    graph.add_edge("summary", END)
    return graph.compile()


async def run_research(
    request: UserRequest,
    settings: Settings | None = None,
    provider: FinancialProvider | None = None,
    model: SummaryModel | None = None,
) -> ResearchResult:
    """Validate input, bound total latency and return sanitized failure codes."""
    request = UserRequest.model_validate(request)
    settings = settings or Settings()
    try:
        graph = build_graph(
            provider or MockFinancialProvider(), model or build_summary_model(settings)
        )
        async with asyncio.timeout(settings.timeout_seconds):
            state = await graph.ainvoke({"request": request, "events": []}, {"recursion_limit": 5})
        return ResearchResult(
            request=request,
            status="complete",
            evidence=state.get("evidence"),
            summary=state["summary"],
            events=state["events"],
        )
    except TimeoutError:
        return ResearchResult(request=request, status="failed", error="timeout", events=["failed"])
    except Exception:
        # Never return provider exception strings: they may contain URLs with credentials.
        return ResearchResult(
            request=request, status="failed", error="provider_failure", events=["failed"]
        )
