# Phase 3 specialist research and bounded strategy review

Phase 3 extends the original LangGraph supervisor with technical, news/sentiment, strategy and critic modules. Existing financial tools and webpage reading remain available. This graph produces research and proposals only. Broker calls, deterministic risk policy, human approvals and execution remain in the separate Phase 2 service. Phase 4 now adds [read-only document retrieval](DOCUMENT_RETRIEVAL.md) without changing these strategy or trading safeguards.

## Run the offline demonstration

From `apps/langgraph-fin-agent`:

```powershell
uv sync --locked --all-extras
New-Item -ItemType Directory -Force data | Out-Null
uv run --no-sync python -m langgraph_fin_agent.main --mock --symbol DEMO --query "Build a DEMO strategy with fundamentals, technical analysis and news" --proposal-out data/demo-review.json
```

The deterministic mock model produces a HOLD proposal using synthetic fundamentals, daily bars and news. It is not an LLM inference or a trading recommendation. The output file includes the proposal, each draft/review, analyses, source evidence and limitations. Export uses exclusive creation: choose a new filename for each run; an existing file is not overwritten. Files may contain sensitive research/account context and should remain private. `data/` is ignored by Git.

For technical or news research without a proposal:

```powershell
uv run --no-sync python -m langgraph_fin_agent.main --mock --symbol DEMO --query "DEMO technical analysis and news"
```

`--symbol` is explicit, validated scope for the new agents, not model-generated authorization. It is supported with `--query`; the original interactive and evaluation modes are preserved for unscoped research. Programmatic callers supply `HumanMessage(..., additional_kwargs={"analysis_scope": {"symbol": "DEMO"}})`. Every new turn resets scope, evidence, analyses, drafts, reviews and revision counters. Same-thread concurrent calls still require caller serialization; separate thread IDs are isolated.

## Dynamic graph and selected-task concurrency

```mermaid
flowchart TD
    B[Begin turn] --> S[Dynamic supervisor]
    S --> F[Original financial worker]
    S --> W[Original web worker]
    F --> S
    W --> S
    S --> T[Technical agent]
    S --> N[News agent]
    T --> S
    N --> S
    S --> P[Selected analysis batch]
    P --> J[Concurrent selected technical/news tasks and join]
    J --> S
    S --> G[Strategy draft]
    G --> C[Critic plus deterministic evidence gates]
    C -->|Revise within cap| G
    C -->|Accepted or rejected| O[Summary and separate proposal artifact]
    S -->|Finish| O
    O -. Explicit operator handoff .-> R[Phase 2 risk then pending human review]
```

The supervisor retains structured model-driven routing. It may call either specialist individually or choose `Analysis_Batch` with `tasks` containing `technical`, `news`, or both. Duplicate/unknown/empty batch selections are invalid. The coordinator uses `asyncio.gather` only for selected tasks; it merges results once after those tasks finish or time out. This avoids waiting for an unselected node and avoids concurrent writes to shared graph fields. A successful sibling survives another task's failure. Fundamental and web workers keep their existing sequential return edges and full tool surfaces.

Specialists make one bounded provider read and one bounded structured-model call each, with at most two specialists concurrent. Existing supervisor/worker/tool budgets remain, and the whole-run deadline also bounds specialists and revisions. Errors terminate conservatively through summarization. A strategy request is not guaranteed to reach generation if routing or evidence retrieval fails.

## Deterministic indicators

`agents/technical.py` accepts 21–500 unique chronological completed daily OHLCV bars. Invalid OHLC ranges, nonfinite/negative values, insufficient history and bars beyond the run cutoff are rejected. Calculated values are stored separately from model interpretation:

| Output | Implemented convention |
|---|---|
| SMA20 | Mean of the last 20 closes |
| EMA20 | First 20 closes seed the mean; subsequent closes use weight 2/21 |
| RSI14 | First 14 changes seed mean gains/losses; subsequent values use Wilder smoothing; flat series = 50, loss-free rising = 100, gain-free falling = 0 |
| Volume | Latest daily volume and mean of last 20 volumes; zero is retained |
| Historical volatility20 | Sample standard deviation of last 20 log returns, annualized by square root of 252; decimal fraction, not percent |

