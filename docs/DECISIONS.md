# Architectural decisions

## NVIDIA-only live reasoning

Use `moonshotai/kimi-k3.1-pro` through the existing OpenAI-compatible SDK at a fixed NVIDIA endpoint, with no model/provider fallback and no new dependencies. The shared factory preserves dynamic routing and existing tools. Structured output uses tool calls and local validation; the adapter normalizes the SDK token-limit parameter to NVIDIA's documented spelling. `--kimi` exposes the same authenticated frontend while keeping brokerage and financial data mocked in a separate persistent workspace. The default embedding provider is synthetic-only mock because Kimi is not an embedding model; the legacy embedding adapter requires explicit separate configuration. See [NVIDIA_KIMI.md](NVIDIA_KIMI.md).

## Supplied frontend design integration

Use dependency-free browser modules and same-origin FastAPI static hosting to preserve the supplied HTML design language without adding a second runtime server or replacing working backend modules. Retain Streamlit as an alternative client. Replace design sample values with actual data/empty states; label spatial layout as schematic and show real risk configuration/exposure instead of inventing sector VaR. Keep bearer credentials in tab memory and execute every trade through the existing separate human-decision/execution actions. Add read-only API adapters for the design data needs, not new trading authority. No Python dependency or lock changes were needed. See [DESIGN_FRONTEND.md](DESIGN_FRONTEND.md).

## Phase 6 delivery update

- Add optional FastAPI/Uvicorn/Streamlit dependencies rather than changing graph or trading code. Portalocker is declared directly for the single-process API lock; its existing version is retained. All prior package versions remain unchanged.
- Route HTTP through ApplicationService, using server-owned principals and account configuration. Run/memory/corpus isolation derives from authenticated actor identity; clients cannot choose filesystem paths, risk policies or execution backend.
- Persist request envelopes and idempotency keys independently of graph checkpoints. A bounded local queue and process lock are sufficient for this phase; restart marks interrupted requests without automatic replay.
- Publish only observable node/tool lifecycle metadata, final decisions and evidence. SSE serves API clients; Streamlit polls safely without rerunning research on refresh.
- Share reviewed artifacts only on explicit proposal staging. Require distinct human approval and execution operations, delegated to the unchanged service with current risk/freshness/kill-switch checks.
- Show captured account equity rather than fabricating strategy returns or Phase 7 evaluation results. Accept bounded text ingestion over HTTP; retain PDF extraction in the trusted local CLI.

Rationale, role matrix, dependencies and limitations: [BACKEND_AND_DASHBOARD.md](BACKEND_AND_DASHBOARD.md).

## Phase 5 delivery update

- Use the official optional SQLite checkpoint adapter instead of a custom checkpoint format. Added langgraph-checkpoint-sqlite 3.2.0, aiosqlite 0.22.1 and sqlite-vec 0.1.9; existing dependency versions are unchanged.
- Separate checkpoint storage, immutable historical records and the authoritative trading ledger. Memory never approves, executes or reconciles trades.
- Require explicit session resume, preserve absolute deadlines and original run settings, and serialize writers with scoped leases. A failed episode archive can be retried from the completed checkpoint.
- Use chronological, bounded episodic recall; retain Phase 4 for semantic document retrieval. Historical evidence is labeled and cannot satisfy fresh strategy evidence requirements.
- Generate bounded, source-linked advisory reflections from observed context, with first-persisted-result deduplication. A lesson cannot modify risk policy or bypass human approval.
- Capture portfolio observations explicitly and retain unknown P&L as null. Account deltas are not strategy performance or causal attribution.

Operational constraints and commands are in [MEMORY_AND_REFLECTION.md](MEMORY_AND_REFLECTION.md).

## Phase 4 delivery update

- Add Financial_RAG_Agent to the existing supervisor; keep ingestion outside graph tools. Document evidence flows through existing summary/strategy contracts without changing critic or trading permissions.
- Use persistent Qdrant local mode for dense search and SQLite as canonical document/version storage. This satisfies the preferred vector technology without requiring a server. Queries filter by committed SQLite IDs, so orphan vector writes cannot publish uncommitted evidence. Missing vectors fail closed.
- Select the latest available version before metadata filtering. Filtering first could resurrect an obsolete document version with an old matching tag. Publication and version availability are distinct and supplied explicitly; extraction hints never authorize historical availability.
- Implement BM25 and RRF as small deterministic reference functions. Equal rank contributions avoid comparing raw lexical and cosine score scales. Qdrant searches only the same filtered candidates as BM25. Default RRF k=60 and dense threshold 0.25 are conventions, not calibrated optimal values.
- Retain the original query and add at most two deduplicated alternatives. The model cannot return filters. Rewrite failures fall back visibly; rewriting/retrieval share the node deadline. Semantic drift remains possible and is documented.
- Keep exact extracted page/character spans and stable chunk/version IDs. Render these alongside source citations. Citation validation is structural and does not prove generated claims.
- Add optional rag dependencies qdrant-client 1.21.0 and pypdf 7.4.2. Seven packages were added, including their transport/locking dependencies; no existing package version changed. Reuse langchain-openai for explicit real embeddings, with synthetic-only fixture embeddings for offline tests/demo.
- Bound local files/corpora and use a single-owner local index. No remote ingestion, OCR, hardened PDF sandbox, cross-encoder reranking or distributed deployment is claimed. See [DOCUMENT_RETRIEVAL.md](DOCUMENT_RETRIEVAL.md).

