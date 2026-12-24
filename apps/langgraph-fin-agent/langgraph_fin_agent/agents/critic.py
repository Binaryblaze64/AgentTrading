"""Model critique plus independent structural/freshness gates. Never risk approval."""

from .common import structured
from .contracts import CriticReview
from .strategy import context
from ..trading.models import utcnow

FUNDAMENTALS = {
    "profile",
    "ratios",
    "key-metrics",
    "market-capitalization",
    "income-statement",
    "balance-sheet-statement",
    "cash-flow-statement",
}


def evidence_issues(state, draft, settings):
    issues = []
    if draft.symbol != state["scope"].symbol:
        issues.append("symbol_mismatch")
    if state["errors"]:
        issues.append("research_errors")
    cited = [
        state["evidence"][key] for key in draft.evidence if key in state["evidence"]
    ]
    if len(set(draft.evidence)) != len(draft.evidence) or len(cited) != len(
        draft.evidence
    ):
        issues.append("unsupported_citation")
    if not any(
        e.kind in FUNDAMENTALS
        and any(r.get("symbol") == draft.symbol for r in e.records)
        for e in cited
    ):
        issues.append("missing_symbol_fundamentals")
    for name, kind in (("technical", "technical-indicators"), ("news", "news")):
        analysis = state["analyses"].get(name)
        if not analysis or not any(
            e.kind == kind
            and any(
                r.get("symbol") == draft.symbol
                if name == "technical"
                else draft.symbol in r.get("symbols", ())
                for r in e.records
            )
            for e in cited
        ):
            issues.append(f"missing_{name}")
        elif analysis["stale"]:
            issues.append(f"stale_{name}")
    for evidence in cited:
        if (evidence.retrieved_at - utcnow()).total_seconds() > 2:
            issues.append("future_retrieval")
        age = (state["as_of"] - evidence.retrieved_at).total_seconds()
        if age > settings.max_research_age:
            issues.append("stale_retrieval")
        if evidence.published_at and evidence.published_at > state["as_of"]:
            issues.append("future_evidence")
        if evidence.kind == "news" and evidence.records[0].get("stale"):
            issues.append("stale_cited_news")
        if evidence.kind == "technical-indicators" and (
            evidence.published_at is None
            or (state["as_of"] - evidence.published_at).total_seconds()
            > settings.max_bar_age
        ):
            issues.append("stale_cited_technical")
    return sorted(set(issues))


async def review(state, model):
    result = await structured(
        model,
        CriticReview,
        "Independently critique the proposed draft against evidence. Check unsupported claims, "
        "contradictory evidence, missing information, stale data and weak reasoning. "
        "Cite only supplied evidence IDs. Accept only when no issues remain; revise for fixable issues; "
        "reject unsupported proposals. You cannot waive deterministic validation, risk or human approval.",
        context(state),
    )
    if not set(result.citations) <= set(state["evidence"]):
        raise ValueError("Unsupported critic citation")
    return result
