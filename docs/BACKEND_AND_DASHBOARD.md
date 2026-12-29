# Phase 6: local backend and dashboard

**Current model:** NVIDIA `nvidia/nemotron-3.5-super-vl-120b-a12b`. Follow [Nemotron setup](NVIDIA_NEMOTRON.md). Historical Kimi setup references below are superseded for model selection; paper-only controls are unchanged.

For NVIDIA Kimi reasoning with this frontend, see [NVIDIA_KIMI.md](NVIDIA_KIMI.md). The new `--kimi` launcher supplies temporary frontend authentication and keeps market data and brokerage mocked; `--demo` below remains entirely offline.

The supplied frontend designs are now implemented as a same-origin browser client at `/ui`. Follow the API setup in this guide, then open `http://127.0.0.1:8000/ui`; the second Streamlit process is optional. See [DESIGN_FRONTEND.md](DESIGN_FRONTEND.md) for the new screens and endpoints. The original Streamlit workflow below remains supported.

FastAPI and Streamlit provide authenticated access to the original dynamic research graph, persistent memory, documents, portfolio observations and paper-trading review. They do not replace the graph or the Phase 2 execution state machine. No agent receives an API credential, approval capability or broker execution tool. Phase 7 evaluation/backtesting and Phase 8 remote deployment remain outside this delivery.

## Start the offline workspace

If the frontend reports HTTP 401, reconnect with the **temporary login token from the currently running server terminal**. Restarting any bootstrap launcher generates a new token. Provider API keys are not workspace login tokens. Reloading the page clears the browser's in-memory login. The frontend trims surrounding whitespace and displays this guidance for rejected logins; authentication is never bypassed.

