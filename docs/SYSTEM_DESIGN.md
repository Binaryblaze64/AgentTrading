# Proposed AgentTrade AI system design

## Supplied frontend design integration

The new browser client is a transport adapter over the existing authenticated application service. Static shell/assets are public; account, research, memory, document and trading endpoints remain protected. Tokens stay in tab memory, responses use safe errors, document/research text is escaped, and self-only CSP prevents remote/inline scripts. New read endpoints expose configured risk state, daily bars, the agent catalog and scoped document metadata/search. All mutations reuse existing service gates. Spatial layouts are schematic views of real records, not inferred embeddings, VaR or fabricated activity. See [frontend design mapping](DESIGN_FRONTEND.md).

## Phase 6 delivery update

The application-service pattern separates HTTP/UI concerns from research and execution. The server owns account/backend, actor mapping, corpus paths and risk configuration. Actor-private runs/checkpoints/memory/documents coexist with one shared account/ledger. Explicit staging shares a validated research artifact for operator review; merely researching does not grant others access to its private run.

Durable API envelopes and bounded activity records are separate from graph checkpoints and the authoritative trading ledger. Research is queued locally, with one research/ingestion operation at a time, a process lock and explicit interrupted-run recovery. Node/tool lifecycle metadata is exposed through SSE/polling; raw model reasoning and callback contents are excluded. Approval and execution are separate HTTP/UI actions and reuse all existing Phase 2 checks.

The local API and dashboard require tokens, use role gates and remain loopback-bound. SQLite/corpus/credential production deployment remains Phase 8. Account equity captures are not strategy returns; evaluation/backtesting remains Phase 7. Details: [BACKEND_AND_DASHBOARD.md](BACKEND_AND_DASHBOARD.md).

## Phase 5 delivery update

Persistence has three responsibilities: resumable research checkpoints, immutable historical memory, and the existing authoritative trading ledger. History never grants trading authority. Owner/account namespaces are trusted local labels, not authentication; observed broker identity/backend and ledger path become fixed bindings. Portfolio captures are explicit operator reads, while graph history workers only read stored captures.

Completed research archives preserve evidence and proposal/review context. Outcome observation reads the existing ledger without submitting or reconciling orders. Reflections use bounded attempts and time, require valid source references, and deduplicate identical observed context. Account changes preserve unknown P&L as null and are not attributed to a strategy. Historical evidence cannot replace fresh fundamentals or execution checks. Details and limits: [Phase 5 guide](MEMORY_AND_REFLECTION.md).

## Phase 4 delivery update

Implemented a local document pipeline alongside existing research: explicit UTF-8 text/Markdown/HTML or text-PDF ingestion, extracted metadata hints, operator-verified publication/version metadata, page-preserving character chunks, dense embeddings and persistent indexing. SQLite owns immutable document versions/pages/chunks; Qdrant local mode stores cosine vectors. Publishing commits only after vector upsert; searches admit only committed eligible chunk IDs and reject missing canonical vectors.

Retrieval chooses each document's latest version available at the cutoff before applying symbol/type/source/tag/publication filters. BM25 and dense search share that exact eligible set. RRF combines ranked candidate lists from the original query and up to two bounded rewrite alternatives. Rewrite outputs cannot modify filters. The read-only Financial_RAG_Agent returns source-linked chunk evidence to the dynamic supervisor; summaries render exact source locations, and the strategy sees document context without relaxing its required sources or review gates.

No remote Qdrant/API deployment, cross-encoder reranker, OCR, historical reconstruction or long-term agent memory is added. Model citation membership is not proof of factual entailment. The local filesystem remains the trust boundary and parser/read cancellation limits are explicit in [DOCUMENT_RETRIEVAL.md](DOCUMENT_RETRIEVAL.md). Phase 2 execution and Phase 3 safeguards remain unchanged; Phase 5 is not started.

## Phase 3 delivery update

Dynamic routing now covers technical/news analysis and optional strategy generation. Explicit caller-supplied symbol scope and a runtime cutoff reset every turn. Technical values come from validated completed OHLCV bars and deterministic Python calculations; model interpretations remain separate. News evidence retains source URLs, publication/update timestamps, symbol association and stale flags. After-cutoff story revisions are excluded before model access.

