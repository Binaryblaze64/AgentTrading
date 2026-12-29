# Phase 1A migration plan

## Supplied frontend design integration

Existing uncommitted Phase 6 work and all supplied design exports were preserved before edits. `.migration-backups/frontend-20261228-194447.zip` contains 104 byte-verified allowlisted files. All 10 design HTML/screenshots, 54 prior application Python files other than the two intentionally extended API modules, and the existing pyproject/uv.lock are byte-identical. The static frontend is additive and packaged in the Python wheel; no database migration, frontend runtime dependency or separate frontend server is required. Streamlit remains available; `/ui` is the new browser entry point. No commit/push. See [DESIGN_FRONTEND.md](DESIGN_FRONTEND.md).

## Phase 6 delivery update

Phase 6 began from a clean working tree. `.migration-backups/phase6-20261227-190955.zip` contains 101 allowlisted files and a base-commit manifest, byte-verified before changes. No original application modules or reference-app files were modified. Final checks verified 69 original source/reference files byte-for-byte and 16 legacy/license files against HEAD after line-ending normalization.

New api/ and dashboard modules wrap existing graph, memory, retrieval and trading services. The optional web extra adds 21 locked packages overall, with no existing version upgrades. The only prior test change increases the successful mock rewrite's time allowance from 20 ms to 1 s while retaining the 20 ms deliberate-timeout test. README, environment, CI and documentation were extended.

API storage is new and versioned separately; existing CLI storage requires no migration. Use a dedicated deployment directory with a fixed account/backend and do not run multiple API workers against it. Research interrupted by restart requires explicit resume; order reconciliation remains an explicit operator action through Phase 2. No commit, push or Phase 7 implementation. See [setup and recovery](BACKEND_AND_DASHBOARD.md).

## Phase 5 delivery update

Phase 5 was implemented after a clean baseline and a byte-verified backup of 92 allowlisted files at `.migration-backups/phase5-20261227-120104.zip`. Persistence is opt-in: ordinary queries and interactive/evaluation modes retain their prior in-memory behavior. Install the memory extra (or all extras), then select a memory directory, account namespace and session explicitly.

Added eight memory modules and two test modules; extended supervisor/state/config/mock/CLI integration without changing trading, specialist or retrieval implementations. The only dependency additions are the optional SQLite checkpoint adapter and its two dependencies. Final preservation checks found 51 protected files byte-identical to the backup and 16 legacy/license files unchanged from HEAD after line-ending normalization.

Existing trading and RAG stores require no migration. New memory stores use schema version 1 and reject unsupported versions. No automatic retention, destructive reset or remote authentication was added. See [operating and recovery instructions](MEMORY_AND_REFLECTION.md). No commit or push; Phase 6 remains unstarted.

## Phase 4 delivery update

Phase 4 extends the original package in place. The byte-verified pre-change archive `.migration-backups/phase4-20261224-112431.zip` preserves 79 allowlisted files. Baseline 208-test suite passed before changes. Existing uncommitted work and earlier archives remain intact; no commit/push/reset/source deletion occurred.

New code is isolated in rag/ plus two test modules and a synthetic relevance fixture. Graph/state/config/prompts/mock-model/main gain dynamic retrieval routing, filter state and CLI options; dependency manifest/lock add the optional rag extra; README/environment/CI and all planning docs are updated. Phase 2 trading source, Phase 3 agent modules, proposal handoff, original tools/providers, reference app, CrewAI, Swarm and LICENSE are preserved. No existing dependency version changed.

The full suite now passes 263 application and 19 reference tests. [DOCUMENT_RETRIEVAL.md](DOCUMENT_RETRIEVAL.md) documents setup, versioning, filters, ranking, citations, failure recovery and limits. Phase 5 remains unstarted. Earlier migration statuses below are historical.

## Phase 3 delivery update

Phase 3 completed in the original LangGraph app. Before changes, `.migration-backups/phase3-20261223-171657.zip` preserved 67 allowlisted files and was byte-verified; the baseline 151-test suite passed. No commit/push/reset/deletion was performed and prior uncommitted work remains intact.

