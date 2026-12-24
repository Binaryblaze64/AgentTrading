"""JSON research CLI, defaulting to synthetic offline mode."""

import argparse
import asyncio

from .orchestration.graph import run_research
from .schemas import UserRequest


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentTrade AI — synthetic research only")
    parser.add_argument("query", nargs="?", default="Summarize the demo financial statements")
    parser.add_argument("--symbol", default="DEMO")
    parser.add_argument("--task", choices=["fundamentals", "overview"], default="fundamentals")
    args = parser.parse_args()
    try:
        request = UserRequest(query=args.query, symbol=args.symbol, task=args.task)
    except ValueError:
        parser.error("Invalid request; use a nonempty query and uppercase symbol")
    result = asyncio.run(run_research(request))
    print(result.model_dump_json(indent=2))
    if result.status == "failed":
        raise SystemExit(1)
