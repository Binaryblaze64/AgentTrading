# AgentTrade AI: modernized Relari LangGraph financial assistant

## Frontend from the supplied designs

The connected dark browser workspace is served by the API at **http://127.0.0.1:8000/ui**. It implements Paper Terminal, AI Research, spatial Agent Studio, RAG & Memory, Risk Engine, Portfolio and Human Approvals. For an offline start, run `uv run --no-sync python -m langgraph_fin_agent.api --demo --port 8000`, then open `/ui` and enter the temporary token shown in the terminal. No frontend build or second server is required. Configured launches without `--demo` require `AGENTTRADE_WEB_PRINCIPALS`. Streamlit remains available.

See [the design integration guide](../../docs/DESIGN_FRONTEND.md) for screen mappings, workflows, screenshots and verification. Your original files under `design/` are unchanged.

## Phase 6: authenticated backend and dashboard

FastAPI now exposes persistent research, observable activity, document ingestion, portfolio/history and explicit human review through an application-service boundary. Streamlit uses this API for its research workspace, portfolio chart and separate approve/execute controls. Original dynamic routing, tools, memory and trading safeguards are unchanged.

Install `uv sync --locked --all-extras`, configure server-issued credentials, then launch the API and dashboard on loopback. Follow the [backend/dashboard runbook](../../docs/BACKEND_AND_DASHBOARD.md) for exact setup, permissions, endpoints, screenshots and recovery limits. No backtesting or evaluation results are introduced in this phase.

## Phase 5: persistent memory and advisory reflections

Opt into scoped SQLite research checkpoints and historical episodes with `--memory-dir data/memory --memory-account demo --session learning-1`. The dynamic supervisor can recall past research, reflect on recorded outcomes and read captured portfolio history. Trading approval/execution remains exclusively in the unchanged Phase 2 service.

Example: `uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session learning-1 --query "DEMO profile"`. Run again with `--query "Recall past research"`, or explicitly recover an unfinished session with `--resume` instead of --query.

See [the memory/reflection guide](../../docs/MEMORY_AND_REFLECTION.md) for installation, scope/account binding, resume rules, ledger observations, portfolio capture, reflection limits and trust boundaries. Earlier sections describe preceding deliveries.

## Phase 4: document ingestion and hybrid retrieval

The dynamic supervisor now has a read-only Financial_RAG_Agent with local document ingestion, metadata/version filters, BM25 and Qdrant dense search, explicit RRF, bounded query rewriting and exact chunk citations. Existing tools, strategy/critic rules and trading safeguards remain preserved.

Install `uv sync --locked --all-extras`, then run `uv run --no-sync python -m langgraph_fin_agent.rag --index data/demo-documents demo` and `uv run --no-sync python -m langgraph_fin_agent.main --mock --rag-index data/demo-documents --symbol DEMO --query "What do the documents say about cash reserves?"`.

See [the document retrieval guide](../../docs/DOCUMENT_RETRIEVAL.md) for ingestion metadata, real embeddings, filters, versioning, ranking, citation semantics and limits. The offline demo uses synthetic documents and fixture embeddings, with no external calls.

## Phase 3: specialist research and bounded strategy review

The original dynamic supervisor now supports technical analysis, news/sentiment, selected-task concurrency, strategy proposals and a mandatory bounded critic loop. Existing research tools and the Phase 2 trading service are preserved. No agent can approve or execute an order.

Offline example: `uv run --no-sync python -m langgraph_fin_agent.main --mock --symbol DEMO --query "Build a DEMO strategy with technical analysis and news"`.

See [the Phase 3 guide](../../docs/MULTI_AGENT_RESEARCH.md) for indicator conventions, routing, review artifacts, explicit Phase 2 handoff, configuration, tests and limitations. No dependencies were added. Earlier sections below record previous deliveries and upstream usage.

## Phase 2: local paper-trading foundation

