# Design-based frontend

The current live model is NVIDIA Nemotron. See [NVIDIA_NEMOTRON.md](NVIDIA_NEMOTRON.md); `--nvidia` is the generic inference launcher and `--paper` keeps its existing paper-only behavior.

The five supplied designs under `design/stitch_agenttrade_ai_terminal/` are implemented as a connected browser workspace at **`http://127.0.0.1:8000/ui`**. The original HTML and screenshots are preserved unchanged. The existing Streamlit client is still available.

## Run it

For NVIDIA Kimi inference, set a replacement `NVIDIA_API_KEY` locally and use `--kimi` instead of `--demo`. See [NVIDIA setup and limitations](NVIDIA_KIMI.md). Both launchers serve this same connected frontend; Kimi uses a separate persistent workspace and retains mock brokerage/market data.

For a local mock-only workspace, use this command from `apps/langgraph-fin-agent` (Command Prompt or PowerShell). For configured credentials/paper accounts, use [BACKEND_AND_DASHBOARD.md](BACKEND_AND_DASHBOARD.md#start-the-offline-workspace):

```powershell
# From apps/langgraph-fin-agent:
uv sync --locked --all-extras
uv run --no-sync python -m langgraph_fin_agent.api --demo --port 8000
```

Open `/ui` on that server and select **Connect workspace**. Paste the temporary token shown in the terminal (or your operator-issued token for a configured launch). No Node server, npm install, frontend build or Streamlit process is needed for this interface. The API root redirects to `/ui`. A reload deliberately clears authentication: the browser stores the token only in memory, not local storage, session storage, cookies or the URL.

Keep the server bound to loopback. The previous deployment/account configuration, role requirements, paper-only broker boundary and operating limitations still apply. No additional live-provider access was verified in this update.

## Design and workflow mapping

| Supplied design | Connected implementation |
|---|---|
| Paper Trading Terminal | Completed daily bars, explicitly labeled synthetic data in mock mode, operator order ticket, immutable proposal blotter, actual broker orders/fills |
| AI Research Workspace | Query/symbol/session inputs, historical episode and document-tag context, dynamic graph execution, persisted summaries, specialist results, evidence, critic reviews, explicit staging and resume |
| Spatial Agent Studio | Actual graph-member catalog, selectable schematic perspective scene, recorded node/tool activity and durations, per-agent inspection, orbit/zoom/reset, animation pause, accessible node buttons and 2D activity view |
| Spatial RAG & Memory | Actor-scoped document versions and memory, hybrid document search with source/page/span metadata, selectable record scene and table, text ingestion, reflection requests and explicit outcome observation |
| Deterministic Risk Engine | Current operator-owned risk limits, latest recorded assessment, actual position exposure, persisted kill-switch controls and clear indication that overrides are unavailable |

Portfolio Overview and Human Approvals use the same visual language and connect the existing account/history and approval APIs. Desktop uses the dark navigation rail, thin borders, rounded panels, monospaced numeric values, cyan/teal accents and indigo highlights from the designs. Mobile navigation wraps above stacked content; controls remain available at narrow widths.

The designs include illustrative prices, bullish conclusions, counts, timings, UMAP distances, sector caps and a VaR surface. These are not backend facts. The implementation shows actual observations or empty states. Agent and memory coordinates are explicitly **schematic**, not computed embeddings or a literal trace of every graph edge. The risk panel displays real configured policies and observed position weights; no sector-risk model or VaR calculation was invented. Animation pause pauses only the visualization, never the research graph or trading service. System font fallbacks keep the application independent of external font/CDN access.

## Boundaries and implementation

The dependency-free ES modules, HTML and CSS live in `apps/langgraph-fin-agent/langgraph_fin_agent/frontend/`:

- `index.html`: navigation, authentication and explicit confirmation dialogs.
- `styles.css`: supplied design palette, layouts, responsive behavior and focus states.
- `app.js`: screen rendering, authenticated workflows, route state and active-run polling.
- `client.js`: HTTP boundary, safe text escaping, formatting and data-backed SVG charts.
- `spatial.js`: perspective canvas rendering, orbit/zoom, selection and cleanup.

FastAPI serves the shell and assets from the same origin. Only static assets are public; every data endpoint remains authenticated. Newly added read endpoints are `GET /controls/risk`, `GET /market/{symbol}/bars`, `GET /agents/catalog`, and paginated `GET /documents`. `POST /documents/search` uses the existing scoped hybrid retriever and requires researcher/operator permission. There are no new execution paths or risk-policy editing endpoints.

The browser uses bearer headers, rejects redirects and does not send cookies. A self-only Content Security Policy excludes remote scripts and inline script execution. Untrusted research/document strings are escaped before HTML rendering. Source identifiers are shown as text rather than interpreted as HTML. HTTP errors expose a safe status/request reference without echoing response bodies. The UI cancels obsolete loads and stops animation/polling when changing views.

Creating a ticket opens a confirmation dialog, then calls the existing manual-proposal endpoint. It does **not** approve or submit an order. Approval and execution each require separate confirmation, and the backend still enforces actor roles, immutable approval, expiry, current risk checks, kill switch, durable intent and reconciliation. Staging generated proposals continues through the existing critic/evidence validation service. Risk assessment timestamps refer to recorded checks, not a new execution clearance.

The active research screen polls safe run/activity endpoints every three seconds; the existing SSE API remains available to other clients. Run selection lists up to 100 historical runs plus the explicitly selected/new run. Newly created proposals also stay selected even when outside the current history page. Proposal and memory tables use cursors. Document browsing shows up to 100 versions, broker fills up to 100 orders and spatial node buttons up to 18 records; the 2D records view exposes all records currently loaded. These are bounded views, not claims of complete external broker history.

## Verification

```powershell
uv run --no-sync python -m pytest -q -p no:cacheprovider
node tests/frontend.test.mjs
uv run --no-sync ruff check langgraph_fin_agent tests scripts
uv run --no-sync ruff format --check langgraph_fin_agent tests scripts
```

The standard-library Node test runner needs no npm dependencies. The Python tests cover static shell isolation/CSP, new endpoint authentication, actual risk state, validated/synthetic bars, graph catalog, document ownership, pagination, filters and citations. JavaScript tests cover untrusted text escaping, data-backed/empty charts, credential transport and error redaction.

For the separate real-browser integration test, use a temporary Playwright environment with installed Edge (Playwright is not a runtime dependency):

```powershell
uv run --no-project --with playwright --python .venv/Scripts/python.exe scripts/frontend_smoke.py
```

The script starts a disposable mock-only API on port 8137, rejects external browser requests, creates its own token, and stops the process in `finally`. It exercises UI research, ingestion/search, spatial inspection, proposal creation, approval without submission, separate execution, kill-switch persistence, portfolio capture, mobile layout and logout on reload. One synthetic mock fill is expected; no external account is contacted. It writes screenshots below and keeps synthetic test databases/logs under ignored `.test-data/`.

![Paper terminal](screenshots/design-terminal.png)

![Agent studio](screenshots/design-studio.png)

![Research workspace](screenshots/design-research.png)

![Memory workspace](screenshots/design-memory.png)

![Human approvals](screenshots/design-approvals.png)

![Deterministic risk view](screenshots/design-risk.png)

![Portfolio overview](screenshots/design-portfolio.png)

The [mobile capture](screenshots/design-mobile.png) shows the narrow-screen layout. Exact test results and preservation checks are recorded in [PROGRESS.md](PROGRESS.md). No Phase 7 work, commit or push is included.