One coordinator owns selected-task fan-out/fan-in using asyncio.gather; branches return independent results and do not mutate shared state. At most two tasks run concurrently; a failed sibling does not discard successful evidence. Original financial/web workers remain dynamically selected and retain their own tool/step budgets. All new nodes respect the existing run/node deadlines.

Strategy drafts are validated before mandatory critic review. Runtime gates independently check source membership, required symbol-specific fundamentals/technical/news, errors and freshness. The configurable revision limit is enforced outside the model. Only accepted drafts become immutable Phase 2 Proposal objects; IDs/timestamps are runtime-owned. Separate `proposal_review` explicitly stages an operator-selected artifact with ExecutionService.propose, without approval/execution. Phase 2 source and safeguards remain unchanged. See [MULTI_AGENT_RESEARCH.md](MULTI_AGENT_RESEARCH.md) for graph, contracts, formulas and limitations. Phase 4 is not implemented.

## Phase 2 delivery update

Implemented a local paper execution service alongside the unchanged dynamic research graph. Frozen, validated Decimal-based proposals enter a SQLite ledger, pass deterministic risk checks, and require an authorized human decision bound to the exact stored payload and expiry. Approval and execution are separate actions. The CLI requires an interactive confirmation for approval; the service assumes a trusted local caller, not remote authentication.

Execution persists a unique client order ID and submission intent before contacting the broker. It checks account binding, approval expiry and fresh account/quote risk again before submission. A SQLite write transaction serializes the final gate with execution and kill-switch writers. One unresolved order blocks additional execution. Uncertain responses remain unknown and are reconciled by client ID without resubmission; cancellation is also reconciled. A kill switch cannot retract an already in-flight request.

Mock broker state lives in a separate persistent database and supports partial fills, rejection, ambiguous responses and deterministic accounting. Alpaca trading is restricted to its HTTPS paper origin with automatic retries disabled; market data is read-only. Persistent trading state does not replace the research graph's in-memory checkpointing. Dedicated-account operation, local filesystem trust, whole-share DAY limit orders and other limits are documented in [PAPER_TRADING.md](PAPER_TRADING.md). Phase 3 strategy agents and remote APIs are not implemented.

## Phase 1C delivery update

Implemented Phase 1C: the original dynamic graph now starts with Begin_Turn to validate the request and reset evidence/errors/budgets while retaining conversation history. The supervisor still makes structured model-driven delegation decisions. Workers invoke original tools bound to provider instances and return typed tool artifacts; unsupported worker prose is not treated as evidence. Successful records survive later worker failure. The summarizer consumes current-turn evidence, produces a ResearchSummary and must cite existing evidence IDs. Complete/incomplete/failed statuses distinguish success, partial evidence and absence of evidence.

FinancialProvider exposes all upstream read operations through FMPProvider or MockFinancialProvider. Tool factories retain arguments while hiding dependencies. Settings, Decimal/null validation, safe error codes and injection patterns adapt the independent Phase 1 work; its fixed graph was not migrated. The webpage reader validates all DNS answers, connects to a pinned public IP with TLS hostname verification, checks redirects and bounds HTML bytes. Publication time is optional metadata, distinct from retrieval time. No orders, trading permissions or Phase 2 components exist.

Budgets: run deadline, node timeout, request timeout, max supervisor decisions, worker recursion limit, context-local tool-call budget, bounded retries and response-size/redirect caps. The message reducer preserves session messages; evidence/error/event fields are sequential turn-owned updates. Parallel workers are not introduced. Caller must serialize requests sharing a thread; distinct threads are isolated. Persistent checkpointing, conversation truncation and multi-user deployment remain future work.


## Phase 1B delivery update

Phase 1B is implemented in the existing package. build_workflow/build_app accept an injected chat model and optional financial/web tool lists, while defaults retain every upstream tool. Workers use langchain.agents.create_agent with system_prompt. Supervisor structured output is normalized into a validated state-update dictionary. InMemorySaver retains session history; evaluation scenarios get unique IDs. State/evidence redesign, comprehensive error safety, provider interfaces and budgets remain Phase 1C, not delivered features.


## Current direction — Phase 1A

The independent application layout proposed below is superseded. Evolve apps/langgraph-fin-agent in place, retaining its dynamic supervisor-worker-return graph. Adapt Phase 1 validation, configuration, mocks and tests into that graph; do not substitute the fixed Phase 1 topology. Initially keep graph.py/tools.py/main.py in place and introduce modules only as needed. Future risk, approval and paper-only boundaries remain unchanged. MIGRATION_PLAN.md defines the current target and sequence.