Research agents retain their original tools and cannot submit or approve orders. A separate `trading/` service now provides a persistent mock broker, official Alpaca paper-only adapter, deterministic risk checks, immutable human approvals, order intents and reconciliation. Start safely with the mock CLI:
```powershell
uv sync --locked --all-extras
uv run --no-sync python -m langgraph_fin_agent.trading --help
uv run --no-sync python -m langgraph_fin_agent.trading propose --symbol DEMO --quantity 2 --limit-price 42 --rationale "Synthetic learning exercise"
```
Review the returned ID with `show`, then use interactive `approve` and separate `execute`. No order is submitted by proposal creation or approval. Read [the paper-trading operator guide](../../docs/PAPER_TRADING.md) for the complete workflow, risk settings, paper credentials, cancellation, kill switch and uncertainty handling. Databases are private local data and ignored by Git. This phase supports whole-share DAY limit orders only, with one unresolved order at a time. No external account calls were used in tests.

Earlier research-only descriptions below are the historical Phase 1C scope; the research graph itself remains research-only.

## Current behavior — Phase 1C

The original supervisor still dynamically delegates to financial and webpage workers, which return to the supervisor before final summarization. All original tool names and arguments remain. This is educational research only, with no order execution.

### Offline quickstart
From this directory, with Python 3.12 and uv:
```powershell
uv sync --locked --all-extras
uv run --no-sync python -m langgraph_fin_agent.main --mock --query "Summarize DEMO income and web evidence"
uv run --no-sync python -m langgraph_fin_agent.main --mock --interactive
uv run --no-sync pytest -q -p no:cacheprovider
```
`--mock` selects both a deterministic demonstration model and synthetic providers. It does not perform LLM inference. The fictional DEMO fixture covers quotes, profiles, ratios, metrics, market cap, screening and all three financial statements. Mock webpage evidence is available only for https://example.com. Unknown mock symbols/URLs return unavailable. Do not interpret fixture values as real company data.

### Credentialed research
Configure the local environment using .env.example, then use --query or --interactive without --mock. Provider selection is independent of model selection. Credentials are never tool arguments or evidence fields. The CLI explicitly loads .env, builds fresh dependencies and prints the final summary, status and safe error codes. No live API or telemetry claims are made by offline tests.

The FMP adapter keeps the original /api/v3 endpoint family; current documentation describes /stable endpoints, but account-specific legacy availability has not been verified. We did not silently migrate URLs. Authentication uses the documented apikey header. Read retries are bounded exponential backoff for transient errors; permanent failures fail immediately. A provider requiring different entitlements returns unavailable.

### Contracts and execution
Tools are now asynchronous: call `await tool.ainvoke(arguments)` rather than synchronous invoke. Names and arguments are unchanged, but return values intentionally change to JSON evidence/error envelopes. When invoked as agent tool calls, typed artifacts preserve evidence independently of model prose. Evidence contains source, retrieval time, optional publication time, synthetic flag and full records/text. Selected numeric fields are Decimal, null remains missing, and zero remains zero. Date fields in financial records are retained; retrieval time does not imply publication time.

The graph keeps conversation history within a thread and resets evidence, errors, summary and budgets each turn. Different thread IDs isolate conversations. Serialize simultaneous calls to the same thread in callers; this local CLI does so. The summarizer sees only current-turn verified tool evidence, and its citation IDs must belong to that evidence. This validates source membership, not the truth of every model sentence. A valid summary with tool failures is incomplete; without evidence the result is failed.

Validated settings bound total run time, each node, requests, supervisor decisions, worker graph steps, tool calls per worker, retry attempts, response bytes and redirects. Read `config.py` and .env.example for defaults. Timeouts return safe errors and preserve already-collected evidence. Web access checks all DNS answers, pins a public address, verifies HTTPS hostname/certificate, validates redirects and reads bounded HTML. It rejects private networks, credentials in URLs, nonstandard ports, compressed responses and non-HTML documents. Publication metadata is untrusted source metadata and may be unknown. The web reader is not a search engine.

