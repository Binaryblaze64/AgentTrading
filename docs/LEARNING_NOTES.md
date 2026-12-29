# Learning notes

## Supplied frontend design integration

Trace the browser modules from screen rendering through client.request to the unchanged application/trading services. Study same-origin hosting, bearer-header authorization, safe HTML escaping/CSP, idempotent request identifiers, paginated record selection and component cleanup on route changes. The perspective canvas is presentation, not an AI model or a semantic-distance computation. The browser smoke test verifies that an approval changes the ledger without submitting an order, then separately exercises execution against a disposable mock account. Commands and screenshots: [DESIGN_FRONTEND.md](DESIGN_FRONTEND.md).

## Phase 6 delivery update

Study the application-service pattern by tracing dashboard.api -> FastAPI dependency checks -> ApplicationService -> the existing graph or ExecutionService. The browser's selected role is never trusted; the bearer credential determines the actor and permissions at the server.

Compare three IDs: request envelope/run, conversation/session, and completed research episode. Then inspect store.py idempotency, process restart recovery and Phase 5 resume semantics. Observe how a stream reconnect uses event sequence IDs without restarting the underlying job. Progress events contain names/status/timing rather than private reasoning or raw callback payloads.

Exercise the approval workflow using a mock proposal: stage, inspect risk and critic context, approve, then execute separately. Try human rejection, kill switch, expiry and repeated execution. TestClient verifies the real service boundary; Streamlit AppTest checks action gating; browser screenshots verify actual rendering. The [Phase 6 guide](BACKEND_AND_DASHBOARD.md) supplies commands, diagrams, screenshots and official references. Next study area is reproducible evaluation/backtesting, only after Phase 7 approval.

## Phase 5 delivery update

Study checkpointing versus business records: a checkpoint resumes computation, an episode explains completed research, and the trading ledger controls order lifecycle. Trace a run through memory/runtime.py, repository.py and observations.py to see these boundaries.

Practice restarting an interrupted session, rejecting a second concurrent writer, and recovering an archive after a completed checkpoint. Then inspect how reflection.py bounds attempts, validates references and deduplicates context. Compare captured cash/equity changes with realized/unrealized P&L; missing P&L must stay unknown, and account changes do not establish strategy returns.

The 39 Phase 5 tests demonstrate isolation, immutability, deadline recovery and the separation between advisory memory and deterministic trading safeguards. Local scope labels are not authentication, and citation validity does not prove a reflection is factually correct. Follow the runnable exercises in [the memory guide](MEMORY_AND_REFLECTION.md).

## Phase 4 delivery update

Hybrid retrieval combines complementary failure modes: lexical matching can find an exact covenant code that an embedding misses, while dense search can match liquidity to cash reserves without shared words. RRF uses each result's position, not its raw score, because BM25 and cosine scores do not share a meaningful scale. The small labeled fixture deliberately includes one match unique to each branch.

Filters belong before ranking. Retrieving a small top-k then filtering can discard eligible evidence that never entered the candidate list. Both implemented branches instead receive the same visible/eligible IDs. Version selection also precedes metadata filters: a newer version without an old tag must not cause the old version to reappear.

Two storage systems do not share a transaction. Vector upsert can succeed even when publication fails. Treating SQLite as the publication authority and filtering every vector lookup by committed IDs makes these orphans invisible. Missing canonical vectors are a detectable incomplete index, rather than silently claiming a complete hybrid search.

Chunk citations identify an immutable extracted-text span. Overlap helps continuity but can repeat evidence, and character windows can split tables/sentences. PDF page offsets describe extracted text, not visual coordinates. These details matter when a human checks a generated statement against its actual source.

Query rewriting is bounded search expansion, not authorization. Original text stays in the search and caller filters stay outside model output. The model can still choose a poor paraphrase; a four-query synthetic test validates mechanics, not financial-domain quality or profitability. Broader model/retrieval evaluation remains future work.