## Phase 3 delivery update

- Extend the original model-driven supervisor rather than substitute a fixed research pipeline. Keep all original tools and add independent specialist modules. Strategy always traverses critic; review termination cannot route back through supervisor to restart the revision counter.
- Use a selected-task asyncio coordinator inside a LangGraph node. It joins only requested technical/news tasks and owns the merged state update, avoiding shared-field reducers and unselected-worker deadlocks. Existing financial/web workers remain sequential.
- Calculate indicators deterministically with explicit seeding/window conventions. Keep computed evidence separate from model interpretation; no claim that schema validation establishes prose accuracy. Default mock strategy is HOLD, not an implied recommendation.
- Reuse existing HTTPX for a narrow read-only Alpaca data adapter instead of handing a broker to an agent. No dependencies or versions changed; pyproject.toml and uv.lock match the pre-phase backup. Fixed-origin GET-only calls, no redirects/retries, body limits and cutoff checks apply. Pagination beyond bounded results fails closed.
- Require caller-supplied validated symbol scope. Reject unsupported citations, missing fundamental/technical/news support, stale inputs and model failures independently of critic acceptance. Model critique remains fallible; confidence is explicitly uncalibrated.
- Keep revisions in a runtime counter (default two revisions, maximum five), with shared run/node deadlines. Invalid drafts or review failures reject; fixable reviews can revise only within the cap. Missing research must be collected in a new run, not invented during revision.
- Export an explicit review artifact and use a separate local operator command to stage it. The graph has no approval/execution access; synthetic evidence can only enter the mock broker. Local files are trusted operator inputs, not tamper-proof authorization. Existing Phase 2 risk, expiry, kill, approval, idempotency and reconciliation remain mandatory.

## Phase 2 delivery update

- Add trading as a separate package in the original app; preserve the dynamic research graph and its tool surface. Agents cannot approve or submit orders.
- Use SQLite transactions and immutable proposal/approval records before any broker side effect. A stable client ID supports reconciliation; it does not justify retrying an ambiguous submission. Unknown outcomes block subsequent execution, with no force-reset shortcut.
- Use pure deterministic policy with Decimal arithmetic, cash-only long equity constraints, quote/account freshness, exposure/concentration/daily limits and a persistent kill switch. Repeat checks immediately before submission because account state can change after approval.
- Keep approval local and interactive, separate from execution. The actor allowlist assumes a trusted OS process; it is not authentication for a future API. Database immutability is an application safeguard, not protection against a filesystem owner.
- Add optional `paper` extra `alpaca-py>=0.43,<1`, locked at 0.45.0, plus direct `tzdata` for Windows New York calendar boundaries. SDK dependencies add pandas, numpy, python-dateutil, msgpack and sseclient-py; the lock resolves 79 packages and the all-extras environment contains 78 compatible packages. Research framework versions are unchanged.
- Restrict SDK HTTP sessions to paper trading/read-only market data origins, disable redirects and automatic retries, and set connect/read timeouts. Private SDK session/retry hooks are covered by tests and require review on upgrades. No credentialed Alpaca verification is claimed.
- Prefer conservative single-order execution and fail-closed bounded history over concurrent account allocation or automatic uncertain-order recovery. Use one dedicated account and ledger; external trading cannot be serialized locally. See [PAPER_TRADING.md](PAPER_TRADING.md).

## Phase 1C delivery update

