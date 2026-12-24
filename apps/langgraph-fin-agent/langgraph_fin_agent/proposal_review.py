"""Explicit local operator handoff; never imported by the research graph."""

import argparse
import getpass
import json
import os
from pathlib import Path

from .agents.contracts import CriticReview, StrategyDraft
from .schemas import Evidence
from .trading.models import Proposal, RiskLimits
from .trading.execution import ExecutionService
from .trading.ledger import Ledger
from .trading.mock import MockBroker


def stage_for_review(artifact, service):
    """Stage an operator-selected artifact for Phase 2 risk/human review, never approve.

    Artifact files are trusted local inputs, not signed attestations. The operator
    may also author proposals directly through Phase 2. This gate is defense in depth.
    """
    if artifact.get("status") != "accepted" or not artifact.get("reviews"):
        raise ValueError("Accepted critic review required")
    proposal = Proposal.model_validate(artifact["proposal"])
    last = artifact["reviews"][-1]
    review = CriticReview.model_validate(
        {key: last[key] for key in ("verdict", "issues", "citations")}
    )
    draft = StrategyDraft.model_validate(last["draft"])
    if review.verdict != "accept" or draft.model_dump() != {
        key: getattr(proposal, key) for key in StrategyDraft.model_fields
    }:
        raise ValueError("Proposal does not match reviewed draft")
    evidence = [Evidence.model_validate(e) for e in artifact["evidence"]]
    if not set(proposal.evidence) <= {e.id for e in evidence}:
        raise ValueError("Missing proposal evidence")
    if any(e.synthetic for e in evidence) and not isinstance(
        service.broker, MockBroker
    ):
        raise ValueError("Synthetic evidence can only be staged with the mock broker")
    return service.propose(proposal)


def main():
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(
        description="Stage a locally reviewed strategy artifact; never approve or execute"
    )
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--backend", choices=("mock", "alpaca"), default="mock")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument(
        "--limits",
        type=Path,
        help="Use the same operator RiskLimits JSON as the execution CLI",
    )
    parser.add_argument("--mock-db", type=Path, default=Path("data/mock-broker.sqlite"))
    args = parser.parse_args()
    load_dotenv()
    try:
        if args.artifact.stat().st_size > 5_000_000:
            raise ValueError("Artifact too large")
        artifact = json.loads(args.artifact.read_text(encoding="utf-8"))
        if args.backend == "mock":
            broker, limits = MockBroker(args.mock_db), RiskLimits()
        else:
            from .trading.alpaca import AlpacaPaperBroker

            broker = AlpacaPaperBroker(
                os.getenv("ALPACA_API_KEY", ""), os.getenv("ALPACA_SECRET_KEY", "")
            )
            limits = RiskLimits(
                allowed_symbols=frozenset(
                    s.strip()
                    for s in os.getenv("ALPACA_ALLOWED_SYMBOLS", "").split(",")
                    if s.strip()
                )
            )
        if args.limits:
            limits = RiskLimits.model_validate_json(
                args.limits.read_text(encoding="utf-8")
            )
        ledger = args.ledger or Path(f"data/paper-{args.backend}.sqlite")
        approvers = {
            s.strip()
            for s in os.getenv("AGENTTRADE_APPROVERS", getpass.getuser()).split(",")
            if s.strip()
        }
        result = stage_for_review(
            artifact, ExecutionService(Ledger(ledger), broker, limits, approvers)
        )
        print(json.dumps(result, indent=2))
        print(
            "Staged only. Use the paper-trading CLI for separate human approval and execution."
        )
    except Exception:
        parser.exit(
            1,
            "Proposal staging failed; review artifact, configuration and ledger. No automatic approval or execution.\n",
        )


if __name__ == "__main__":
    main()