## Phase 3 delivery update

Parallel analysis requires an explicit join contract. Waiting for all possible workers can hang when the supervisor selects only one. Here the coordinator builds the exact selected task list, gathers those results, and merges once; workers never write shared evidence concurrently. A barrier-based test proves both selected workers start before either finishes, while singleton tests prove the other worker is never called.

The generator-critic pattern is not a safety authority. The model critiques claims and conflicts; code independently checks source membership, completeness, freshness and revision limits. An accepted draft still has no execution permission. The integration test stages it as pending, proves execution does nothing before approval, then uses Phase 2's explicit human decision before a mock fill.

Technical numbers belong in deterministic functions with documented conventions. EMA seeding, Wilder RSI warm-up and sample-versus-population volatility choices change outputs. Linear, flat, falling and alternating-price fixtures make those choices testable. The model interprets calculated values; its narrative remains an unverified interpretation.

A daily bar timestamp identifies its start, not when the complete day's values became available. The data adapter conservatively waits until the next New York midnight. Likewise a news article's earlier publication timestamp cannot justify using a revision made after the cutoff. These checks prevent specific future-data mistakes but do not reconstruct historical point-in-time fundamentals/news; backtesting remains a separate phase.

## Phase 2 delivery update

Human approval is a durable authorization record, not a boolean in conversation state. It identifies the exact proposal, actor, decision and expiry. Execution must recheck that record and fresh risk because approval does not freeze prices, cash or account state. Frozen validated models and Decimal amounts make these contracts explicit.

An order timeout does not mean the order failed. Persisting intent before the HTTP request gives recovery a stable client order ID. Reconciliation asks what happened; resubmission would create a second side effect. Even a missing lookup result cannot prove an ambiguous request will never appear, so this implementation keeps it unknown and blocks further orders.

SQLite serializes local state changes but cannot make a database transaction and a broker request atomic. A crash after broker acceptance leaves a recoverable submitting intent. Holding the final write lock prevents a competing local execution or kill-switch change from interleaving with the final gate, while documented request timeouts bound individual network waits. External account users remain outside this protection.

The separate mock broker database tests the same failure boundary: broker acceptance may persist even when the execution service sees an error. Tests cover restart, partial fills, concurrency and ambiguous responses. Fake HTTP tests also exercise the actual Alpaca SDK request shape and disabled retry behavior; they do not establish real account entitlements or service availability.

## Phase 1C delivery update

Phase 1C applies the adapter pattern without replacing agent capabilities. Before, a tool made its own network request and sometimes returned a list, dictionary or error string. Now the same named tool delegates to a provider and returns ToolOutcome(evidence=...) or ToolOutcome(error=...). FMP, fixtures and webpage readers can be tested independently. Credentials stay in the provider, outside tool parameters and graph state.

The original worker wrapper forwarded its last model message as truth. Now it collects validated ToolMessage artifacts and records evidence separately; model-generated prose cannot invent an evidence object. The summarizer must cite those IDs. This verifies citation membership, not that every sentence is factually supported: model grounding still requires later evaluation.

The original supervisor remains dynamic. A decision budget is a guard around its choices, not a hardcoded financial-then-summary route. A context-local mutable tool budget prevents one model reply with many parallel tool calls from evading the worker graph-step limit; each worker/session receives its own budget. The mock model is explicitly deterministic demo logic, not the production supervisor.

Per-turn state reset prevents historical evidence from silently supporting a new answer, while add_messages preserves conversational continuity. Decimal conversion preserves monetary precision; null never becomes zero. Publication time and retrieval time answer different questions and must not be conflated.

DNS checking alone is insufficient if the HTTP client resolves the host again. The reader therefore connects to the checked public address while verifying TLS for the original hostname and retaining its Host header. Redirect targets repeat this check. Blocking OS operations still require operational isolation for stronger cancellation; this limitation is documented rather than claimed solved.


## Phase 1B delivery update

