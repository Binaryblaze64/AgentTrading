"""Loopback-only launcher; remote production deployment is outside Phase 6."""

import argparse
import os
import secrets
from pathlib import Path

from ..config import Settings
from .contracts import Principal, WebSettings


def main():
    import uvicorn
    from .app import create_app

    parser = argparse.ArgumentParser(description="AgentTrade authenticated local API")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--env-file",
        type=Path,
        help="Explicit local dotenv file; existing process variables take precedence",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--demo",
        action="store_true",
        help="Start a local mock-only workspace with a temporary login token",
    )
    mode.add_argument(
        "--nvidia",
        "--kimi",
        dest="kimi",
        action="store_true",
        help="Use NVIDIA Nemotron with mock market data/broker and a temporary login token",
    )
    mode.add_argument(
        "--paper",
        action="store_true",
        help="NVIDIA reasoning, FMP/Alpaca data and Alpaca paper broker with temporary UI login",
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.env_file:
        if not args.env_file.is_file():
            parser.error("--env-file must name an existing local file")
        from dotenv import load_dotenv

        load_dotenv(args.env_file, override=False)
    demo_token = None
    if (args.kimi or args.paper) and not os.getenv("NVIDIA_API_KEY", "").strip():
        parser.error(
            "Set NVIDIA_API_KEY in the environment or --env-file before starting --kimi/--paper"
        )
    if args.paper:
        required = ("FMP_API_KEY", "ALPACA_API_KEY", "ALPACA_SECRET_KEY")
        if any(not os.getenv(name, "").strip() for name in required):
            parser.error(
                "--paper requires FMP_API_KEY, ALPACA_API_KEY and ALPACA_SECRET_KEY"
            )
        if os.getenv("ALPACA_PAPER", "true").lower() != "true":
            parser.error("Live trading is forbidden; ALPACA_PAPER must be true")
    if args.demo or args.kimi or args.paper:
        try:
            research = Settings(
                llm_provider="nvidia" if args.kimi or args.paper else "mock",
                financial_provider="fmp" if args.paper else "mock",
                rag_embedding="mock",
                **(
                    {
                        "node_timeout": os.getenv("AGENTTRADE_NODE_TIMEOUT", "120"),
                        "run_timeout": os.getenv("AGENTTRADE_RUN_TIMEOUT", "300"),
                    }
                    if args.kimi or args.paper
                    else {}
                ),
            )
        except ValueError:
            parser.error(
                "Invalid research timeouts: node must be >0 and <=120 seconds; run must be >0 and <=300 seconds"
            )
        demo_token = secrets.token_urlsafe(32)
        settings = WebSettings(
            directory=Path(
                "data/web-paper"
                if args.paper
                else "data/web-kimi"
                if args.kimi
                else "data/web-demo"
            ),
            account="paper" if args.paper else "demo",
            backend="alpaca-paper" if args.paper else "mock",
            principals=(
                Principal(actor="local-operator", role="operator", token=demo_token),
            ),
            research=research,
        )
    else:
        try:
            settings = WebSettings.from_env()
        except (ValueError, KeyError):
            parser.error(
                "Missing or invalid API configuration. Set AGENTTRADE_WEB_PRINCIPALS "
                "to a valid JSON array of actor/role/token entries, or run with --demo "
                "for a local mock-only workspace. See docs/BACKEND_AND_DASHBOARD.md."
            )
    app = create_app(settings)
    if demo_token:
        # Intentional local credential handoff, not a server/access-log entry.
        # No file or browser storage retains this token; each start generates a new one.
        label = (
            "NVIDIA Nemotron / FMP and Alpaca paper"
            if args.paper
            else "NVIDIA Nemotron / mock market and broker"
            if args.kimi
            else "Mock-only workspace"
        )
        print(f"{label}: http://127.0.0.1:{args.port}/ui", flush=True)
        print(
            f"Temporary login token (copy into Connect workspace): {demo_token}",
            flush=True,
        )
        print(
            "Keep this terminal open. A restart generates a new token; saved workspace data remains.",
            flush=True,
        )
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=args.port,
        workers=1,
        access_log=False,
    )


if __name__ == "__main__":
    main()
