# Incremental implementation plan

## Supplied frontend design integration

User-requested frontend design integration is complete as a Phase 6 extension. Paper Terminal, AI Research, spatial Agent Studio, RAG & Memory and Risk Engine are implemented, with Portfolio/Human Approvals in the same visual language. Actual API workflows are connected; the original Streamlit client remains. Verification: 352 application tests, 19 reference tests, five dependency-free JavaScript tests, real browser workflow and all-seven-screen mobile checks. No Phase 7 implementation, commit or push. See [DESIGN_FRONTEND.md](DESIGN_FRONTEND.md).

## Phase 6 delivery update

Approved Phase 6 is complete: FastAPI endpoints with authentication/roles/validation/pagination, durable observable research, streaming activity, document ingestion, persistent memory access, portfolio/history and explicit human review; Streamlit portfolio/research/approval/history screens with actual browser screenshots. Dynamic routing, all tools, persistent memory and trading safeguards are preserved. No commit or push; Phase 7 has not started.

Acceptance: **342 application tests passed** (302 prior plus 40 new), **19 reference tests passed**, actual Edge/HTTP dashboard smoke passed without submitting orders, and lint/format/dependency/preservation checks passed. One pre-existing 20 ms success-path test budget was made realistic while retaining its separate timeout assertion. See the [Phase 6 runbook](BACKEND_AND_DASHBOARD.md) for commands and limits. Earlier phase statuses below are historical.

## Phase 5 delivery update

Approved Phase 5 scope is complete: persistent research sessions, immutable scoped episodes, read-only outcome linkage, captured portfolio history, deterministic account-change summaries and bounded advisory reflections. Dynamic routing, all existing tools and Phase 2 safeguards are preserved. Phase 6 has not started; no commit or push.

Acceptance: 302 application tests pass, including 39 new Phase 5 cases and all 263 previous tests; 19 reference-app tests pass. Tests cover restart/resume, absolute deadlines, scope isolation, concurrent leases, archival recovery, immutable records, outcome bindings, unknown P&L, bounded reflections and unchanged trading authority. A multi-process mock CLI smoke exercised persistence, recall, resume, reflection and capture. See [Phase 5 runbook](MEMORY_AND_REFLECTION.md). Earlier entries below are historical.

## Phase 4 delivery update

Approved Phase 4 scope is complete: document ingestion, configurable chunking/metadata, persistent hybrid sparse/dense retrieval, explicit RRF, traceable citations, caller-owned metadata/cutoff filters and bounded query rewriting. Qdrant local mode follows the preferred vector-store direction; SQLite owns canonical versions. Dynamic supervisor routing, all previous tools and trading safeguards are preserved. Optional cross-encoder reranking and remote deployment are not included in this scope.

Acceptance: 263 application tests pass (55 new plus 208 prior), with 19 reference-app tests passing. Coverage includes extraction/span correctness, relevance fixtures, restart/version behavior, pre-ranking filters, publication/availability cutoffs, interrupted indexing, rewrite fallback, citation/injection boundaries and shared deadlines. Synthetic top-1 fixture result is 4/4, not a real-world model benchmark. No credentialed APIs or remote CI were exercised. Phase 5 is not started; no commit or push. See [DOCUMENT_RETRIEVAL.md](DOCUMENT_RETRIEVAL.md) for runnable commands and limits; earlier statuses below are historical.

## Phase 3 delivery update

Approved Phase 3 is complete: separate technical, news, strategy and critic modules; deterministic SMA/EMA/RSI/volume/volatility; source-linked sentiment and freshness; dynamic specialist routing; selected-task concurrent joins; bounded generator/critic revisions; and explicit staging into unchanged Phase 2 risk/human review. No Phase 4 work, commit or push.

Acceptance gate: 208 application tests pass (57 Phase 3 plus all 151 prior regressions), with 19 reference tests passing. Numeric fixtures, selected-only and truly concurrent joins, partial failure/timeouts, malformed/future/stale inputs, revision feedback/caps, unsupported proposals, session isolation and Phase 2 enforcement are covered. The offline demo is synthetic HOLD; tests additionally exercise approved mock BUY. Live model/provider compatibility and remote CI remain unverified. Next phase is advanced RAG only after separate authorization. Earlier roadmap statuses remain historical records.

## Phase 2 delivery update

Phase 2 is complete: persistent mock broker, optional paper-only Alpaca adapter, deterministic risk policy, durable human approvals, safe execution/reconciliation and operator documentation. Proposals are human-authored or supplied through the validated service interface; strategy generation remains Phase 3. Dynamic routing and existing research tools remain intact.

Acceptance verification: 151 original-app tests passed, including 64 trading/adapter cases and the 87 research regressions; all 19 reference-app tests passed. Coverage includes risk rejection, human rejection, approval expiry, restart, duplicate/concurrent execution, partial fills, cancellation, ambiguous responses, kill-switch changes and paper HTTP restrictions. SDK tests use fake transports; live Alpaca behavior and remote CI remain unverified. No commit or push. Phase 3 has not started and requires separate authorization. The roadmap below is retained as historical planning.

## Phase 1C delivery update

Phase 1C completed in the original LangGraph app: validated schemas/settings; full-capability financial provider protocol, FMP/mock adapters; bounded webpage reading; async tool artifacts; typed state; structured summary/citation validation; safe errors and budgets; CLI offline demonstration; regression coverage. Reference Phase 1 app remains unchanged. No Phase 2 implementation began.

