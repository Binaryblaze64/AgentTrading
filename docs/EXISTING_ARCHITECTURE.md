# Existing architecture

## Supplied frontend design integration

The supplied design exports now drive a same-origin browser client served at `/ui` by the existing FastAPI app. Local HTML/CSS/ES modules implement seven connected screens, including the five supplied designs. Streamlit remains available. Only API app/contracts were extended; 54 other prior application Python files remain byte-identical to the pre-frontend backup, including dynamic graph/tools, agents, trading, retrieval and persistent memory. See [DESIGN_FRONTEND.md](DESIGN_FRONTEND.md).

## Phase 6 delivery update

Phase 6 adds a transport layer around the original application: six api/ modules plus dashboard.py. FastAPI authenticates actor/role, validates inputs, persists run envelopes and delegates research to the original graph through Phase 5 sessions. Streamlit calls only HTTP endpoints. It has no direct broker or database access.

All 69 original application-source/reference files checked against the Phase 6 backup remain byte-identical, including graph/tools, trading, specialist agents, RAG, providers and memory. The legacy CrewAI/Swarm/license/Poetry files remain unchanged. Existing behavior was extended without moving or replacing those components. See [backend and dashboard architecture](BACKEND_AND_DASHBOARD.md).

## Phase 5 delivery update

The original LangGraph application now supports opt-in persistent sessions through the official async SQLite checkpointer. One checkpoint file per trusted owner/account scope isolates saved conversations; a separate SQLite repository stores immutable episodes, observed trading outcomes, portfolio captures and reflections. Session leases prevent concurrent writers, and persisted wall-clock deadlines prevent restart from extending an interrupted run's budget.

The dynamic supervisor can select Memory_Recall_Agent, Reflection_Agent and Portfolio_History_Agent. These workers receive scoped historical storage, not execution or broker handles. Existing routes and tools remain. Trading, specialist, retrieval, provider and reference-app source files are unchanged. See [memory architecture and operating guide](MEMORY_AND_REFLECTION.md).

## Phase 4 delivery update

The supervisor adds Financial_RAG_Agent as another dynamic route, returning to the supervisor like the original research workers. It performs bounded query expansion and filtered hybrid retrieval, then contributes document-chunk Evidence to the existing summary/strategy context. No original route or tool was removed. All Phase 3 agents and Phase 2 trading source remain unchanged.

The new rag/ package separates contracts, local extraction/chunking, embedding adapters, BM25/RRF, SQLite/Qdrant storage, retrieval orchestration and the operator CLI. Ingestion is not exposed to agents. Citation rendering adds title/page/character spans for document evidence. [DOCUMENT_RETRIEVAL.md](DOCUMENT_RETRIEVAL.md) describes the current implementation; earlier sections remain historical.

## Phase 3 delivery update

The original supervisor now selects Technical_Analysis_Agent, News_Sentiment_Agent, Analysis_Batch or Strategy_Agent in addition to every original route. Original financial/web tool implementations and worker-return edges are preserved. Analysis_Batch concurrently runs only the selected technical/news tasks and merges their results once. Strategy_Agent always proceeds to Critic_Agent; bounded revisions return to strategy, and acceptance/rejection ends in summarization. The critic is not an optional supervisor route.

New modules are `agents/{contracts,common,technical,news,strategy,critic,orchestration,__init__}.py`, read-only `providers/market.py` and the separate operator `proposal_review.py`. No Phase 2 trading source, original tool/provider source, dependency manifest/lock or reference application changed. [MULTI_AGENT_RESEARCH.md](MULTI_AGENT_RESEARCH.md) documents the current flow; earlier sections are historical snapshots.

## Phase 2 delivery update

Phase 2 adds `langgraph_fin_agent/trading/` to the original application. Its models, deterministic risk policy, SQLite ledger, execution service, mock broker, paper-only Alpaca adapter and local operator CLI form a separate execution boundary. The dynamic research supervisor, worker routes and all existing research tools are unchanged from the Phase 1C backup. No broker or approval capability is exposed as an agent tool.

The independent reference app remains a reference. Earlier sections below are historical snapshots; their statements that trading does not exist describe those earlier phases. See [PAPER_TRADING.md](PAPER_TRADING.md) for the delivered workflow and limits.

## Phase 1C delivery update

Phase 1C extends the original application in place. Its four roles and dynamic supervisor -> worker -> supervisor edges remain. The seven financial tools and read_webpage retain names and arguments. The original financial endpoint family, screening filter mapping, three statement choices and annual/quarter options remain. BeautifulSoup script/style cleanup is retained. Transport implementation now lives in providers/, prompts in prompts.py, typed per-turn state in state.py, and graph.py/tools.py remain public entry points. Earlier architecture descriptions below are historical. Tool return values intentionally changed from inconsistent raw values/error strings to async typed evidence/error envelopes.


## Phase 1B delivery update