The graph/config/state/prompts/mock-model/CLI evolve in place; new agents, read-only market data and explicit proposal handoff are separate modules. Original tools, financial/web providers, all nine Phase 2 trading files, reference app, pyproject.toml and uv.lock match the backup. CrewAI, Swarm, LICENSE and legacy lockfiles remain unchanged. The 208-test application suite and 19-test reference suite validate the extension. See [MULTI_AGENT_RESEARCH.md](MULTI_AGENT_RESEARCH.md); earlier migration statuses below are historical. Phase 4 is not started.

## Phase 2 delivery update

Approved Phase 2 extends the original package with new trading modules, without replacing or editing the Phase 1C research implementation. The pre-change archive `.migration-backups/phase2-20261223-114755.zip` preserves 58 allowlisted files and was byte-verified before changes. Earlier archives and all uncommitted prior work remain retained. No commit, push, reset or source deletion was performed.

Changes are the trading package, two regression test files, workspace-local test database fixture, optional Alpaca dependency and timezone data, lockfile, environment example, README, CI CLI smoke check, ignore rules and documentation. Persistence is confined to the trading lifecycle; graph checkpoint migration remains future work. The reference app, CrewAI, Swarm and LICENSE are preserved. See [PAPER_TRADING.md](PAPER_TRADING.md) for operator setup and current constraints. Earlier migration statuses below are historical; Phase 3 is not started.

## Phase 1C delivery update

Phase 1C completed after approval. Graph and tool capabilities evolved in place; Phase 1 provider/schema/configuration/test patterns were adapted rather than copying its fixed workflow. All matrix items concerning original tools, typed research state, safe provider errors, evidence summaries and bounds now have implementations and tests. Larger agent-file splits were unnecessary; graph.py remains readable and retains its original edges. No source was deleted and no commit/push occurred.

Pre-1C preservation archive: .migration-backups/phase1c-20261222-194929.zip, 46 allowlisted files with byte-for-byte verification and a base-commit manifest. Previous Phase 1B archive is retained. Reference app, CrewAI, Swarm and LICENSE remain untouched. To inspect rollback, compare affected paths to this archive; do not reset or overwrite unrelated work. Any restoration requires a reviewed file-specific operation.

Intentional changes: async tool invocation and consistent output envelopes; stricter financial input/payload checks; Decimal monetary fields; safe error codes; current-turn evidence only for summaries; missing-data failure instead of unsupported summaries; URL/network/size restrictions; per-node/run/tool/step budgets. Original names, parameters, financial operations and dynamic worker selection are retained. No live endpoint/telemetry verification is claimed.


## Phase 1B delivery update

Phase 1B approved and completed. Source-level baseline tests were added before application edits; migrated runtime tests exercise real worker graphs with fake models and HTTP. Verified local allowlist backup: .migration-backups/phase1b-20261222-194451.zip (42 files, byte-for-byte checked). No Git checkpoint commit was created. Active uv.lock resolves 72 packages; legacy poetry.lock is unchanged. The original graph remains dynamic; the Phase 1 fixed graph was not copied over it. Phase 1C work in the matrix remains pending.


## Status and governing strategy
Planning only. The new development target is `apps/langgraph-fin-agent`, evolving the original Relari financial assistant. `apps/agenttrade-ai` remains an unchanged Phase 1 reference. Phase 1B requires user approval; no source, dependencies, CI or application configuration changed in Phase 1A. The earlier independent-app decision is superseded, not erased.

## Preservation inventory
At inspection, HEAD is `bb60a37607c2cabf9a711c10b5c680f293ccce99`. The only modified tracked file is `.gitignore` (Phase 1 local-artifact exclusions). Untracked prior work consists of:
- `docs/EXISTING_ARCHITECTURE.md`, `SYSTEM_DESIGN.md`, `IMPLEMENTATION_PLAN.md`, `LEARNING_NOTES.md`, `DECISIONS.md`, `PROGRESS.md`.
- `.github/workflows/agenttrade.yml`.
- `apps/agenttrade-ai/`: README.md, .env.example, pyproject.toml, uv.lock; source files __init__.py, __main__.py, cli.py, config.py, schemas.py, providers.py, llm.py; agents/{__init__,supervisor,fundamental,summary}.py; orchestration/{__init__,state,graph}.py; tests/conftest.py and tests/test_research.py.
Ignored local virtual environment/cache files are reproducible tooling, not source backups. Original LangGraph, CrewAI, Swarm and LICENSE have no tracked changes. This phase adds MIGRATION_PLAN.md and updates the six planning documents only.

