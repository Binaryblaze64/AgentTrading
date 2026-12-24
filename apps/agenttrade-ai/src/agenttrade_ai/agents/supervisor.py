"""Bounded routing based on validated explicit task intent."""

from ..orchestration.state import ResearchState


def supervise(state: ResearchState) -> dict:
    route = "fundamental" if state["request"].task == "fundamentals" else "summary"
    return {"route": route, "events": [f"supervisor:{route}"]}