Original app now uses Python 3.12, uv and create_agent workers. Dynamic conditional routing, all seven financial tool names, webpage extraction, message accumulation and FINISH-to-summary remain. Model construction is explicit; main imports no longer initialize tracing. Historical sections below describe the pre-migration baseline. No provider redesign or major module movement occurred.


## Current direction — Phase 1A

The original LangGraph application is now the development target. Its dynamic supervisor, financial tools and webpage reader will be preserved and modernized. The independent Phase 1 package remains a reference, not the replacement runtime. See MIGRATION_PLAN.md for the audited component matrix; earlier observations remain the historical baseline.


## Scope and provenance
Phase 0 inspection of local commit `bb60a37607c2cabf9a711c10b5c680f293ccce99` from https://github.com/relari-ai/agent-examples. This is a source-level review, not a successful runtime evaluation. Upstream code is unchanged.

## Repository inventory
```
README.md, LICENSE, .gitignore, .env.example
apps/
  langgraph-fin-agent/
    README.md, pyproject.toml, poetry.lock, .env.example, specifications.json
    langgraph_fin_agent/
      __init__.py, graph.py, main.py, tools.py, specifications.py
  crewai-fin-agent/
    README.md, pyproject.toml, poetry.lock
    src/__init__.py, main.py, crew.py, tools.py
    src/config/agents.yaml, tasks.yaml
  swarm-fin-agent/
    pyproject.toml, poetry.lock
    src/main.py, agents.py, tools.py
```
There are 28 tracked files, including 12 Python files. No existing tests, CI, containers, backend, dashboard, broker, risk engine or persistent trading database. No AGENTS.md was found in the workspace. The root environment template contains OpenAI and FMP placeholders. The Python-oriented ignore file excludes .env and virtual environments, but needs broader application data exclusions before persistence is added.

## Exact LangGraph application
`apps/langgraph-fin-agent`, with importable package `langgraph_fin_agent`. `pyproject.toml` exposes `finchat = langgraph_fin_agent.main:main`. The root README's `python src/main.py` command does not apply to this app.

## Agents and execution
| Component in graph.py | Responsibility | Mechanism |
|---|---|---|
| Supervisor_Agent | Choose the next worker | ChatOpenAI structured RouteResponse |
| Financial_Data_Agent | Retrieve raw financial records | ReAct subgraph with seven FMP tools |
| Web_Research_Agent | Extract supplied URL text | ReAct subgraph with read_webpage |
| Output_Summarizing_Agent | Produce the final answer | Direct LLM call; no tools |

All share an import-time `ChatOpenAI(model="gpt-4o-mini")`. The summarizer prompt mentions a Calculator Agent that does not exist. The web worker is a page reader, not a search engine or a sentiment pipeline.

```mermaid
flowchart LR
 START --> Supervisor
 Supervisor --> Financial
 Supervisor --> Web
 Financial --> Supervisor
 Web --> Supervisor
 Supervisor -->|Summarizer or FINISH| Summarizer
 Summarizer --> END
```

### Complete illustrative request trace
For “How has Tesla's net income changed over the last five years?”:
1. CLI interactive mode builds the compiled graph and wraps the text in HumanMessage.
2. `app.astream` receives the message and thread_id `1`; Relari opens a sample.
3. Supervisor reads the accumulated conversation and may select Financial_Data_Agent.
4. Its ReAct loop may call `generate_single_line_item_query(ticker="TSLA", statement="income-statement", period="annual")`.
5. `_fmp_request` requests the legacy FMP statement endpoint; the result returns to the worker model.
6. `agent_node` retains only the worker's last message as a named AIMessage in the outer state; detailed tool messages are not copied into it.
7. Supervisor evaluates the updated messages and selects the summarizer, or FINISH (which also routes to the summarizer).
8. Summarizer joins message text, calls the model, appends its response and reaches END. CLI prints state snapshots and records final output in Relari.
This is a code-path illustration; actual routing and financial results were not executed or observed. The tool retrieves statements, not a guaranteed five-year filtered series.

## State and persistence
`AgentState` is a TypedDict containing `messages: Annotated[Sequence[BaseMessage], operator.add]` and `next: str`. Appended messages accumulate; the routing field is overwritten. Only the route has a Pydantic output schema. Worker data, evidence and summaries are not domain-validated.
`MemorySaver` is process-local. Interactive turns share thread `1`, providing session history until restart. Evaluation scenarios also share thread `1` and a compiled app, creating cross-scenario contamination risk. Worker routes are sequential; async invocation alone does not provide parallel research. No explicit application step budget, timeout, approval interrupt or persistent checkpoint exists; framework recursion limits are not a business termination policy.