## Comparison
| Area | Original LangGraph app | Independent Phase 1 | Migration conclusion |
|---|---|---|---|
| Routing | LLM structured supervisor dynamically chooses financial/web/summary | Explicit fundamentals/overview switch | Preserve original dynamic supervisor |
| Financial tools | Quote, profile, ratios, metrics, market cap, screener, three statement types | Four statement fields, fictional DEMO only | Preserve all original capabilities; expand mocks |
| Web | URL extraction via requests/BeautifulSoup | Absent | Retain and harden extraction |
| State | Message history, next route, in-memory checkpoint | Validated request/evidence/result, events, fresh state | Combine conversation continuity with typed evidence and isolation |
| Models | Global gpt-4o-mini and import-time initialization | Lazy configurable mock/OpenAI summaries | Adapt model factory to supervisor and tool-calling workers |
| Failure handling | Exceptions become conversational text | Safe codes and total timeout | Adapt explicit errors, preserving useful partial evidence |
| Tests | Three Relari scenarios, no pytest suite | 19 offline tests | Keep scenarios and build characterization suite |
| Packaging | Poetry/Python 3.11 | uv/Python 3.12, separate lock | New original-app compatibility gate required |

Original flow: user -> structured supervisor -> financial or web ReAct worker -> supervisor again -> summarizer -> END. FINISH also invokes summarizer. Workers can be revisited; this is not a fixed financial-summary pipeline. The wrapper copies only the worker's last message to outer state. Interactive history is kept under thread `1`; evaluation reuses that same thread, which risks cross-scenario leakage.

## Original component migration matrix
Classification applies to small components, not whole-file replacement.

| Component | Class | Preserve | Change and reason |
|---|---|---|---|
| graph.py MEMBERS / conditional_map / worker-return edges | REUSE | Names, dynamic choice, delegation, FINISH-to-summary behavior | Add tests before moving any code |
| supervisor_agent / RouteResponse | REFACTOR | Prompt + structured route model | Explicit allowed routes, async model call, normalize output to state update, validate failures and budget |
| Financial_Data_Agent prompt and seven-tool inventory | REUSE | Raw data retrieval role, all capabilities | Add provenance/missing-data guidance without narrowing tools |
| financial/web create_react_agent calls | MIGRATE | Model-tool loops and agent roles | Move deprecated constructor/state_modifier usage to supported create_agent/system_prompt after compatibility tests |
| Web_Research_Agent prompt | REFACTOR | Read supplied URLs | Treat page contents as evidence; explicitly not search |
| output_summarizing_node and prompt | REFACTOR | Final synthesis, readable tables | Remove nonexistent Calculator Agent; typed citations/limitations and missing-data handling |
| AgentState / message reducer | REFACTOR | Conversation messages and routing | Add validated evidence, errors and counters; test message-ID reducer semantics before changing operator.add |
| agent_node wrapper | REFACTOR | Named worker outputs | Preserve evidence/tool references; sanitize failures separately from evidence |
| build_workflow / build_app | REFACTOR | StateGraph and original conditional edges | Inject model/tools/checkpointer; keep graph.py facade initially; bounded supervisor and worker steps plus timeout |
| Global LLM and environment mutation | REPLACE | Configurable model capability | Replace import-time global side effects with explicit factory; technically needed for offline tests/config isolation |
| main.py interactive CLI | REFACTOR | finchat --interactive and conversational continuity | Unique session IDs, explicit config/client initialization, safe errors |
| main.py evaluation runner | REFACTOR | --eval intent and existing scenarios | Fresh thread per scenario; optional telemetry boundary; resolve data path independent of cwd |
| specifications.py scenario definitions / specifications.json | REUSE | Tesla, Nike/Adidas, debt/equity requirements | Preserve source and serialized cases |
| specifications.py import-time save | REFACTOR | Specification export ability | Explicit entry point avoids writing files during imports |
| _fmp_request | REFACTOR | Financial-provider requests | Validated transport, timeouts, bounded retries for transient read failures, redaction, consistent error contract |
| get_stock_price / get_company_profile | REFACTOR | Quote/profile tool names and arguments | Validate payload shape; preserve nulls, timestamps and source |
| get_financial_ratios / get_key_metrics | REFACTOR | Period argument and returned records | Validate period/records and use provider boundary |
| generate_single_line_item_query | REFACTOR | Income/balance/cash-flow, annual/quarter | Preserve all statement fields/periods; no four-field-only projection |
| get_market_cap | REFACTOR | Market-cap lookup | Fix error-dictionary indexing; structured missing/error handling |
| get_stock_screener | REUSE / REFACTOR | Existing snake-to-camel filter mapping | Validate filter bounds and provider contract; preserve every filter |
| read_webpage HTML cleanup | REUSE | Remove script/style, readable text | Characterize extraction output before transport changes |
| read_webpage network and return contract | REFACTOR | Page-reading capability | HTTP(S) policy, private-network/redirect controls, streaming byte cap, timeout, attribution and unknown publication dates |
| pyproject.toml / poetry.lock | MIGRATE | Package name, authors, finchat entry point and reproducible dependencies | uv/PEP 621 candidate; retain legacy lock as historical artifact until explicitly retired |
| README / .env.example | REFACTOR | Upstream attribution and documented entry points | Explain modern install, offline/live modes and compatibility limits; no secrets |
| LICENSE | REUSE | MIT notice, copyright 2024 Relari.ai | Preserve verbatim |

