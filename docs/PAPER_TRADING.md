# Phase 2 paper-trading operator guide

This is a local educational simulator and paper-only adapter. It cannot place real-money orders. No agent receives broker credentials or submission/approval tools. Research remains separate. Phase 3 now adds [reviewed strategy generation](MULTI_AGENT_RESEARCH.md) with an explicit local handoff into this unchanged risk/approval workflow. Proposals can also be human-authored or supplied through the validated service interface.

## Install and mock workflow
From apps/langgraph-fin-agent:
```powershell
uv sync --locked --all-extras
uv run --no-sync python -m langgraph_fin_agent.trading --help
uv run --no-sync python -m langgraph_fin_agent.trading propose --symbol DEMO --quantity 2 --limit-price 42 --rationale "Synthetic learning exercise"
```
The command prints a proposal ID, immutable payload, and status. The mock account starts with 10,000 synthetic dollars and a fixed DEMO quote of 42. It is persistent in data/mock-broker.sqlite, not reset each run. Use the actual returned ID in the following commands:
```powershell
uv run --no-sync python -m langgraph_fin_agent.trading show PROPOSAL_ID
uv run --no-sync python -m langgraph_fin_agent.trading approve PROPOSAL_ID
uv run --no-sync python -m langgraph_fin_agent.trading execute PROPOSAL_ID
uv run --no-sync python -m langgraph_fin_agent.trading reconcile PROPOSAL_ID
uv run --no-sync python -m langgraph_fin_agent.trading portfolio
uv run --no-sync python -m langgraph_fin_agent.trading orders
uv run --no-sync python -m langgraph_fin_agent.trading audit PROPOSAL_ID
```
Approval requires a real interactive terminal, displays the payload and risk audit, and requires typing `APPROVE PROPOSAL_ID`. There is no --yes flag. Approval does not submit an order; execute is separate. Approvals expire after five minutes by default; proposals created by CLI expire after ten minutes. Rejection is `reject PROPOSAL_ID`. Cancellation is `cancel PROPOSAL_ID`; it is reconciled rather than assumed successful. The kill switch is `kill on` (or `kill off`). It blocks new submissions and does not automatically cancel existing orders.

Global options --ledger, --mock-db, --backend and --limits go before the subcommand. Use one ledger and one account database consistently across commands. Do not create another ledger or delete a database to bypass an unresolved order.

## Paper-only Alpaca setup
Install the optional paper extra (`uv sync --locked --extra paper`, or --all-extras for tests/telemetry), then set ALPACA_API_KEY, ALPACA_SECRET_KEY and ALPACA_PAPER=true in your private environment or local .env. Set ALPACA_ALLOWED_SYMBOLS explicitly; an empty allowlist rejects all proposals. Use --backend alpaca before the subcommand. The default ledger becomes data/paper-alpaca.sqlite, separate from mock state. No credentialed submission or live data request was performed during implementation.

The adapter uses official alpaca-py 0.45.0, constructs TradingClient with paper=True, refuses false/live configuration and refuses arbitrary execution origins at the HTTP session boundary. HTTPS validation is enabled, redirects are disabled and each request has connect/read timeouts. The read-only data origin is data.alpaca.markets; trading writes can go only to paper-api.alpaca.markets. The SDK's automatic retries are disabled: even a 429 or 500 on submission becomes an uncertain outcome, never a blind retry. Private SDK session/retry integration is covered by tests and must be rechecked on SDK upgrades.

Use a dedicated paper account controlled by this application. Do not trade simultaneously through another app, dashboard or another ledger: external changes cannot be serialized by this local SQLite transaction. API keys stay in the SDK and environment; audit records contain proposals, account snapshots and safe errors, not credentials. Local databases contain sensitive account information and must remain private.

The adapter exposes account/positions, latest IEX quote, market clock, historical daily bars, orders by ID/client ID, bounded order history, cancellation and portfolio history. Data entitlements and endpoint availability remain unverified with a real account. History reaching the 500-record page cap fails closed rather than being treated as complete. Portfolio realized P&L is explicitly unavailable (null) in the Alpaca account summary; the mock computes realized/unrealized P&L deterministically.

## Deterministic policy
Phase 2 accepts whole-share, whole-cent, DAY limit orders for allowlisted tradable US equities on supported US exchanges. No leverage, short selling, options, crypto, extended hours or market orders are submitted. BUY cost uses quantity times limit price, with a fee reserve; it must fit both cash and buying power. SELL quantity cannot exceed owned shares. HOLD cannot execute. Confidence, if supplied, is uncalibrated; the CLI does not invent a confidence value.