## Integrations and reusable components
| Existing tool/service | Reuse decision |
|---|---|
| quote-short, profile, ratios, key-metrics, market-capitalization | Preserve intent and tool contracts; add typed adapters, timestamps and validation |
| stock-screener | Reuse filter mapping after endpoint contract tests |
| income/balance-sheet/cash-flow statements | Basis for fundamental analysis; retain missing values and period metadata |
| requests + BeautifulSoup page extraction | Reuse parsing concept after URL, redirect, size and provenance controls |
| Supervisor and worker wrapper | Reuse orchestration pattern; separate modules and explicit failure states |
| Relari specifications | Seed three QA evaluation cases; isolate threads and add fixture expectations |

FMP uses `https://financialmodelingprep.com/api/v3`; API key is placed in query parameters. OpenAI supplies model responses. Relari initializes tracing at main-module import and runs evaluations; graph.py disables LangChain tracing through process environment mutations. No Alpaca integration exists.
CrewAI implements the same responsibilities through YAML agents/tasks and a hierarchical manager using gpt-4o, memory=True. Swarm uses function-return handoffs among supervisor, data, web and summarizer agents. Neither should be merged into the new runtime.

## Concrete limitations and compatibility findings
- Active Python is 3.12.10; LangGraph manifest permits only >=3.11,<3.12. Poetry is unavailable on PATH. No dependency installation or runtime compatibility claim is made.
- LangGraph constraints: ^0.2.45 (locked 0.2.76); langchain-openai ^0.2.8 (locked 0.2.14); langchain-core locked 0.3.43; Pydantic 2.10.6; relari-otel 0.0.1. All direct declared packages appear in the lock, but a fresh resolution/install remains unverified.
- Current LangGraph migration guidance deprecates create_react_agent in favor of LangChain create_agent. Existing state_modifier usage must be adapted/tested when modernizing, not blindly upgraded. [Migration guide](https://docs.langchain.com/oss/python/migrate/langgraph-v1).
- urlopen(cafile=...) is removed in Python 3.13. This affects the shared tools on a future interpreter; it is not a failure demonstrated on the supported 3.11 runtime. [Python documentation](https://docs.python.org/3.13/library/urllib.request.html).
- FMP now documents stable endpoints; legacy v3 availability and subscription entitlements need provider contract verification. Do not assume all legacy calls fail. [FMP documentation](https://site.financialmodelingprep.com/developer/docs).
- `_fmp_request` declares dict but returns lists as well; missing environment variables return None rather than raising. Most HTTP/network errors return immediately: retries cover empty responses, use fixed sleeps, and omit explicit HTTP timeout.
- `get_market_cap` indexes data[0] even for a nonempty error dictionary, causing KeyError. Other tools return inconsistent error shapes. Price drops source timestamps.
- Web content has a 50,000-character output cap, but no download-size limit, URL/network allow policy, citation metadata or untrusted-content boundary.
- Exceptions become agent text; downstream summarization can treat failure as evidence. Blocking HTTP and synchronous LLM nodes need bounded execution handling.
- Direct imports such as requests, certifi, Pydantic and langchain-core rely on transitive dependencies in LangGraph rather than explicit declarations.
- CrewAI manifest scripts target a nonexistent crewai_fin_agent package; train/replay/test functions are absent. README paths describe a different template. Locked CrewAI is 0.79.4 with 220 packages.
- Swarm requires Python ^3.12 and an SSH Git dependency; README.md referenced in its manifest is missing. Locked Swarm is 0.1.0. Framework examples cannot share the LangGraph Python constraint unchanged.
- No calibrated confidence, deterministic numerical analysis, risk checks, execution permissions or automated assertions exist.

## Licensing
Local LICENSE is MIT, copyright (c) 2024 Relari.ai. Retain that copyright, permission notice and disclaimer in distributions containing upstream code; credit the source and clearly identify new contributions. MIT permits modification and distribution; it does not require publishing modifications. [MIT text](https://opensource.org/license/mit). Keep the upstream license unchanged. Dependency licenses and provider data redistribution terms require their own release review; repository licensing does not grant redistribution rights to financial data.

## Validation performed
All 12 Python files parsed with ast.parse. All three manifests and all three lockfiles parsed with tomllib; all declared direct dependencies were present in their respective locks. JSON specifications parsed with three scenarios. No pytest suite exists. No LLM, FMP, broker or Relari calls were made. Poetry check/install and application execution remain unverified due to tooling/interpreter mismatch.

## Upstream run instructions (not executed)
With Python 3.11 and Poetry available, from apps/langgraph-fin-agent:
```powershell
poetry env use python3.11
poetry install
# Create .env using the provided template and supply credentials locally.
poetry run finchat --interactive
poetry run finchat --eval
```
On Windows, substitute the installed Python 3.11 executable path if python3.11 is not available. These commands use external services and may incur usage costs. AgentTrade AI itself is not implemented in Phase 0.

## Phase 1 boundary update
The upstream implementation remains unchanged. New research foundation is in `apps/agenttrade-ai`; it has a separate Python 3.12 environment and uv.lock. Its implemented behavior is documented in that directory README. Original source-review findings above still apply to the upstream example.