## Phase 1 reuse matrix
| Component | Class | Destination / adaptation |
|---|---|---|
| schemas.Contract, Money and aware timestamps | REUSE | Original package schemas; Decimal and null safeguards |
| UserRequest | REFACTOR | Permit original free-text, multi-company and URL questions; do not force a single symbol or task switch |
| FundamentalAnalysis | REFACTOR | Evidence type seed, not a replacement for profiles/ratios/statements/screener results |
| ResearchSummary / ResearchResult | REFACTOR | Add citation IDs, partial status, stage errors; current structured output validates shape only |
| FinancialProvider Protocol | REFACTOR | Expand from fundamentals-only to the original tool surface |
| parse_statement | REFACTOR | Retain null/zero validation; map full statement families and verified provider provenance |
| MockFinancialProvider | REFACTOR | Keep DEMO fixture; add deterministic fixtures for every original tool and failures |
| Settings / lazy model construction | REFACTOR | Reuse configuration validation; support structured routing, worker tool calling and summaries |
| MockSummaryModel | REFACTOR | Its fixed synthetic/missing-cash-flow wording fits only current fixture; generalize from evidence metadata |
| run_research timeout / sanitized failures | REUSE / REFACTOR | Total timeout plus per-stage budgets; retain partial evidence and safe stage diagnostics |
| Phase 1 graph and supervisor | REUSE as reference only | Do not migrate fixed route/topology over original dynamic graph |
| Events reducer and dependency injection | REUSE | Observable execution and injectable model/provider boundaries |
| 19 pytest cases / conftest.py | REFACTOR | Preserve reference tests; adapt validation/error cases, replace fixed-route assertions with dynamic supervisor sequences |
| CI and uv lock | REFACTOR / MIGRATE | Keep reference job; add original-app job after independent resolution, include HTML/telemetry requirements |
| CLI | REUSE as reference only | Preserve original interactive/eval interfaces rather than replacing with DEMO-only CLI |
| Budgets, evidence citations, web access policy | NEW | Missing requirements implemented incrementally in original app |

No entire existing module needs replacement. All seven financial tool capabilities, webpage extraction, four agent roles, dynamic topology and evaluation scenarios are realistic preservation targets. Their interfaces and internals need changes; source inspection does not justify a precise reuse percentage or prove live behavior.

## Dependency strategy and findings
Original constraints: Python ^3.11,<3.12; LangGraph ^0.2.45 locked 0.2.76; langchain-openai ^0.2.8 locked 0.2.14; langchain-core 0.3.43; Pydantic 2.10.6; BeautifulSoup 4.13.3; relari-otel 0.0.1; OpenInference instrumentation 0.1.35. Phase 1 locks Python 3.12-compatible LangGraph 1.3.5, langchain-core 1.9.6, langchain-openai 1.8.11 and Pydantic 2.14.4. These are candidate starting versions, not a validated original-app selection.