RiskLimits validates configurable maximum order value, position value, exposure fraction, concentration, position count, daily loss, daily order count, quote age, account age, price deviation, fee reserve and approval lifetime. `--limits path/to/limits.json` loads operator configuration. For example:
```json
{"allowed_symbols": ["DEMO"], "max_order_value": "1000", "max_position_value": "2000", "max_concentration": "0.25", "max_daily_orders": 10}
```
Defaults fill unspecified fields; unknown keys and invalid limits are rejected. Monetary calculations use Decimal. Daily order accounting uses America/New_York calendar days (DST-aware). The daily order cap conservatively counts persisted submission intents as well as broker daily history using the larger count, so failed/unknown attempts may consume a slot. Alpaca daily loss uses current equity minus last_equity, which can be affected by cash transfers; use an isolated account without transfers while evaluating.

Checks occur when proposing, before persisting execution intent, and again immediately before submission after client-ID lookup. The final gate rechecks approval expiry and fresh risk data under the SQLite write lock. A kill-switch activation waits for any already-in-progress locked submission and cannot retract an order already accepted by the broker. Invalid/missing broker data fails closed.

## Durable execution state machine
```mermaid
flowchart TD
 P[Proposal + initial risk] -->|Pass| H[Pending human decision]
 P -->|Fail| R[Risk rejected]
 H -->|Reject| HR[Human rejected]
 H -->|Approve exact payload| A[Approved with expiry]
 A -->|Fresh risk and approval pass| I[Committed submitting intent + client ID]
 A -->|Expired / risk fail| R
 I --> L[Lookup by stable client ID]
 L -->|Already exists| C[Reconcile matching order]
 L -->|Absent| G[Final locked approval and risk gate]
 G --> S[Single paper submission]
 S -->|Acknowledged| C
 S -->|Ambiguous| U[Unknown: block new execution]
 U --> L2[Lookup only, never resubmit]
 L2 -->|Found matching order| C
 L2 -->|Absent or unavailable| U
 C --> O[Accepted / partial / filled / canceled / rejected]
```
SQLite uses transactional writes, unique proposal/client IDs, immutable proposal/approval payloads, and an append-only application audit. The schema version is 1; unknown versions are rejected. This is durable workflow state independent of research checkpoints, whether in-memory or using [Phase 5 optional persistence](MEMORY_AND_REFLECTION.md). Agent research is not paused/replayed to submit orders.

Only one unresolved intent/order is allowed per ledger. Open broker orders also block new execution. This deliberately conservative rule handles reservations without allowing overlapping pending orders to overspend. Concurrent approved submissions serialize, then re-read broker cash/positions. Crash after intent commit is recoverable as submitting/unknown; crash after broker acceptance is reconciled by client ID. Missing lookup results after an ambiguous call do not prove failure. The service will not automatically release that reservation or retry; operator investigation is required, and no unsafe force-reset command is provided.

Reconciliation checks client ID, symbol, side, quantity and limit price against the immutable proposal. Fills are cumulative; partial cancellation preserves executed quantities. Mock fills are transactional and client-ID-idempotent, allowing deterministic restart tests. Acknowledgement is not treated as a fill.

## Local authorization boundary
The CLI uses the local user label for its audit actor and AGENTTRADE_APPROVERS (or that user by default) as the allowlist. The library's actor parameter is trusted application context, not remote authentication. This is a single-operator local tool, not a secure multi-user web service. Protect process access, environment and database permissions. File-owner/database tampering is outside the threat model; SQLite immutability triggers are accidental-mutation protection, not a cryptographic audit guarantee. Future API deployment needs authenticated principals and authorization before using this service.

## Tests and limits
Automated tests use a separate persistent mock account or fake SDK transports and block external network/DNS. They never submit external paper or live orders. Coverage includes human rejection/expiry/authorization, fresh risk, stale quotes, unknown submissions, restart, partial fills, cancellation, concurrency, immutable payloads, account binding, kill switch and paper-only URL enforcement.

Known limits: single ledger/account operator, whole shares and DAY limits, one unresolved order at a time, bounded history without automatic pagination, no recovery override for unresolved absent orders, no dividend/corporate-action/slippage model, mock fees are zero while risk reserves a configurable fee allowance, and no proof of profitability. Phase 3 adds strategy agents, and Phase 5 adds optional persistent research checkpoints and captured portfolio history. Phase 6 adds an authenticated [API and dashboard](BACKEND_AND_DASHBOARD.md) around this unchanged service. Advanced performance analytics remain outside these deliveries.

References: [Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading), [official SDK requests](https://alpaca.markets/sdks/python/api_reference/trading/requests.html), [order lifecycle and client IDs](https://docs.alpaca.markets/us/docs/orders-at-alpaca). Implementation was checked against installed SDK code and fake transports; these references are not evidence of a successful external account integration.