For the configured NVIDIA/FMP/Alpaca paper workspace, use `uv run --no-sync python -m langgraph_fin_agent.api --env-file .env --paper --port 8000` from the app directory. See [local credential setup](NVIDIA_KIMI.md#local-credentials-and-paper-workspace). This uses a separate paper workspace; default risk limits allow no order symbols until explicitly configured.

For the quickest local setup, in either Windows Command Prompt or PowerShell:

```text
uv run --no-sync python -m langgraph_fin_agent.api --demo --port 8000
```

Open **http://127.0.0.1:8000/ui**, select **Connect workspace**, and paste the temporary login token shown in that terminal. Keep the terminal running. This explicit demo mode uses mock model, financial/embedding providers and broker, a `local-operator` identity, and `data/web-demo`. Each start generates a fresh random token while saved demo data remains. The token is deliberately displayed once for local login, not written to an access log or credentials file. Existing optional `AGENTTRADE_WEB_LIMITS` configuration still applies to the execution service.

Without `--demo`, configured credentials remain mandatory. Missing or invalid configuration now produces an actionable startup error rather than a traceback. The manually configured workflow follows.

Run these commands from `apps/langgraph-fin-agent` in PowerShell. The API launcher does not read `.env` implicitly; set its process environment explicitly. The CLI's existing `.env` behavior is unchanged.

```powershell
uv sync --locked --all-extras

$env:AGENTTRADE_LLM_PROVIDER = "mock"
$env:AGENTTRADE_FINANCIAL_PROVIDER = "mock"
$env:AGENTTRADE_RAG_EMBEDDING = "mock"
$env:AGENTTRADE_WEB_BACKEND = "mock"
$env:AGENTTRADE_WEB_DIRECTORY = "data/web-demo"
$env:AGENTTRADE_WEB_ACCOUNT = "demo"
$apiToken = uv run --no-sync python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:AGENTTRADE_WEB_PRINCIPALS = ConvertTo-Json -Compress -InputObject @(
    @{ actor = "local-operator"; role = "operator"; token = $apiToken }
)
# Copy the token into the local dashboard password field; do not save it in source.
$apiToken | Set-Clipboard
uv run --no-sync python -m langgraph_fin_agent.api --port 8000
```

In a second terminal, from the same app directory:

```powershell
$env:AGENTTRADE_API_URL = "http://127.0.0.1:8000"
uv run --no-sync streamlit run langgraph_fin_agent/dashboard.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

Open `http://127.0.0.1:8501`, paste the generated token, then select **Connect**. Clearing the clipboard after pasting avoids leaving the token there. Stop both processes with Ctrl+C when finished. On subsequent launches, reissue credentials deliberately; actor labels control access to saved research. Never reuse these demo instructions with live money: there is no supported live backend.

For a smaller install, select `--extra web --extra memory --extra rag` plus `--extra paper` if using Alpaca. The web layer depends on persistent sessions and local corpus isolation. The `web` extra adds FastAPI, Uvicorn, Streamlit and an explicit dependency on the already-installed portalocker. No existing package versions were upgraded. The lock resolves FastAPI 0.169.0, Uvicorn 0.58.0, Streamlit 1.69.0 and Starlette 1.11.2; the complete dependency set is recorded in `uv.lock`.

## Application-service architecture

```mermaid
flowchart TD
    D[Streamlit: user token and explicit actions] --> A[FastAPI: authentication, roles, validation]
    A --> S[ApplicationService]
    S --> R[Bounded research queue and durable run status]
    R --> G[Existing dynamic LangGraph supervisor and tools]
    G --> M[Phase 5 scoped checkpoints and historical records]
    S --> C[Actor-scoped Phase 4 corpus]
    S --> T[Unchanged Phase 2 ExecutionService]
    T --> L[Immutable approval and order-intent ledger]
    T --> B[Mock or Alpaca paper-only broker]
    R --> E[Allowlisted activity metadata]
    E --> A
```

New files live in `langgraph_fin_agent/api/`: `contracts.py` validates configuration/HTTP inputs, `store.py` persists run envelopes and reviewed artifacts, `service.py` coordinates existing modules, `app.py` maps HTTP requests to that service, and `__main__.py` launches one loopback worker. `dashboard.py` is an HTTP client only. This is the application-service/adapter pattern: transport code cannot redefine risk rules or graph routing.

The deployment directory contains `runs.sqlite`, `trading.sqlite`, `mock-broker.sqlite` when applicable, `memory/`, and actor-scoped `corpora/`. `deployment.json` permanently identifies the configured account label/backend for that directory. A process lock prevents two API workers using the directory simultaneously. Existing CLI stores are neither migrated nor deleted; use one consistent deployment directory instead of trying to switch the API among unrelated ledgers.

The API shares one broker account and one trading ledger among its authenticated users. Runs, conversations, documents and memory are private to the authenticated actor. Portfolio and staged trading data are account-wide. **Staging a research proposal deliberately shares its evidence, analyses and critic review with account users** so operators can review it. Merely running research does not share its private run endpoint.

## Authentication and authorization

`AGENTTRADE_WEB_PRINCIPALS` is an operator-supplied JSON array of unique actors, roles and random tokens of at least 32 characters. Tokens are held by the API and each dashboard browser session, not by graph state or model inputs. Requests use `Authorization: Bearer TOKEN`; token comparison uses the standard constant-time primitive. Requests cannot supply an actor, owner, account, filesystem path, backend or replacement risk policy.

| Role | Permitted actions |
|---|---|
| viewer | Read account portfolio/orders/proposals and that actor's own saved research/memory |
| researcher | Viewer access plus research/resume, document ingestion, portfolio capture, outcome observation and staging critic-reviewed proposals |
| operator | Researcher access plus human-authored proposals, approve/reject, execute, reconcile, cancel and kill switch |

Only `/health` is unauthenticated and it reveals no account data. API documentation and OpenAPI also require authentication. No permissive CORS policy or cookie-based API authentication is enabled. The launcher binds `127.0.0.1`; the dashboard accepts only a loopback HTTP API URL and does not follow redirects. API responses use `Cache-Control: no-store` and a generated `X-Request-ID`. HTTP validation errors return safe codes without echoing submitted document contents or secret-looking values. Credential configuration errors also hide their input values.

Authenticated requests are limited to 120 per actor per minute by default. At most eight queued/running research envelopes exist across the process. These limits are configurable through validated `WebSettings` for programmatic deployments, not through request bodies. Actual request bytes, including chunked bodies, are limited to 256 KB; document text is limited to 100,000 characters. Queue-full/rate-limit responses return HTTP 429. These controls are local-process bounds, not a distributed rate limiter.

This delivery is a trusted local operator workspace, not a hosted multi-tenant product. Tokens have no online rotation service, password login, expiry protocol or external identity provider. Do not expose either port on a network as a production service. Remote deployment requires TLS, external access control, ingress/body/time limits and the Phase 8 deployment review. Local file access remains a separate trust boundary.

## Endpoints and response conventions

Successful responses contain structured objects; paginated endpoints return `items` and `next_after`. Errors contain `error` and `request_id` with HTTP 401/403/404/409/413/422/429/503 as appropriate. Research uses HTTP 202 and returns a durable envelope with `id`, `session`, `status`, `created`, `episode` and a safe error code. Research detail adds a validated completed episode under `result`; it never returns raw checkpoint messages or private chain-of-thought.

| Method and path | Behavior |
|---|---|
| GET `/health`, `/me` | Minimal health; authenticated identity/role and deployment label |
| POST `/research`, `/analysis` | Same dynamic graph; query/symbol determine routing, not a hardcoded analysis pipeline |
| GET `/agents/runs`, `/agents/runs/{id}` | Actor-owned run list and safe final results |
| POST `/agents/runs/{id}/resume` | Explicitly resume that conversation's latest checkpoint; never replay a historical checkpoint |
| GET `/agents/runs/{id}/events` | Server-Sent Events with node/tool names, lifecycle status and durations |
| GET `/agents/runs/{id}/activity` | Pollable activity page, used by Streamlit |
| POST `/trade/propose` | Stage a completed actor-owned run through the existing critic/evidence handoff |
| POST `/trade/manual` | Operator-authored Phase 2 `Proposal`, validated and risk-checked; never auto-approved |
| GET `/trade/proposals`, `/trade/{id}` | Shared proposals, original research review when staged, latest 100 audit entries and approval/order state |
| POST `/trade/{id}/approve`, `/reject` | Persist the authenticated operator's decision against the immutable proposal |
| POST `/trade/{id}/execute` | Execute only through existing approval, expiry, freshness, risk, unresolved-intent and paper-only gates |
| POST `/trade/{id}/reconcile`, `/cancel` | Explicit operator-controlled reconciliation/cancellation |
| POST `/controls/kill-switch` | Persist enabled/disabled state through the existing service |
| GET `/portfolio`, `/positions`, `/orders`, `/orders/{id}` | Read current configured broker account data |
| POST `/portfolio/capture` | Explicit Phase 5 snapshot in the actor's memory |
| GET `/memory/{kind}` | Actor-owned episode, outcome, portfolio or reflection records |
| POST `/memory/episode/{id}/observe` | Read the ledger's current outcome; no reconciliation or submission |
| POST `/documents/ingest` | Actor-scoped UTF-8 text plus existing `DocumentMetadata` and optional `Chunking` |
| GET `/openapi.json`, `/docs` | Authenticated OpenAPI and Swagger UI shell |

The Swagger shell also needs authentication when fetching its schema; a browser opened directly without an authorization header cannot load it. Use an authenticated HTTP client to retrieve `/openapi.json` for API tooling. No bearer token is placed in a URL.

All explicit decision/control/resume/capture/observe actions require `{"confirm":true}`. Kill switch also requires `"enabled":true` or false. Research creation and resume additionally require `Idempotency-Key`, an opaque 1–100 character alphanumeric/underscore/hyphen key. Reusing the key for an identical request returns the same run; different content produces a conflict. Trading execution uses the existing durable broker client ID and intent, independently of HTTP retries. Repeated approval is a conflict rather than a second decision. A fresh capture intentionally makes a new observation.

List limits are 1–100. Runs, proposal records and memory use ascending SQLite sequence cursors. Broker order/position pages use offsets over the bounded current broker result, so changes between calls may alter page contents. The Alpaca adapter's existing bounded-history limits remain; these endpoints do not imply complete historical broker pagination. Activity retains at most 512 events per run and returns up to 100 per request. SSE reconnects use `?after=LAST_EVENT_ID`; each connection ends after up to 25 seconds or terminal status. Disconnecting a viewer does not cancel research. Streamlit polls activity every three seconds while the research fragment is open.

## Research, recovery and human review

A researcher submits a question, optional symbol, optional conversation ID, caller-owned `retrieval_filters`, and optional `memory_episode`. The server derives owner/account from the authenticated principal and fixed deployment settings. Each actor's document corpus is kept beneath its scope ID; HTTP callers cannot select a corpus path. Original public webpage tools and all financial tools remain available through the graph.

One local research/ingestion operation runs at a time to avoid concurrent local Qdrant writers. Queued run envelopes and activity are durable, but there is no distributed job runner. On startup, unfinished envelopes become `interrupted` and are not automatically executed. Explicit resume uses the Phase 5 checkpoint's original settings, remaining absolute deadline and session lease. An expired or nonexistent checkpoint fails safely; start a fresh conversation. A completed checkpoint can recover an episode archive without rerunning research. A run ID identifies a request envelope; an episode ID identifies completed research; a session ID identifies a conversation. Resuming an older run in a reused conversation resumes the **latest** saved checkpoint, not the older result.

The graph still dynamically chooses workers. Progress callbacks persist only node/tool names, lifecycle events and timings; final responses contain evidence, citations, analyses, critic reviews, proposals and safe errors. They do not expose model token streams, hidden reasoning, tool arguments or raw tool output as activity. The dashboard displays these observable results and original source metadata. Citations and critic acceptance are not guarantees of factual correctness.

Stage a critic-reviewed proposal explicitly. The unchanged handoff validates the draft/review/evidence match and rejects synthetic evidence for Alpaca. The deterministic risk service can reject a staged proposal; mock-generated HOLD proposals normally remain non-executable. The API stores a separate immutable copy of the originating review for shared operator inspection. If review-copy persistence fails after ledger staging, retry staging the same run; do not recreate a changed proposal. Human-authored proposals are clearly separate and carry no claim of AI critic acceptance.

In Approvals, inspect the exact proposal, research review and risk audit, select the review checkbox, then choose Approve or Reject. Approval never submits an order. Execution is a separate button enabled for approved proposals and revalidates all Phase 2 controls. Broker ambiguity becomes an unresolved intent requiring explicit reconciliation; there is no automatic retry or automatic approval from a reflection. The API role check supplements the service's configured operator allowlist.

The portfolio page shows cash, buying power, positions and captured equity. P&L values remain nullable in stored history. Daily/cumulative strategy returns, benchmarks and cost/evaluation panels are deferred: account snapshots alone cannot support those claims without cash-flow-aware performance accounting. The History page exposes stored decisions, observed outcomes and advisory reflections. Request a reflection through the research workspace with the original episode ID; trade episodes first need an explicit outcome observation.

## Paper-only Alpaca

Set `AGENTTRADE_WEB_BACKEND=alpaca-paper`, a separate deployment directory/account label, `ALPACA_API_KEY`, `ALPACA_SECRET_KEY`, and `ALPACA_PAPER=true`. Supply `AGENTTRADE_WEB_LIMITS` pointing to an operator-owned `RiskLimits` JSON file with the intended allowlist and existing controls. With no limits file, the API's paper allowlist is empty and trading fails closed. Requests cannot override these limits. Credentials remain server-side; choose real research/embedding providers explicitly if needed. No live Alpaca/model/provider calls were used for Phase 6 verification.

## Actual dashboard captures

These screenshots came from the running Streamlit application and a separate real local API process using disposable synthetic data. Tokens are masked; no external account or order was used.

![Mock portfolio overview](screenshots/phase6-overview.png)

![Persistent research workspace](screenshots/phase6-research.png)

![Explicit human review](screenshots/phase6-approval.png)

## Verification and remaining limits

Run `uv run --no-sync pytest -q -p no:cacheprovider`, `uv run --no-sync ruff check langgraph_fin_agent tests`, and `uv run --no-sync ruff format --check langgraph_fin_agent tests`. API tests exercise the real graph/checkpointer/SQLite/mock broker through FastAPI TestClient. Streamlit AppTest checks signed-out behavior, read-only rendering, explicit capture, review confirmation and no automatic execution. The external-network guard remains enabled for automated tests. The separate Edge headless smoke exercises actual HTTP, rendering and chart/review screens with a synthetic local server.

The API body bound and role checks do not make local PDF parsing a remote upload service: HTTP ingestion accepts text only; PDF extraction remains the explicit local Phase 4 CLI. SQLite calls are synchronous and bounded by their existing connection timeout; some ingestion work may block the event loop briefly. Research timeouts are cooperative, not process isolation. No automatic pruning, session compaction, scheduler, distributed worker or online credential management is introduced. Dashboard lists show bounded pages; the API provides cursors for older records. Remote CI and live-provider compatibility remain unverified.

Implementation references: [FastAPI authentication guidance](https://fastapi.tiangolo.com/advanced/security/http-basic-auth/), [Starlette streaming responses](https://www.starlette.io/responses/), and [Streamlit AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest). Exact test outcomes and preservation comparisons are recorded in [PROGRESS.md](PROGRESS.md).
