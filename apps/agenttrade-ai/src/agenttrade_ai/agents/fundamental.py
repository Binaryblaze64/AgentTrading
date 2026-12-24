"""Retrieve raw evidence without model-generated financial values."""

from ..orchestration.state import ResearchState
from ..providers import FinancialProvider
from ..schemas import FundamentalAnalysis


async def analyze(state: ResearchState, provider: FinancialProvider) -> dict:
    evidence = FundamentalAnalysis.model_validate(
        await provider.fundamentals(state["request"].symbol)
    )
    if evidence.symbol != state["request"].symbol:
        raise ValueError("Provider symbol mismatch")
    return {"evidence": evidence, "events": ["fundamental:complete"]}
