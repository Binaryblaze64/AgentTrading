"""Local operator CLI. Human approval is interactive and never an agent tool."""

import argparse
import getpass
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

from .execution import ExecutionService
from .ledger import Ledger
from .mock import MockBroker
from .models import Proposal, RiskLimits, utcnow


def render(value):
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    if isinstance(value, list):
        value = [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item
            for item in value
        ]

    def readable(item):
        if isinstance(item, dict):
            result = {}
            for key, child in item.items():
                if key in ("payload", "outcome", "detail") and isinstance(child, str):
                    try:
                        child = json.loads(child)
                    except ValueError:
                        pass
                result[key] = readable(child)
            return result
        if isinstance(item, list):
            return [readable(child) for child in item]
        return item

    print(json.dumps(readable(value), indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(
        description="AgentTrade â€” SIMULATED trading only"
    )
    parser.add_argument("--backend", choices=["mock", "alpaca"], default="mock")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--mock-db", type=Path, default=Path("data/mock-broker.sqlite"))
    parser.add_argument(
        "--limits", type=Path, help="RiskLimits JSON; operator configuration"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    propose = commands.add_parser("propose")
    propose.add_argument("--symbol", default="DEMO")
    propose.add_argument("--decision", choices=["BUY", "SELL", "HOLD"], default="BUY")
    propose.add_argument("--quantity", type=int, required=True)
    propose.add_argument("--limit-price", required=True)
    propose.add_argument("--rationale", required=True)
    propose.add_argument("--evidence", action="append", default=[])
    for name in (
        "show",
        "approve",
        "reject",
        "execute",
        "reconcile",
        "cancel",
        "audit",
    ):
        commands.add_parser(name).add_argument("proposal_id")
    commands.add_parser("portfolio")
    commands.add_parser("orders")
    commands.add_parser("kill").add_argument("state", choices=["on", "off"])
    args = parser.parse_args()
    load_dotenv()
    actor = getpass.getuser()
    approvers = set(os.getenv("AGENTTRADE_APPROVERS", actor).split(","))
    if args.limits:
        limits = RiskLimits.model_validate_json(args.limits.read_text(encoding="utf-8"))
    else:
        allowed = (
            {"DEMO"}
            if args.backend == "mock"
            else {
                s.strip()
                for s in os.getenv("ALPACA_ALLOWED_SYMBOLS", "").split(",")
                if s.strip()
            }
        )
        limits = RiskLimits(allowed_symbols=frozenset(allowed))
    if args.backend == "mock":
        broker = MockBroker(args.mock_db)
    else:
        from .alpaca import AlpacaPaperBroker

        broker = AlpacaPaperBroker(
            os.getenv("ALPACA_API_KEY", ""), os.getenv("ALPACA_SECRET_KEY", "")
        )
    ledger = Ledger(args.ledger or Path(f"data/paper-{args.backend}.sqlite"))
    service = ExecutionService(ledger, broker, limits, approvers)
    if args.command == "propose":
        now = utcnow()
        p = Proposal(
            symbol=args.symbol,
            decision=args.decision,
            quantity=args.quantity,
            limit_price=args.limit_price,
            rationale=args.rationale,
            evidence=tuple(args.evidence),
            created_at=now,
            data_timestamp=now,
            expires_at=now + timedelta(minutes=10),
        )
        render(service.propose(p))
    elif args.command in ("approve", "reject"):
        row = ledger.get(args.proposal_id)
        print("SIMULATED proposal â€” review the immutable payload and risk audit:")
        render(row)
        render(ledger.history(args.proposal_id))
        if args.command == "approve":
            if not sys.stdin.isatty():
                parser.error("Human approval requires an interactive terminal")
            expected = "APPROVE " + args.proposal_id
            if (
                input(f"Type {expected} to approve this simulated proposal: ").strip()
                != expected
            ):
                parser.error("Approval not confirmed")
        render(
            service.decide(args.proposal_id, actor, approve=args.command == "approve")
        )
    elif args.command == "execute":
        render(service.execute(args.proposal_id, actor))
    elif args.command == "reconcile":
        render(service.reconcile(args.proposal_id))
    elif args.command == "cancel":
        render(service.cancel(args.proposal_id, actor))
    elif args.command == "show":
        render(ledger.get(args.proposal_id))
    elif args.command == "audit":
        render(ledger.history(args.proposal_id))
    elif args.command == "orders":
        render(broker.orders())
    elif args.command == "portfolio":
        render(broker.account())
    elif args.command == "kill":
        service.set_kill_switch(args.state == "on", actor)
        print("Paper execution kill switch:", args.state)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Canceled; no approval inferred.") from None
    except Exception:
        raise SystemExit(
            "Paper operation failed. Inspect the local audit/status; reconcile any uncertain submission."
        ) from None
