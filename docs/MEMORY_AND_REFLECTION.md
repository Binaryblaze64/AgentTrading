# Phase 5 persistent memory, reflections and portfolio history

Phase 5 adds opt-in persistent research sessions, scoped historical records, bounded advisory reflections and captured portfolio history. Dynamic routing and all original research capabilities remain. Phase 2 trading code, Phase 3 strategy/critic rules and Phase 4 retrieval are unchanged. No memory operation can approve an order, change risk policy, submit, cancel or reconcile a trade.

## Persistent research quickstart

From `apps/langgraph-fin-agent`:

```powershell
uv sync --locked --all-extras
uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session learning-1 --symbol DEMO --query "DEMO profile"
uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session learning-1 --symbol DEMO --query "Recall past research"
```

These are separate processes using the same saved conversation. The output prints the session and research-run IDs. Completed runs also become immutable episode records containing the question, evidence, summary, proposal/reviews when present, analyses and errors. `--memory-dir` explicitly opts in; ordinary queries and the original interactive/evaluation modes retain their prior in-memory behavior. The default owner label is the current OS username; `--memory-owner` can select another trusted local context.

`--memory-account` is a stable local namespace label, not a broker credential. Research can begin before a broker account is bound. The first portfolio or ledger observation permanently binds that namespace to one actual broker account/backend; the first ledger observation also binds one ledger path. Keep the same owner/account label and dedicated Phase 2 account/ledger throughout the workflow. A different account or ledger is rejected instead of silently mixing histories.

Historical lookup commands:

```powershell
uv run --no-sync python -m langgraph_fin_agent.memory --directory data/memory --account demo episodes
uv run --no-sync python -m langgraph_fin_agent.memory --directory data/memory --account demo show episode RUN_ID
uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session review-1 --memory-episode RUN_ID --query "Recall this past research"
```

Replace RUN_ID with the printed research-run ID, not the proposal ID. Default recall considers the latest 100 scoped episodes, optionally filtered by the current symbol, and returns at most three. `AGENTTRADE_MEMORY_RECALL_LIMIT` supports 1–5. An explicit `--memory-episode` looks up that scoped episode directly. Episode listings default to 20; repository queries support at most 100, and exact IDs can retrieve older records. This is bounded chronological episodic retrieval, not a new semantic-memory embedding system. Phase 4's document index remains the semantic retrieval source.

## Three separate persistence responsibilities

```mermaid
flowchart TD
    U[Trusted local owner/account scope] --> C[Scoped LangGraph checkpoint file]
    C --> G[Original dynamic research graph]
    G --> E[Immutable completed episode]
    E --> M[Scoped memory repository]
    L[Phase 2 approval/order ledger] -->|Explicit read-only observation| M
    B[Mock or paper account] -->|Explicit account read| P[Portfolio snapshots]
    P --> M
    M --> R[Bounded advisory reflection]
    R --> M
    M -->|Historical context only| G
```

- **Checkpoint files** preserve conversation and intermediate research graph state for restart/resume. They do not replace the execution ledger.
- **The memory repository** preserves completed research, exact observed ledger states, portfolio observations and reflections across sessions. SQLite records are scoped by owner/account and protected by application-level immutability triggers.
- **The existing Phase 2 ledger** remains the authority for risk, approvals, submission intent, order uncertainty and reconciliation. Memory observes it read-only; it never writes it or treats historical approval as a new authorization.

`data/memory/memory.sqlite` holds the scoped repository and mappings. Each scope gets a UUID-named checkpoint database in `data/memory/checkpoints/`, so identical thread IDs in different scopes do not share graph state. The repository uses schema version 1 and refuses unsupported versions. Keep the whole directory together in a backup after closing active processes. Files contain private research/account data and remain ignored by Git.