Status: proposed, not implemented. Educational research and simulated trading only.

## Layout and boundaries
Preserve all three upstream examples. Add an independent `apps/agenttrade-ai/` project with pyproject.toml, src/agenttrade_ai/, dashboard/, tests/, examples/, migrations/ and deployment files. Under src/agenttrade_ai use agents/, orchestration/, schemas/, tools/, services/, risk/, rag/, memory/, portfolio/, backtesting/, evaluation/, observability/, mcp/, api/, database/ and config/. Create modules as needed, not empty scaffolding for every future feature. Shared learning/design documentation stays in root docs/.

Use ports and adapters: agents depend on validated provider interfaces; mock, FMP and Alpaca adapters implement them. Reuse upstream tool semantics and prompts with attribution, avoiding imports that initialize models or mutate environment variables. Dependency injection makes offline testing possible. LangGraph controls orchestration; deterministic services own money, indicators and risk.

```mermaid
flowchart TD
 U[API / CLI / Scheduler] --> S[Supervisor]
 S --> F[Fundamentals]
 S --> T[Technical]
 S --> N[News sentiment]
 S --> R[Financial RAG]
 F --> J[Join selected results]
 T --> J
 N --> J
 R --> J
 J --> Q{Research only?}
 Q -->|Yes| Report[Research report and END]
 Q -->|No| A[Strategy proposal]
 A --> C[Critic]
 C -->|Revise within budget| A
 C -->|Exhausted / unsupported| L[Decision log and END]
 C -->|Accepted| K[Deterministic risk]
 K -->|Rejected or HOLD| L
 K -->|Approved| H[Persist and wait for human]
 H -->|Rejected / expired| L
 H -->|Approved| V[Fresh risk and permission checks]
 V -->|Rejected| L
 V -->|Approved| E[Paper-only execution]
 E --> P[Portfolio reconciliation]
 P --> M[Reflection and evaluation]
```

## Agent contracts and state
Supervisor selects a bounded subset from validated intent. Fundamental agent retrieves statements and ratios, preserving null versus zero. Technical agent interprets deterministic SMA, EMA, RSI, MACD, Bollinger Bands, ATR, volume and volatility. News agent returns source URLs, publication times, sentiment, catalysts and stale flags. RAG agent provides source-addressable evidence. Strategy produces BUY/SELL/HOLD proposals with quantity, evidence, summaries, risks, horizon, rationale and data timestamps; confidence is explicitly uncalibrated. Critic checks support, contradictions, freshness and consistency; bounded revision count terminates in rejection when unresolved. Portfolio analysis is read-only. Reflection records outcomes and lessons without changing policy.

Pydantic boundary models: UserRequest, MarketData, FundamentalAnalysis, TechnicalAnalysis, SentimentAnalysis, RetrievedEvidence, TradeProposal, CriticReview, RiskAssessment, ApprovalRecord, ExecutionResult, PortfolioSnapshot, ReflectionRecord. Include schema version, run/proposal identifiers, UTC timestamps and provenance where relevant. Validate finite positive quantities/prices and permitted symbols; use Decimal for monetary accounting. Structured LLM outputs are validated and capability-tested per provider.

Typed graph state contains independent result fields keyed by agent/task, selected and completed tasks, explicit errors, evidence IDs and revision budget. Parallel nodes update disjoint fields or reducers keyed by task ID; a join waits only for selected tasks. Use unique user-scoped thread IDs. Bound model/tool calls, total run time and retries; mandatory missing data fails closed for trading. Checkpoint persistence supports resume; it is not an order ledger.

## Execution and risk boundary
Strategy and MCP never receive execution credentials or submit tools. Execution accepts only an immutable approved proposal version, authorized user identity and persisted approval. Approval expires and is invalidated by any proposal change. Re-read market, positions, cash and outstanding orders immediately before submission; hold a transactional reservation to prevent concurrent approvals overspending cash or limits.

Checks: kill switch, long-only US equity eligibility, allowed symbols, positive finite quantity, no overselling, cash without margin, buying power, order value, position size, concentration, aggregate exposure, open-position count, daily loss, daily order count, duplicates, market status and price freshness. Specify trading-session timezone and include open-order reservations in limits. Every check returns reason codes and evidence. Reject HOLD execution. If loss or portfolio data cannot be established, reject execution.