Next recommended work, only after separate approval: mock broker and paper-only boundary, deterministic risk, persistent proposal/approval ledger and safe reconciliation. Resolve any account-specific FMP endpoint availability before relying on live research. Production isolation, persistent memory, UI and advanced agents remain on the original roadmap. Historical Phase 1B limitations below are superseded only where this update explicitly reports delivered behavior.


## Phase 1B delivery update

Phase 1B complete. Next is Phase 1C only after authorization: provider abstractions and transport hardening, typed evidence, bounded execution and safe error propagation, followed by justified modularization. Phase 2 is still deferred. The independent Phase 1 reference remains unchanged. CI now includes an original-app job as well as the reference job; remote CI has not run.


## Current direction — Phase 1A

The active roadmap is 1A migration planning (complete), 1B dependency modernization and characterization tests (approval required), 1C incremental provider/state/agent refactoring, then Phase 2 and later master-plan features. The completed independent Phase 1 is preserved as historical work and a reference. Earlier statements recommending Phase 2 immediately or a separate final application are superseded. See MIGRATION_PLAN.md for gates and rollback.


Phase 0 is complete as a documentation review. Phase 1 was approved and is now complete; see delivery status below. Estimates below are planning ranges for one developer learning alongside implementation, not delivery promises; provider access and integration failures can extend them. Expect roughly 10–18 developer-weeks for the complete scope.

| Phase | Deliverable and pattern | Acceptance gate | Estimate |
|---|---|---|---|
| 0 | Repository analysis and design | Source review, static checks, six docs | Complete |
| 1 | Separate package, provider interfaces, mock fixtures, schemas, configurable LLM factory, initial research graph; adapter pattern | Isolated lock/install; routing, parsing, null handling, state updates and research-only offline tests | 1–2 weeks |
| 2 | Mock broker, paper-only Alpaca adapter, deterministic risk, persistent approvals/checkpoints and order ledger; state machine | Risk matrix, rejection, human rejection, approved mock fill, stale approval, concurrent/duplicate execution, ambiguous timeout/reconciliation and paper enforcement tests | 2–3 weeks |
| 3 | Separate technical/news/strategy/critic modules; fan-out/fan-in and generator-critic | Indicator reference fixtures, selected-task join, timeout/failure behavior, bounded revisions and unsupported-proposal rejection | 1–2 weeks |
| 4 | Ingestion, sparse/dense hybrid retrieval, RRF, citations, filters, rewriting; retrieval-augmented generation | Retrieval relevance/citation datasets, cutoff and injection-boundary tests; optional reranker comparison | 1–2 weeks |
| 5 | Long-term/episodic memory, reflections and portfolio history; repository pattern | Restart recovery, ownership isolation, outcome linkage and policy immutability | 1 week |
| 6 | FastAPI and Streamlit; application service boundary | Endpoint validation/auth/pagination tests; approval workflow and observable progress; actual dashboard screenshots | 1–2 weeks |
| 7 | Historical backtests, baselines, Langfuse, evaluation/ablations; controlled experiment | Leakage tests, hand-checkable accounting, reproducible metrics and actual comparison reports | 1–3 weeks |
| 8 | Optional PostgreSQL/Redis/Qdrant deployment, Docker, MCP read tools and release docs | Migration/recovery tests, container smoke tests, external-network-blocked CI and security/release review | 2–3 weeks |

## Sequencing details
Phase 1 first resolves a new supported Python/dependency matrix independently of upstream; do not upgrade all examples together. Select exact versions only after resolver and import/graph smoke checks. Reuse financial tool behavior through a new provider adapter and attributed prompts. Mock data is visibly synthetic fixture data. No broker submission path exists in Phase 1.

Phase 2 needs persistent storage before human approval, even though broader memory work is Phase 5. A minimal validated proposal producer is sufficient until the Phase 3 strategy agent. Add pytest/lint CI with the new app early; expand production checks in Phase 8. Authentication must ship with any remotely exposed API, not wait until Phase 8. Qdrant may be introduced in Phase 4 while deployment hardening remains Phase 8.

## Required end-to-end suite
Research-only completion; successful proposal; risk rejection; human rejection; human-approved mock execution; external data failure; duplicate execution attempt. Extend with restart during submission, partial fills, changed proposal, expired approval and simultaneous approvals. No automated test may contact an external broker for submission; transport fakes and network blocking enforce this.

## Reporting and documentation gate for every phase
Update EXISTING_ARCHITECTURE only for changed understanding of upstream. Update SYSTEM_DESIGN, DECISIONS, LEARNING_NOTES, IMPLEMENTATION_PLAN and PROGRESS with actual behavior. Report files changed, patterns, execution flow, runnable commands, exact test results, limitations and next steps. Do not claim absent features work. No push or publication without explicit approval.

## Release backlog
Professional new-app README, attribution, architecture, setup and environment templates, mock quickstart, paper setup, examples, API docs, evaluation methodology, limitations and screenshots. Preserve upstream notices. Add data/log/checkpoint ignore rules, dependency/data license review and secret checks before any release. No profitability claims without reproducible evidence.

## Phase 1 delivery status
Phase 1 was approved and implemented. The separate package, resolved lock, offline graph, typed contracts, mock data, configurable summary model and tests are complete. Scope is fundamental research and overview routing; no live financial data or trading features. CI is defined but has not run on GitHub. Phase 2 has not started and requires separate authorization under the current Phase 1-only instruction.