The original langchain-openai requires core <0.4 and OpenAI <2, incompatible with simply mixing in Phase 1 core/SDK versions. Its LangGraph also constrains core <0.4. Upgrade the coherent framework group together, not one dependency alone. Phase 1 does not directly supply BeautifulSoup, relari-otel or OpenInference. Retain parsing and evaluate telemetry imports/behavior independently. Relari compatibility is unknown, not proven broken; if incompatible, isolate it behind an optional integration and preserve fixtures/legacy environment rather than silently removing evaluation.

Official [LangGraph migration guidance](https://docs.langchain.com/oss/python/migrate/langgraph-v1) deprecates create_react_agent and shows create_agent with system_prompt. This requires the additional langchain package. [LangChain migration guidance](https://docs.langchain.com/oss/python/migrate/langchain-v1) also covers prompt, state, streaming and output changes. Test tool-message propagation and streamed output, not just imports. The existing state_modifier call must be migrated explicitly.

Prefer uv because it is installed and Phase 1 already demonstrates isolated reproducible environments. This is a tooling simplification, not a reason to rewrite agents. Keep package import path and finchat command. In 1B resolve a separate original-app lock, install, check direct dependencies, import all modules without network, compile actual worker graphs and exercise tool calls with fake models. Do not copy uv.lock or declare compatibility before those checks. Keep old poetry.lock for historical recovery, clearly label which lock is active, and avoid two competing install instructions.

Current [FMP documentation](https://site.financialmodelingprep.com/developer/docs) publishes stable endpoints while original code uses /api/v3. No endpoint is changed in 1A. Before changing any mapping, record each tool's current/documented endpoint, parameters, response fields, timestamp semantics and entitlement needs; use captured or synthetic contract fixtures. Credentialed provider verification remains separate and has not occurred. Preserve capability even where transport paths change; never infer publication time from fetch time. urllib cafile usage also needs modernization for future interpreter compatibility.

## Target architecture and migration sequence
Initially retain graph.py, tools.py, main.py and specifications.py in place. Add only configuration, schemas, provider modules and tests needed by the current change. Later extract agents and orchestration behind compatible graph.py imports. Do not create both tools.py and a tools/ package simultaneously.

```mermaid
flowchart TD
 U[Existing CLI / evaluation] --> S[Dynamic structured supervisor]
 S --> F[Existing financial worker]
 S --> W[Existing webpage worker]
 F --> S
 W --> S
 S -->|FINISH or summarize| R[Evidence-based summarizer]
 R --> E[END]
 S -->|Invalid route / budget exhausted| X[Explicit incomplete or failed result]
 F --> P[Injected financial provider: FMP or mock]
 W --> B[Bounded webpage reader]
```

1. **1A:** inventory, preservation proposal, component matrix and documentation (this phase).
2. **1B baseline:** after approval, characterize original source under isolated legacy dependencies where available. Mock models/HTTP/telemetry; no network. If legacy setup is unavailable, report it and use source-level characterization without claiming runtime parity.
3. **1B modernization:** add explicit construction seams; change one framework/API group at a time, preserve topology/tool names; resolve new dependencies and compile real worker graphs with scripted tool-call models. No broad file moves.
4. **1C providers/state:** adapt validated evidence, mocks and safe transport, then state, citation/error handling and session isolation. Keep sequential dynamic routing; bound worker loops as well as supervisor loops.
5. **1C modularization:** extract only stable tested responsibilities, retain compatibility imports/CLI and rerun suite after each step.
6. **Phase 2+ later:** paper-only execution/risk/approval and all master-prompt constraints remain. No brokers, orders, RAG, sentiment or dashboard in this migration.

## Regression strategy
| Area | Baseline characterization | Intended new acceptance |
|---|---|---|
| Supervisor | Script financial -> web -> FINISH; web-first; summary-direct | Same dynamic choices; invalid route rejected; bounded repeated delegation |
| Tools | All seven names, arguments, statement variants, filters | Validated results, null/zero distinctions, shape errors, mock/FMP parity |
| Web | Script/style removal, whitespace, current output cap | Byte-limited response, timeout, redirect/private-IP denial, provenance; missing publication time remains null |
| Summary | All gathered data reaches final node, FINISH summarizes | Structured summary with evidence citations, unavailable-data disclosure; no calculator reference |
| State | Worker result accumulation and interactive continuity | Per-session history retained; different sessions/eval scenarios isolated; evidence not overwritten |
| Errors | Capture current error-as-text and market-cap error bug | Explicit safe errors; no credential strings; no treating error text as fact |
| Agent construction | Imports, compiled nodes, tool-call round trip | Actual migrated worker graph executes fake tool call/result/answer cycle |
| Timeout/termination | Framework recursion behavior | Separate whole-run, supervisor, model and tool budgets; deterministic failure |
| Evaluation | Three original scenario definitions | Same definitions, fresh thread IDs and optional telemetry behavior tested |

Tests must patch SDK transports and block external network (allow asyncio loopback only as needed). Adapt Phase 1 tests rather than treating them as original-app coverage. Do not freeze known bugs as desired behavior: mark baseline defects and write explicit corrected expectations. Run reference tests as a preservation check. Live FMP/OpenAI behavior remains unverified unless separately exercised and reported. No tests may submit external orders.

## Safe checkpoint and rollback proposal
Before 1B, review the full tracked AND untracked inventory and exclude credentials, .venv, caches, logs and generated data. Preferred checkpoint, only with explicit approval: create a codex/ migration branch and commit a reviewed allowlist of Phase 0/1 files plus planning docs; record commit ID. A branch alone preserves no uncommitted files. Never use broad git add or reset/clean commands as a shortcut.

Alternative before source edits: create a timestamped local backup outside edited paths using an explicit allowlist of original LangGraph files, Phase 1 sources/tests/manifests/lock, CI, docs, .gitignore and LICENSE; include Git status and base commit in a manifest. Verify file count and byte-for-byte comparisons. A tracked diff alone omits untracked work. Backup is proposed, not created during 1A. Keep .env/secrets out of portable archives.

For a failed step, stop, retain diagnostic changes and compare with the checkpoint. With approval, restore only that step's affected files from the verified snapshot, or revert an approved migration commit. Never overwrite unrelated changes, delete the reference app, or reset the working tree. Restore the matching dependency manifest and lock together and re-run baseline checks. Each migration step should be independently reviewable.

## Risks and expected behavior changes
Dynamic routing can loop: add budgets, not fixed routing. Framework upgrades can alter worker message contracts: fake tool-call regression tests. New schemas can accidentally discard original fields: fixtures cover full provider capabilities. New web protections intentionally reject unsafe URLs and oversized pages. Publication time may be unknown: preserve null, separate fetched_at. Stronger errors may produce explicit incomplete results instead of plausible summaries. Interactive history stays within a session; evaluation history no longer leaks. CLI output may gain structured citations while keeping readable final text. Telemetry becomes explicit and potentially optional, with compatibility documented before any downgrade of capability.

Preserve MIT notices and describe the result as an extension and modernization of Relari.ai agent-examples. New adapters, validation and tests are new contributions; inherited topology, prompts and tools retain attribution.


## Phase 1C source verification references
Current [FMP API documentation](https://site.financialmodelingprep.com/developer/docs) documents header authentication and the stable endpoint family. The adapter retains the legacy paths below; no live account probe was performed:

| Existing capability | Retained path under /api/v3 |
|---|---|
| Quote | quote-short/{symbol} |
| Company profile | profile/{symbol} |
| Ratios / metrics | ratios/{symbol}, key-metrics/{symbol} with period |
| Market capitalization | market-capitalization/{symbol} |
| Screening | stock-screener with all original camelCase filters |
| Statements | income-statement/{symbol}, balance-sheet-statement/{symbol}, cash-flow-statement/{symbol} with annual/quarter period |

The webpage connection uses the custom hostname/address separation and streaming approach described in [urllib3 advanced usage](https://urllib3.readthedocs.io/en/stable/advanced-usage.html). Tools retain their callable schema and use the content/artifact boundary supported by the installed LangChain tool API; see [LangChain tools](https://docs.langchain.com/oss/python/langchain/tools). These documentation checks guide implementation; offline transport tests do not establish live service compatibility.