Persist order intent and unique client_order_id before submission. State machine: pending approval -> approved/rejected/expired -> submitting -> acknowledged/unknown -> partially filled/filled/canceled/rejected. An ambiguous timeout stays unknown until reconciliation by client ID; never blindly resubmit. Local uniqueness and serialized transitions prevent duplicate callers. A checkpoint replay must not repeat a side effect. Broker acknowledgements are not fills.

Alpaca adapter uses official alpaca-py, enforces paper mode inside construction and submission, rejects live configuration and arbitrary execution URLs, and never exposes credentials to agents/logs. Account, positions, market status/data, bars, order status/history/cancellation and portfolio history sit behind adapters. Default mock broker needs no credentials and simulates explicit fills, partial fills and failures. Automated tests block external order submission. Paper simulation has execution limitations and is not evidence of live performance. [Alpaca paper documentation](https://docs.alpaca.markets/us/docs/paper-trading).

## Persistence and retrieval
Start with SQLite structured storage and persistent checkpoints by Phase 2 approval work. Add PostgreSQL and migrations later. Store research, proposal versions, approvals, risk decisions, order intents, fills, portfolio snapshots and reflections separately. Short-term memory is graph state; long-term/episodic memory is the ledger and research history; semantic memory is the document index.

Ingestion validates type/size, extracts metadata, chunks with stable source locations and retains publication and ingestion times. Sparse and dense rankings combine through Reciprocal Rank Fusion; Qdrant is the preferred dense store. Optional cross-encoder reranking and query rewriting are evaluated independently. Filters include symbol, document type and publication cutoff. Retrieval is untrusted evidence, never executable instructions. Expose citations with document/chunk IDs and original URLs/pages. Local retrieval fixtures precede mandatory infrastructure.

## API, dashboard and operations
FastAPI endpoints: GET /health; POST /research, /analysis, /trade/propose; POST /trade/{proposal_id}/approve and /reject; GET /portfolio, /positions, /orders, /orders/{order_id}, /agents/runs, /agents/runs/{run_id}, /evaluation; POST /backtest and /documents/ingest. Use response schemas, bounded pagination, correlation IDs, safe error responses and SSE progress. Bind local development to loopback; require authentication and scoped approval authorization for non-local deployment. Protect portfolio/run data and ownership; health discloses no secrets. Add rate limits and upload controls.

Streamlit calls the API for overview, research/citations, observable agent activity, approval, history and evaluation. Every trade view says simulated. Display decision summaries and tool events, never private reasoning. Keep Streamlit free of broker credentials and execution logic.

Optional Redis provides distributed caching/rate limits when needed, not correctness-critical order state. Scheduled jobs create research/proposals only; human approval remains required. Use structured redacted logs, bounded exponential-backoff retries for safe reads, timeouts and graceful cancellation. Langfuse observes tool/agent spans, usage, costs, errors, latency and routing with redaction. Optional MCP exposes only read tools.

## Reproducible evaluation
Use fixed offline fixtures for routing, output validity, citations, hallucination checks, tool selection and risk invariants. Record actual token usage/cost or unknown, never invented estimates presented as measurements. Compare single/multi-agent approaches and ablations on identical datasets, provider/model versions and budgets.

Backtesting uses a separate historical execution adapter; include universe, date range, costs, slippage, sizing and initial capital. Signals see only information published by the decision time; execute at the next eligible price. Account for corporate actions and survivorship limitations. Compare buy-and-hold, moving-average crossover and no-trade on the same data. Report return, appropriate annualization, drawdown, Sharpe with documented risk-free/annualization assumptions, volatility, closed-trade win rate, count and turnover. Keep historical tests, hypothetical research and forward paper trading distinct.

## Phase 1 implemented subset
Implemented independent `apps/agenttrade-ai` package, Pydantic contracts for research requests/evidence/results, provider and summary-model protocols, synthetic DEMO statements, explicit task routing, separate supervisor/fundamental/summary nodes and a bounded LangGraph graph. Optional OpenAI structured summarization is configured through environment variables. No persistent checkpoints, trading schemas, live financial provider or broker integration yet. The full design above remains the target, not a claim of delivered functionality.
