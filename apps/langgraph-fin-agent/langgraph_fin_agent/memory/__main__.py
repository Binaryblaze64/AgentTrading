"""Local operator memory/history commands; never approve, execute or alter policy."""

import argparse
import asyncio
import getpass
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from .models import MemoryScope
from .observations import capture_portfolio, observe_outcome, portfolio_change
from .reflection import reflect
from .repository import MemoryRepository


def main():
    parser = argparse.ArgumentParser(
        description="Scoped memory, advisory reflections and captured portfolio history"
    )
    parser.add_argument("--directory", type=Path, default=Path("data/memory"))
    parser.add_argument("--owner", default=getpass.getuser())
    parser.add_argument(
        "--account",
        required=True,
        help="Stable local scope label, bound to one broker account on first observation",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("episodes")
    show = sub.add_parser("show")
    show.add_argument("kind", choices=("episode", "outcome", "portfolio", "reflection"))
    show.add_argument("id")
    observe = sub.add_parser("observe")
    observe.add_argument("episode_id")
    observe.add_argument("--ledger", type=Path, required=True)
    observe.add_argument("--backend", choices=("mock", "alpaca-paper"), default="mock")
    capture = sub.add_parser("capture")
    capture.add_argument("--backend", choices=("mock", "alpaca-paper"), default="mock")
    capture.add_argument(
        "--mock-db", type=Path, default=Path("data/mock-broker.sqlite")
    )
    capture.add_argument("--observation-id")
    sub.add_parser("portfolio")
    review = sub.add_parser("reflect")
    review.add_argument("episode_id")
    review.add_argument("--model", choices=("mock", "openai"), default="mock")
    review.add_argument("--attempts", type=int, choices=range(1, 4), default=2)
    args = parser.parse_args()
    load_dotenv()
    try:
        repo = MemoryRepository(
            args.directory, MemoryScope(owner=args.owner, account=args.account)
        )
        if args.command == "episodes":
            result = repo.list("episode")
        elif args.command == "show":
            result = repo.get(args.kind, args.id)
        elif args.command == "observe":
            result = observe_outcome(repo, args.episode_id, args.ledger, args.backend)
        elif args.command == "capture":
            if args.backend == "mock":
                from ..trading.mock import MockBroker

                broker = MockBroker(args.mock_db)
            else:
                from ..trading.alpaca import AlpacaPaperBroker

                broker = AlpacaPaperBroker(
                    os.getenv("ALPACA_API_KEY", ""), os.getenv("ALPACA_SECRET_KEY", "")
                )
            result = capture_portfolio(repo, broker, args.backend, args.observation_id)
        elif args.command == "portfolio":
            snapshots = repo.list("portfolio")
            result = {
                "snapshots": snapshots,
                "latest_change": portfolio_change(snapshots[1], snapshots[0])
                if len(snapshots) > 1
                else None,
            }
        else:
            from ..graph import create_model
            from ..config import Settings

            result = asyncio.run(
                reflect(
                    repo,
                    args.episode_id,
                    create_model(Settings(llm_provider=args.model)),
                    attempts=args.attempts,
                )
            )
        print(json.dumps(result, indent=2))
    except Exception:
        parser.exit(
            1,
            "Memory operation failed. Check scope, record IDs, account binding and local configuration. Trading permissions were not changed.\n",
        )


if __name__ == "__main__":
    main()
