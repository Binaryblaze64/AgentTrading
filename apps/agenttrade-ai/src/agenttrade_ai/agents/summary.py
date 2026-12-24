"""Summarize evidence or explain the supported research scope."""

from ..llm import SummaryModel
from ..orchestration.state import ResearchState
from ..schemas import ResearchSummary


async def summarize(state: ResearchState, model: SummaryModel) -> dict:
    if "evidence" not in state:
        result = ResearchSummary(
            text="Phase 1 supports fundamental research on DEMO "
            "synthetic data. Select task=fundamentals to retrieve it."
        )
    else:
        result = ResearchSummary.model_validate(
            await model.summarize(state["request"], state["evidence"])
        )
    return {"summary": result, "events": ["summary:complete"]}