Phase 1C decisions:
- Preserve original public graph/tool entry points and dynamic routing; extract only providers, prompts, state, schemas/config and budget helpers needed by this refactor.
- Preserve FMP /api/v3 mapping rather than silently migrating to stable endpoints without account verification. Official documentation confirms apikey header authentication; credentialed compatibility remains untested.
- Use HTTPX async bounded reads for FMP and urllib3 pinned-address transport for webpage reading. Both packages were already resolved; now declared directly, with no version upgrade. Requests is no longer a direct dependency because app code no longer imports it (it remains transitive).
- Change tool outputs intentionally to typed evidence/error artifacts and tools to async invocation. This fixes the market-cap error-dictionary indexing problem through a consistent contract, not a replacement of the market-cap capability.
- Keep in-memory checkpointing and sequential agent scheduling; persistent trading state and parallel research are outside Phase 1C.
- Retain partial evidence on failure and finish with incomplete/failed status. Do not let the supervisor repeatedly retry failed retrieval without a bound.
- Add --mock CLI demonstration, which selects mock model and data. It is labeled synthetic and rejects explicit telemetry activation. Default production model remains configurable OpenAI; other models can be injected through build_app.
- Treat webpage text and publication metadata as untrusted. Citation ID validation is a structural check, not a factual-proof or prompt-injection guarantee.


## Phase 1B delivery update

Phase 1B adopted uv/PEP 621 with a separate original-app lock, keeping poetry.lock unchanged as a historical artifact. Python 3.12 is the tested target. Locked framework versions are LangGraph 1.3.5, LangChain 1.7.1, core 1.9.6, langchain-openai 1.8.11 and Pydantic 2.14.4. BeautifulSoup stays 4.13.3; Relari 0.0.1 and OpenInference 0.1.35 stay at their original versions in an optional telemetry extra. Requests/certifi are now direct dependencies because the tools import them. The optional telemetry decision avoids network/export initialization during ordinary imports; dependency/import compatibility is verified, live exporter compatibility is not. No FMP endpoint changes were made.


## Current direction — Phase 1A

ADR-001 (independent final application) is superseded by the user-directed hybrid strategy. New decision: evolve apps/langgraph-fin-agent, preserve the reference app and all original financial/web capabilities. Keep dynamic structured supervision. Adapt supporting Phase 1 components selectively. Prefer uv provisionally, subject to an original-app compatibility gate including langchain, BeautifulSoup and telemetry; no package migration has occurred. Checkpoint commits/branches remain proposals requiring explicit approval.


All decisions below are proposed for Phase 1+; no application changes have been made.

| ID | Decision | Rationale and tradeoff |
|---|---|---|
| ADR-001 | Add apps/agenttrade-ai with independent dependencies | Preserve educational examples and avoid incompatible Python/framework requirements; some adapter logic will be explicitly derived rather than imported |
| ADR-002 | Keep LangGraph orchestration, split agent modules | Explicit state, routing and interrupts fit the workflow; framework API migration needs tests |
| ADR-003 | Typed provider ports and offline defaults | Deterministic tests and configurable services; modest interface overhead |
| ADR-004 | Execution and deterministic risk outside agent tools | Enforce paper-only, human approval and auditable limits regardless of model output |
| ADR-005 | Persistent approval/ledger before trading | Checkpoints alone cannot guarantee idempotent side effects; adds transactions earlier than general memory |
| ADR-006 | SQLite first, optional services incrementally | Low-friction local learning; PostgreSQL needed for broader concurrent deployment |
| ADR-007 | Research-only terminal route and bounded critic | Avoid unnecessary trading paths and runaway cost; explicit incomplete results rather than forced decisions |
| ADR-008 | Reject unknown data rather than substitute zero | Prevent misleading calculations and unsafe risk approvals |
| ADR-009 | Treat sources as untrusted, timestamped evidence | Citations and historical cutoffs support defensible research and backtests |
| ADR-010 | Establish versions through a fresh compatibility gate | Existing locks describe legacy examples, not a validated modern full-stack environment |

No unresolved choice requires Phase 0 implementation. Exact model provider, datasets, risk-limit defaults and remote deployment identity provider can be selected when the relevant phase begins. Live execution is excluded permanently, not a future enhancement.

## Phase 1 decisions implemented
- Python 3.12 only for the initial tested matrix; uv.lock isolates modern dependencies from upstream Python 3.11. Broaden interpreter support only after tests.
- Deterministic explicit task routing and a fixed acyclic graph keep the foundation inspectable; free-form model routing and parallel specialists remain Phase 3.
- Reuse upstream statement semantics and summarization role through attributed adapters instead of importing its global clients and legacy transport. No live FMP adapter is claimed.
- Mock financial data is restricted to fictional DEMO; model selection and financial provider selection are separate concerns.
- Persisted research/trade state remains deferred. Every Phase 1 call starts fresh, avoiding upstream evaluation-history contamination.
- Optional OpenAI adapter is lazy-loaded, has structured output and zero SDK retries; total graph timeout bounds async work. Factory/configuration failures return a sanitized provider_failure result.