Dependency migration did not require replacing dynamic delegation. Before: create_react_agent(LLM, tools=..., state_modifier=prompt) at import time. After: create_agent(model, tools=..., system_prompt=prompt) inside build_workflow. The same supervisor conditional edges and worker-return edges remain. Injecting a scripted BaseChatModel lets the real worker execute a tool call, consume a ToolMessage and return an answer. This tests more than graph compilation. Source characterization preceded source changes; no legacy Python 3.11 runtime parity is claimed. Explicit initialization also makes CLI help and imports work without credentials or telemetry export.


## Current direction — Phase 1A

The original supervisor chooses its next worker from evidence; Phase 1 chooses from a fixed task field. These are different capabilities. Evolutionary refactoring retains the original dynamic graph while changing construction and transport boundaries. Dependency injection lets fake models exercise the same delegation/tool loop. Characterization tests first record observable behavior; known defects receive explicit corrected expectations rather than becoming permanent contracts. Reuse is measured by preserved capabilities, not guessed percentages.


## Phase 0: what this code teaches
A supervisor chooses a worker; a worker's ReAct loop chooses tools. These are separate levels of control. In the current code, all research is sequential despite use of async APIs. Concurrency requires explicit fan-out and a join that handles only selected tasks.

TypedDict describes graph shape; it does not validate incoming financial payloads at runtime. Pydantic schemas validate boundaries. Reducers decide how parallel updates combine; disjoint result fields avoid accidental overwrites. Appending messages is useful for conversation, but not a complete audit ledger.

A checkpoint resumes computation. A durable order ledger records external intent and outcome. Because a process can crash after a broker accepted an order but before local acknowledgement, retries need reconciliation and stable IDs. Human approval must refer to an immutable proposal and fresh risk assessment.

The generator-critic pattern can improve evidence quality but cannot grant execution permission. Deterministic risk is an ordinary service, not another model vote. Confidence labels are not calibrated probabilities.

Ports and adapters separate domain intent from FMP, Alpaca and mock implementations. Reusing existing tool semantics preserves useful work while correcting transport and validation issues in the new application.

Orchestration controls workflow. Tool calling invokes a function. MCP standardizes exposing tools/resources to clients. Agent-to-agent communication exchanges tasks/results between agents; it does not require MCP or distributed infrastructure. Here, typed graph state suffices initially.

RAG retrieves evidence rather than making it authoritative. Hybrid search combines lexical and semantic signals; RRF combines ranks without requiring comparable score scales. Publication time is critical for avoiding future-data leakage.

## Files and responsibilities
EXISTING_ARCHITECTURE is the evidence-backed baseline. SYSTEM_DESIGN describes component contracts and execution flow. DECISIONS explains tradeoffs. IMPLEMENTATION_PLAN orders delivery and gates. PROGRESS records what actually ran. These documents deliberately distinguish proposed functionality from observed code.

## Verification lesson
Parsing source confirms syntax, not imports, credentials, graph behavior or financial correctness. A lockfile confirms recorded versions, not successful installation. The current review does not establish production readiness or profitability.

## Phase 1: executable foundation
The provider Protocol is a port; MockFinancialProvider is an adapter. SummaryModel separates model access from orchestration. Dependency injection lets tests exercise failures without network calls. Pydantic validates external records; Decimal preserves money values and null remains distinct from zero. Each graph node returns only its owned fields; the events reducer appends observable status without revealing private model reasoning.

The supervisor selects fundamental retrieval or a capability overview from the explicit task field. Fundamental evidence goes to a separate summary node, then END. Acyclic control flow supplies termination independently of the LLM. Fresh state makes runs isolated. Synthetic mode is deterministic code and is explicitly not presented as an LLM.

Testing found that Windows asyncio uses loopback sockets internally: external-network blocking must permit that runtime mechanism. The generated executable was blocked by local application control, so the documented module entry point uses the same Python environment directly.