The optional `memory` extra adds `langgraph-checkpoint-sqlite` 3.2.0, `aiosqlite` 0.22.1 and transitive `sqlite-vec` 0.1.9. No existing dependency version changed. This implementation uses the official async SQLite saver; it does not add a second vector-memory index using sqlite-vec. LangGraph distinguishes [thread checkpoints from cross-thread stores](https://docs.langchain.com/oss/python/langgraph/persistence). The repository implements the latter application responsibility explicitly.

## Restart and explicit resume

To recover an unfinished research session, use its original scope, session ID, model/provider settings and retrieval configuration:

```powershell
uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session learning-1 --resume
```

A new query cannot overwrite a session with pending work. Resume it explicitly or use a new session ID. Resume does not accept a replacement question, episode selector or retrieval filters. Pending runs require the original validated settings; callers injecting custom providers/models must also preserve their compatibility.

The graph stores an absolute UTC deadline alongside its normal monotonic deadline. Loading checkpoints rebases the monotonic clock against that original expiry, including pending deadline writes. Restart cannot extend the research budget. An expired unfinished run must be replaced with a fresh session and fresh research. This relies on a correct local system clock.

Resuming an already completed checkpoint retries only idempotent archival if needed; it does not rerun research. Checkpoint and episode archival are separate transactions, so a failure between them leaves a completed checkpoint available for recovery. An in-flight model/provider call that never completed its checkpoint may run again after a crash; the graph has no execution tools, so this cannot resubmit an order.

A scoped SQLite lease prevents concurrent invocations of the same session. It lasts the configured run timeout plus 60 seconds, releases on normal exit/error/cancellation, and expires after a process crash. Wait for expiry rather than editing/deleting leases. Different sessions can run independently. This is local coordination, not a distributed lease/fencing system. Historical checkpoint-ID/namespace overrides are not exposed by the session wrapper.

Checkpoint serialization disables pickle fallback and explicitly permits the application's state-model types alongside LangGraph's safe types. This does not make files safe against their filesystem owner; use trusted local storage. Conversation checkpoints and records are retained without automatic deletion or compaction. Long conversations/corpora need an operator retention plan; no production retention service is implemented.

## Link a decision to its observed outcome

A strategy run saved with memory includes its reviewed proposal. Export it with the existing `--proposal-out` flag, then use the separate [Phase 3 handoff](MULTI_AGENT_RESEARCH.md) and [Phase 2 trading CLI](PAPER_TRADING.md). The export now also includes `research_run_id` for linkage.

After staging, rejection, execution or reconciliation, explicitly observe the ledger:

```powershell
uv run --no-sync python -m langgraph_fin_agent.memory --directory data/memory --account demo observe RUN_ID --ledger data/paper-mock.sqlite --backend mock
```

The observer opens an existing account-bound schema-v1 ledger in SQLite read-only/query-only mode. It verifies the proposal matches the archived proposal exactly and binds the memory scope to that account/backend/ledger. It records the current proposal status, last recorded order, approval decision, latest available risk/market snapshot and up to 100 recent event identifiers. Observation identity includes the ledger's audit sequence, so repeating an unchanged observation creates no duplicate.

This does not contact the broker, approve, execute or reconcile. An `unknown` ledger status stays unknown even if a broker-side fill might have occurred. A last stored order can lag that status. Use the original Phase 2 reconciliation command before observing again when appropriate. A proposal whose ledger never obtained an account binding cannot be linked through this observer. Research-only episodes need no ledger observation.

The default synthetic strategy is HOLD, so Phase 2 can record a risk rejection; reflecting on that rejection is valid. Tests separately cover approved mock BUY, fills, human rejection and uncertain execution. No credentialed paper orders were submitted during implementation.

## Portfolio observations and history

```powershell
uv run --no-sync python -m langgraph_fin_agent.memory --directory data/memory --account demo capture --backend mock --mock-db data/mock-broker.sqlite --observation-id sample-1
uv run --no-sync python -m langgraph_fin_agent.memory --directory data/memory --account demo portfolio
uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session portfolio-1 --query "Summarize portfolio history"
```

Capture is an explicit operator read, not an agent tool. The mock backend can initialize a synthetic account if its file does not exist. For a configured dedicated paper account use `--backend alpaca-paper`; the existing paper-only adapter and environment credentials apply. Capture retains account ID, observation start/end timestamps, cash, buying power, equity, positions, realized P&L and unrealized P&L. A repeated observation ID returns the stored record without polling again; use a new ID for a new observation.

Portfolio history is ordered by capture time. Future observations and cross-account/backend comparisons are rejected. Missing realized P&L from Alpaca remains null, never zero. Deterministic comparison reports equity, cash and available P&L changes. These include all activity and possible deposits/withdrawals; they are **not strategy returns or causal attribution to a trade**. Account and position reads are not a broker-atomic snapshot; the observation window makes this visible. There is no scheduler, automatic backfill, corporate-action accounting or reconstruction of snapshots that were never captured.

Portfolio_History_Agent reads only captured records. It receives no broker credentials or live broker handle. Existing Phase 2 portfolio APIs remain available and unchanged.

## Bounded reflections

```powershell
uv run --no-sync python -m langgraph_fin_agent.memory --directory data/memory --account demo reflect RUN_ID --model mock --attempts 2
uv run --no-sync python -m langgraph_fin_agent.main --mock --memory-dir data/memory --memory-account demo --session reflection-1 --memory-episode RUN_ID --query "Reflect on this research"
```

The dynamic supervisor can select Reflection_Agent, Memory_Recall_Agent or Portfolio_History_Agent when relevant, alongside every prior route. Reflection defaults to the latest matching episode unless an exact ID is supplied. Proposal reflections require an observed ledger status; research-only reflections explicitly have no trade outcome. The input includes original evidence/decision, observed market/risk context, latest outcome, up to two captured portfolio snapshots and any deterministic account change.

The strict output schema permits only summary, observations, possible mistakes, lessons, uncertainties and reference IDs. References must belong to the supplied context and include the episode. Unknown references or policy/action fields are rejected. The graph allows `AGENTTRADE_REFLECTION_ATTEMPTS` 1–3, default 2; the CLI exposes --attempts. Attempts share a total timeout. Provider failure/timeout or exhausted validation attempts produce no validated reflection. There is no unbounded self-improvement loop.

A reflection's identity is its input episode/outcome/snapshot context. Repeated requests reuse the stored reflection, and concurrent identical requests retain the first committed record. New observed outcomes or snapshots can produce a new reflection. Model versions are not part of this identity; there is no automatic re-reflection merely because a model was changed.

Reflections are advisory, uncalibrated model output. Structural citations do not prove the lessons are correct. Even a stored lesson saying to disable risk controls has no code path to apply it. Reflections cannot mutate risk limits, account bindings, execution permissions, human approvals or order state. Historical memory does not satisfy the critic's required fresh fundamental/technical/news inputs. The mock reflection is explicitly synthetic; `--model openai` sends historical context to the configured model API, which was not exercised during implementation.

## Python integration and trust boundary

Use `MemoryRepository(root, MemoryScope(owner=..., account=...))`, then `async with open_session(repository, settings, ...) as session:` and `await session.ainvoke(input, {"configurable": {"thread_id": ...}})`. Pass `None` only for explicit resume. The async context owns and closes the SQLite checkpoint connection. The existing `build_app` remains available with in-memory checkpoints and can accept an injected memory repository for historical workers.

Owner/account labels are trusted application context, not authentication. They are fixed outside user messages/model output; message fields cannot change a bound repository. A local operator with filesystem access can still select another owner label or edit files. Any future remotely exposed API must derive this scope from authenticated identity. No remote authorization service, PostgreSQL deployment or dashboard is part of Phase 5.

Records are capped at 4 MB and history reads at 100 records. Repository operations use bounded SQLite waits but are synchronous; cancellation is not hard process isolation. Database corruption/disk exhaustion can fail a memory operation. Do not delete a trading ledger, checkpoint or account binding to bypass an uncertain order or expired run. Retain existing backups and recover/research explicitly.

## Validation

The application suite passes **302 tests**, including all 263 prior tests and 39 Phase 5 cases; the reference app passes **19 tests**. Tests cover actual SQLite checkpoint reopen/resume, deadline rebasing/expiry, configuration checks, archive recovery, leases/cancellation, owner/account isolation, immutable records, ledger byte-preservation, outcome linkage, account binding, chronological snapshots, null P&L, reflection bounds/references/idempotency and continued risk/approval enforcement.

A separate multi-process CLI smoke test completed research, reopened it for recall, resumed a completed session, created an advisory reflection and captured mock portfolio history without creating an order ledger. Automated tests use synthetic data/fake models with external network guards. Live model/paper-account access and remote CI are unverified. Phase 6 now exposes these capabilities through an authenticated [backend and dashboard](BACKEND_AND_DASHBOARD.md); this guide remains the Phase 5 local CLI reference.