The RSI smoothing convention follows [StockCharts' RSI explanation](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/relative-strength-index-rsi). Finite warm-up history can differ from a chart with a longer seed history. Volatility assumes daily observations and 252 trading days; it is not a forecast. Missing sessions are not imputed. Raw IEX data is not consolidated volume and is not corporate-action adjusted; splits can distort these indicators. The LLM receives computed evidence and is instructed to interpret qualitatively. Its prose is not mathematically or factually proven by schema validation; use the numeric artifact as the authoritative calculated values.

## News and read-only market data

`providers/market.py` adds a narrow bars/news interface with synthetic and Alpaca market-data implementations. It does not instantiate a trading client. Existing HTTPX is reused for fixed-origin GET requests, bounded bodies/timeouts, disabled redirects/proxy environment, and credential headers. No additional dependency or lockfile change was needed. No automatic read retry is performed in this provider.

For live research, omit `--mock` and configure existing OpenAI/FMP credentials plus `ALPACA_API_KEY` and `ALPACA_SECRET_KEY`. The adapter uses [Alpaca historical stock bars](https://docs.alpaca.markets/us/v1.1/reference/stockbars) and [historical news](https://docs.alpaca.markets/us/docs/historical-news-data). Account entitlements and credentialed endpoint compatibility have not been verified. Existing FMP endpoints are unchanged.

Bars request 120 calendar days of raw IEX `1Day` data, capped at 500 rows. A daily bar's start timestamp is converted to the next New York midnight before treating it as available, conservatively excluding the current partial day. News requests seven calendar days, capped at 20 articles. A nonempty pagination token fails closed rather than claiming complete retrieval; high-volume symbols may require a future bounded pagination enhancement.

Every article retains URL, publication/update timestamps and symbol association. Articles updated or published after the run cutoff are excluded before model access. Duplicate articles, unrelated symbols and missing timestamps fail validation. Model classification must cover every included evidence ID exactly once. Outputs include sentiment, catalyst and risk; sentiment labels are uncalibrated model judgments. Old news is explicitly labeled, and an all-stale result cannot support acceptance. URLs are recorded, not fetched by this adapter. External text and model interpretations remain untrusted data, not instructions.

This is forward research, not point-in-time backtesting. Cutoff filtering cannot reconstruct previously published versions of an edited story. Fundamental retrieval time does not establish when every provider field became publicly available. There is no claim of a leakage-free historical dataset or profitable strategy.

## Generator, critic and evidence gates

`agents/strategy.py` generates a strict BUY/SELL/HOLD draft with symbol, whole-share quantity, whole-cent limit price, optional uncalibrated confidence, evidence IDs, three analysis summaries, risks, horizon and rationale. Runtime code assigns proposal IDs, creation/expiry/data timestamps; the model cannot assign approval or execution fields. HOLD requires zero quantity; BUY/SELL require positive quantity.

`agents/critic.py` requests independent checks of unsupported claims, contradictions, missing information, stale data and weak justification. The review is accept/revise/reject with concise issues and valid evidence IDs. Independent gates also require current-turn citations, matching symbol fundamentals, technical/news analyses and citations, fresh source/retrieval timestamps, and no research errors. Model acceptance cannot override these checks. These structural checks do not prove that prose is supported; the critic can still be wrong or share model biases with the generator.

Each review retains its exact draft. Revision feedback is supplied to the next strategy call; revisions cannot alter the evidence, policy or counter. `AGENTTRADE_MAX_REVISIONS` defaults to 2, allowing one initial draft plus two revisions; valid range is 0–5. Invalid model output, explicit rejection, exhausted revisions or timeouts produce no accepted proposal. The strategy/critic loop ends at summarization, so the supervisor cannot restart it to evade the cap. Revisions do not fetch missing sources; rerun research if additional evidence is needed.

| Setting | Default |
|---|---:|
| `AGENTTRADE_MAX_REVISIONS` | 2 |
| `AGENTTRADE_MAX_BAR_AGE` | 345600 seconds (4 days) |
| `AGENTTRADE_MAX_NEWS_AGE` | 172800 seconds (2 days) |
| `AGENTTRADE_MAX_RESEARCH_AGE` | 3600 seconds (1 hour) |

These analysis thresholds are distinct from Phase 2's much shorter execution quote/account freshness limits. A critic-accepted proposal expires no later than ten minutes after the research cutoff. Research state/checkpoints remain in memory by default; Phase 5 adds [opt-in persistent sessions and historical memory](MEMORY_AND_REFLECTION.md). `--proposal-out` remains the explicit review artifact for staging a proposal into the trading workflow.

## Explicit handoff to unchanged Phase 2

```powershell
uv run --no-sync python -m langgraph_fin_agent.proposal_review data/demo-review.json
```

This separate local operator command verifies acceptance, exact draft/proposal agreement and evidence presence, then calls only `ExecutionService.propose`. It does not approve or execute. The default demo is HOLD, so Phase 2 records it as risk-rejected/non-executable; this is expected. Automated integration tests separately cover a BUY draft staged as pending, blocked before approval and filled once after human approval.

The command supports `--backend mock|alpaca`, `--ledger`, `--mock-db` and `--limits`. Use the same dedicated account, ledger and limits as the [paper-trading CLI](PAPER_TRADING.md). Synthetic artifacts are rejected for non-mock brokers. For a valid pending BUY/SELL, use the existing `trading show`, interactive `approve`, and separate `execute` commands. Phase 2 rechecks expiry, current risk, kill switch and account state; all existing reconciliation/idempotency/paper-only safeguards remain intact.

Artifacts are trusted local input, not tamper-proof attestations. This is not a remote authorization API. Keep the review file for evidence traceability; the Phase 2 ledger stores the immutable proposal and its evidence references, approvals and execution audit, rather than copying the entire research artifact. No credentialed orders were submitted during Phase 3 implementation.

## Validation

The application suite passes 208 tests, including 57 Phase 3 cases, and the unchanged reference application passes 19 tests. Coverage includes numeric reference fixtures; selected-only/concurrent joins; failure preservation; publication/update cutoffs; malformed, stale and unrelated data; revision feedback/caps; model/provider timeouts; unsupported citations; per-turn/session isolation; explicit handoff; and continued Phase 2 approval/risk enforcement. HTTP tests use fake transports and test fixtures prohibit external network access. Live model quality, data entitlements and remote CI are unverified.