### Code map and limits
`graph.py` remains the graph entry point; `tools.py` retains original tool names through dependency injection. `providers/financial.py` contains the read-only financial protocol, FMP adapter and mocks; `providers/web.py` retains the original BeautifulSoup cleanup behind bounded transport. `schemas.py`, `state.py`, `config.py` and `budgets.py` define validated contracts, per-turn state and execution controls. `prompts.py` retains attributed upstream prompts. `mock_model.py` implements the explicit offline demonstration.

No durable checkpointing, trading, parallel research scheduling, news search, RAG, API or dashboard is introduced. In-memory histories are lost on restart and are not truncated for long-lived sessions. Web I/O uses a bounded blocking reader in a worker thread: async cancellation returns control and signals cancellation, but a running OS DNS/socket operation cannot be forcibly terminated until it returns. This is not a multi-user production server. Ambient third-party tracing configuration is outside the mock CLI's own telemetry option; keep tracing disabled in offline environments. Optional Relari export remains unverified against live services.

---

## Historical Phase 1B and upstream notes (superseded where noted)

Phase 1B preserves the original dynamic supervisor, financial/web workers and summarizer. No trading functionality is implemented. The original README is retained below as historical installation guidance.

## Current installation and verification
Requires Python 3.12 and uv. From apps/langgraph-fin-agent:
```powershell
uv sync --locked --all-extras
uv run --no-sync pytest -q -p no:cacheprovider
uv run --no-sync python -m langgraph_fin_agent.main --help
```
`uv.lock` is the active lock. `poetry.lock` is retained unchanged for historical recovery and does not describe the modern manifest. Use the verified local backup or Git baseline for the matching legacy manifest.

## Interactive research
Set NVIDIA_API_KEY and FMP_API_KEY privately, using .env.example as a guide. Then:
```powershell
uv run --no-sync python -m langgraph_fin_agent.main --interactive
```
Live reasoning uses only NVIDIA `nvidia/nemotron-3.5-super-vl-120b-a12b`, with no provider fallback. External services can incur charges. Existing financial and webpage tools remain available; webpage reading is not search. For the connected frontend with Nemotron and mock financial/broker data, follow [NVIDIA setup](../../docs/NVIDIA_NEMOTRON.md) and launch `uv run --no-sync python -m langgraph_fin_agent.api --nvidia --port 8000`.

Model construction happens when build_app is called, not at import time. Tests inject scripted chat models and fake HTTP results into the actual worker graphs. `--mock` (research CLI) and `--demo` (API) remain available for offline work.

## Optional legacy tracing and evaluation
`uv sync --locked` installs core and dev dependencies without telemetry. `--all-extras` also installs the existing Relari/OpenInference dependencies. Interactive tracing is opt-in with --telemetry. `--eval` retains the Relari evaluation workflow and requires the telemetry extra. Imports are tested; live export/evaluation was not exercised. Evaluation scenarios now use separate thread IDs, while interactive turns retain their session history.

## Migration and attribution
Derived from Relari.ai agent-examples, MIT, copyright 2024 Relari.ai. Existing prompts, tools and graph control flow remain upstream contributions; dependency migration, explicit construction seams and regression tests are AgentTrade AI changes. The root LICENSE is unchanged. See ../../docs/MIGRATION_PLAN.md and ../../docs/PROGRESS.md.

---

## Historical upstream README (Poetry instructions superseded)

# Fin-Chat example (LangGraph)

## Installation

```bash
poetry install
```

Create a file `.env` with

```bash
OPENAI_API_KEY="...."
FMP_API_KEY="...."
```

Where FMP_API_KEY is the API obtained from [FMP API](https://site.financialmodelingprep.com/developer/docs).

## Quickstart

The finchat has two modes `interactive` and `eval`

### Interactive

In interactive mode you can ask your questions in a chat-like fashion.

```bash
poetry run finchat --interactive
```

Each question will create a new trace with the same run-id.

### Run Verification with Agent Contracts

You can run the pre-defined questions in `specifications.json` with the following command.

```bash
poetry run finchat --eval
```

If you want to run verification using [agent-contracts](https://github.com/relari-ai/agent-contracts), please follow the documentation here: [Agent Contracts - Finance Agent Example](https://agent-contracts.relari.ai/examples/finance-agent).
