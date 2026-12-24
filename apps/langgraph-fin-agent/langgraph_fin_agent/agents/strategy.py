"""Generate a draft only. Runtime owns IDs, timestamps and revision counts."""

from .common import structured
from .contracts import StrategyDraft


def context(state):
    return {
        "query": state["query"],
        "symbol": state["scope"].symbol,
        "as_of": state["as_of"].isoformat(),
        "evidence": [e.model_dump(mode="json") for e in state["evidence"].values()],
        "analyses": state["analyses"],
        "previous_draft": state.get("draft"),
        "reviews": state["reviews"],
    }


async def generate(state, model):
    return await structured(
        model,
        StrategyDraft,
        "Propose BUY, SELL or HOLD for the requested symbol using the supplied current-turn evidence. "
        "Cite supporting evidence IDs for fundamentals, technical analysis and news. "
        "Distinguish uncertainty, conflicting evidence, missing information and synthetic fixtures. "
        "Use a whole-share quantity and whole-cent limit price; HOLD has quantity zero. "
        "Address prior critic issues without inventing facts. Include risks and horizon. "
        "This is a proposal, not approval; the separate deterministic risk engine and human decide execution.",
        context(state),
    )
