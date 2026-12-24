# AgentTrade AI — Phase 1

An offline-first educational financial research foundation. Synthetic data only; no trading or order execution is implemented.

## Quickstart
Requires Python 3.12 and uv. From this directory:
```powershell
uv sync --locked --all-extras
uv run --no-sync python -m agenttrade_ai
uv run --no-sync python -m agenttrade_ai --task overview
uv run --no-sync pytest -q -p no:cacheprovider
uv run --no-sync ruff check src tests
```
The default DEMO symbol is fictional. Other symbols fail explicitly instead of receiving invented data. Output is JSON containing validated evidence, provenance, dates, summary, run ID and observable events. No credentials are needed. `uv sync --locked` without `--all-extras` installs the mock runtime and development tools without the OpenAI integration; the optional SDK adapter test requires all extras.

## Configuration
Settings read process environment, not .env files automatically. `.env.example` documents supported variables. Optional OpenAI mode:
```powershell
$env:AGENTTRADE_LLM_PROVIDER="openai"
$env:AGENTTRADE_MODEL="gpt-4o-mini"
# Set OPENAI_API_KEY privately in your environment.
uv run --no-sync python -m agenttrade_ai
```
This sends the query and synthetic evidence to OpenAI and may incur cost. Real-provider behavior was not tested with credentials. Switching LLM providers does not switch financial data: the only financial provider is mock. Unsupported providers fail configuration validation.

## Architecture and files
`config.py` validates environment settings; `schemas.py` validates requests and outputs. `providers.py` defines the financial provider protocol, normalizes FMP-style statement fields and supplies the DEMO fixture. `llm.py` supplies deterministic rendering and optional structured OpenAI summaries. `agents/` separates supervisor, financial retrieval and summarization. `orchestration/state.py` defines shared fields and an append-only events reducer; `graph.py` wires nodes and applies timeout/error handling. `cli.py` is the entry point.

Execution: validated request -> deterministic supervisor -> fundamental evidence (unless overview) -> summary -> END. Acyclic topology, recursion limit and total timeout bound execution. A fresh graph state prevents cross-request contamination. Explicit task selection is the Phase 1 routing contract; free-form intent understanding and parallel specialists are later work.

## Limitations
No live FMP transport, arbitrary web reading, historical market data, technical/news/RAG agents, financial advice, execution, approval, persistence, API or dashboard. Only fundamental research contracts needed in Phase 1 are defined; future trading schemas are deferred. Mock summaries are deterministic renderings, not AI reasoning. Structured LLM validation verifies shape, not factual correctness. Provider failures currently expose a safe generic code and terminal event, not detailed operational telemetry. Persistent checkpointing arrives with approval workflows in Phase 2.

## Attribution
Derived orchestration, financial-statement tool semantics and summarization prompt from [Relari.ai agent-examples](https://github.com/relari-ai/agent-examples), copyright 2024 Relari.ai, MIT. Original examples remain unchanged in sibling directories. The root LICENSE retains upstream notices. This new package, validation, adapters, tests and documentation are AgentTrade AI additions.
