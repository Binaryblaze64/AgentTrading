import argparse
import asyncio
import sys
import json
from typing import Any

from langchain_core.messages import HumanMessage
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

from .graph import build_app
from .config import Settings
from .providers.web import MockWebReader
from dotenv import load_dotenv


def init_telemetry():
    """Load legacy tracing only for explicitly selected telemetry/evaluation."""
    from relari_otel import Relari

    Relari.init(project_name="langgraph-fin-agent", batch=False)
    return Relari


def configured_app(mock=False, rag_index=None, rag_embedding=None):
    """Explicit demo mode makes both model and data access offline."""
    load_dotenv()
    settings = Settings.from_env()
    if mock:
        settings = settings.model_copy(
            update={
                "llm_provider": "mock",
                "financial_provider": "mock",
                "rag_embedding": "mock",
            }
        )
    if rag_index:
        settings = settings.model_copy(update={"rag_index": str(rag_index)})
    if rag_embedding:
        settings = settings.model_copy(update={"rag_embedding": rag_embedding})
    return build_app(settings=settings, web_reader=MockWebReader() if mock else None)


async def execute_query(app, query, config, symbol=None, retrieval_filters=None):
    """Render observable research output and safe error codes, never worker reasoning."""
    scope = {"analysis_scope": {"symbol": symbol}} if symbol is not None else {}
    if retrieval_filters is not None:
        scope["retrieval_filters"] = retrieval_filters
    result = await app.ainvoke(
        {"messages": [HumanMessage(content=query, additional_kwargs=scope)]}, config
    )
    print(result["messages"][-1].content)
    print("Status:", result["status"])
    if result.get("proposal_status") != "not_requested":
        print("Proposal review:", result["proposal_status"])
        if result.get("proposal"):
            print(result["proposal"].model_dump_json(indent=2))
            print(
                "Uncalibrated proposal only; separate risk checks and human approval required."
            )
    for error in result["errors"]:
        print(f"{error.stage}: {error.code}")
    return result


async def main_interactive(telemetry=False, mock=False):
    """Start an interactive session with the Finance Assistant."""
    print("Welcome to the Financial Assistant powered by LangGraph agents!")
    print("You can ask questions about stocks, companies, and financial data.")
    print(
        "Synthetic offline fixtures; no LLM inference."
        if mock
        else "Research only: financial data retrieval and public webpage reading."
    )
    print("Type 'exit' to end the session.")

    relari = init_telemetry() if telemetry else None
    app = configured_app(mock)
    config = {"configurable": {"thread_id": str(uuid4())}}
    while True:
        query = input("\nYour question: ").strip()
        if query.lower() == "exit":
            print("Thank you for using the Finance Assistant. Goodbye!")
            break
        with (
            relari.start_new_sample(scenario_id="interactive-query")
            if relari
            else nullcontext()
        ):
            result = await execute_query(app, query, config)
            if relari:
                relari.set_output(result["messages"][-1].content)
        print("=" * 80)


async def main_eval():
    from relari_otel.specifications import Specifications

    Relari = init_telemetry()
    app = build_app()

    async def runnable(data: Any):
        config = {"configurable": {"thread_id": str(uuid4())}}
        result = await execute_query(app, data, config)
        return result["messages"][-1].content

    specs = Specifications.load(
        str(Path(__file__).resolve().parents[1] / "specifications.json")
    )
    await Relari.eval_runner(specs=specs, runnable=runnable)


def main():
    parser = argparse.ArgumentParser(
        description="Financial Assistant powered by LangGraph agents"
    )
    parser.add_argument(
        "--interactive", "-i", action="store_true", help="Run in interactive mode"
    )
    parser.add_argument("--eval", "-e", action="store_true", help="Run evaluation mode")

    parser.add_argument(
        "--telemetry", action="store_true", help="Enable optional Relari tracing"
    )
    parser.add_argument("--query", help="Run one research question")
    parser.add_argument("--rag-index", type=Path, help="Existing local document corpus")
    parser.add_argument(
        "--rag-embedding",
        choices=("mock", "openai"),
        help="Must match the corpus embedding identity",
    )
    parser.add_argument(
        "--retrieval-filters", type=Path, help="Caller-owned RetrievalFilters JSON"
    )
    parser.add_argument(
        "--symbol", help="Explicit symbol scope for technical/news/strategy analysis"
    )
    parser.add_argument(
        "--proposal-out",
        type=Path,
        help="Save review/evidence artifact to a NEW file; does not stage or execute",
    )
    parser.add_argument(
        "--mock", action="store_true", help="Synthetic offline demonstration"
    )
    args = parser.parse_args()
    retrieval_filters = None
    if (
        args.rag_index or args.rag_embedding or args.retrieval_filters
    ) and args.query is None:
        parser.error("Document retrieval options require --query")
    if args.mock and args.rag_embedding == "openai":
        parser.error("--mock cannot enable external embeddings")
    if args.retrieval_filters:
        from .rag.models import RetrievalFilters

        try:
            if args.retrieval_filters.stat().st_size > 100000:
                raise ValueError()
            retrieval_filters = RetrievalFilters.model_validate_json(
                args.retrieval_filters.read_text(encoding="utf-8")
            ).model_dump(mode="json")
        except (ValueError, OSError):
            parser.error("Invalid retrieval filters file")

    if (args.symbol or args.proposal_out) and args.query is None:
        parser.error("--symbol and --proposal-out require --query")
    if args.symbol:
        from .agents.contracts import AnalysisScope

        try:
            AnalysisScope(symbol=args.symbol)
        except ValueError:
            parser.error("Invalid symbol")

    if args.mock and args.telemetry:
        parser.error("--mock cannot enable external telemetry")
    if args.telemetry and not args.interactive:
        parser.error(
            "--telemetry is an interactive-mode flag; --eval manages its own tracing"
        )
    if sum([args.interactive, args.eval, args.query is not None]) > 1:
        print("Error: Choose only one of interactive, eval or query")
        sys.exit(1)
    elif args.interactive:
        asyncio.run(main_interactive(args.telemetry, args.mock))
    elif args.eval:
        if args.mock:
            parser.error(
                "--mock is for interactive/query; use regression tests for offline evaluation"
            )
        asyncio.run(main_eval())
    elif args.query is not None:
        result = asyncio.run(
            execute_query(
                configured_app(args.mock, args.rag_index, args.rag_embedding),
                args.query,
                {"configurable": {"thread_id": str(uuid4())}},
                symbol=args.symbol,
                retrieval_filters=retrieval_filters,
            )
        )
        if args.proposal_out:
            artifact = {
                "status": result["proposal_status"],
                "proposal": result["proposal"].model_dump(mode="json")
                if result["proposal"]
                else None,
                "reviews": result["reviews"],
                "analyses": result["analyses"],
                "evidence": [
                    e.model_dump(mode="json") for e in result["evidence"].values()
                ],
                "limitations": [
                    "Not risk or human approval",
                    "Confidence is uncalibrated",
                    "Model interpretations may be incorrect",
                ],
            }
            with args.proposal_out.open("x", encoding="utf-8") as output:
                json.dump(artifact, output, indent=2, default=str)
        if result["status"] != "complete":
            raise SystemExit(1)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
