# NVIDIA Kimi integration

**Historical guide:** the user has switched live inference to Nemotron. Follow [NVIDIA_NEMOTRON.md](NVIDIA_NEMOTRON.md) for current settings and launch commands. The `--kimi` flag is retained only as an alias; it no longer selects the Kimi model. The old model's diagnostics below remain historical.

Live agent reasoning uses only `moonshotai/kimi-k3.1-pro` at NVIDIA's fixed `https://integrate.api.nvidia.com/v1/chat/completions` endpoint. All shared model-factory callers, including the dynamic supervisor, tool workers, specialists, critic, reflections and query rewriting, use this adapter. No automatic provider or model fallback exists. Explicit mock mode remains available for offline testing.

## Start the connected frontend

Revoke the two keys previously pasted into chat and create a replacement. Set the replacement **locally**, not in chat or source control. From `apps/langgraph-fin-agent`, in PowerShell:

```powershell
$env:NVIDIA_API_KEY = Read-Host 'New NVIDIA API key' -MaskInput
uv run --no-sync python -m langgraph_fin_agent.api --kimi --port 8000
```

`-MaskInput` requires PowerShell 7.1 or later. In another shell, set `NVIDIA_API_KEY` through its environment configuration before starting the same command. The API launcher reads process environment variables; it does not automatically load `.env` files.

Open `http://127.0.0.1:8000/ui` and paste the **temporary login token printed by the launcher** into Connect workspace. This is separate from the NVIDIA key; the browser never receives the provider key. Stop an older API process on port 8000 before launching. Research prompts and tool evidence sent to Kimi leave your machine for NVIDIA.

`--kimi` uses real NVIDIA inference with mock market data, mock financial tools and a mock broker. State persists separately in `data/web-kimi`; restart generates a fresh frontend login token. It ignores environment selections of other brokers or research providers. Human approvals, deterministic risk checks, execution/reconciliation controls, persistent memory and dynamic routing remain in place. It does not enable real market data or Alpaca automatically. `--demo` remains fully mock and cannot be combined with `--kimi`.

For an explicitly configured workspace instead, retain the existing `AGENTTRADE_WEB_PRINCIPALS`, account/backend and risk configuration and set `AGENTTRADE_LLM_PROVIDER=nvidia`, `AGENTTRADE_MODEL=moonshotai/kimi-k3.1-pro` and `NVIDIA_API_KEY`. The default chat provider is now NVIDIA; old `openai` chat configurations and alternative model names fail validation. Existing financial service credentials remain independent.

## Adapter decisions and limitations

### Local credentials and paper workspace

The API now accepts an explicit `--env-file` (existing process variables take precedence). To use credentials saved privately in the app's Git-ignored `.env`, run from `apps/langgraph-fin-agent`:

```powershell
uv run --no-sync python -m langgraph_fin_agent.api --env-file .env --paper --port 8000
```

Stop the previous server first. `--paper` requires NVIDIA, FMP and Alpaca key/secret credentials, rejects `ALPACA_PAPER=false`, generates a temporary frontend login token and uses isolated `data/web-paper` state. It selects NVIDIA reasoning, FMP financial data, Alpaca research data and only the Alpaca paper broker. It never selects Alpaca live trading. Default order allowlist is empty: explicitly configure `AGENTTRADE_WEB_LIMITS` using the existing risk-limit schema before approving/executing paper orders. No symbols or risk limits are chosen automatically. Ingestion still uses synthetic-only mock embeddings. `--paper`, `--kimi` and `--demo` are mutually exclusive.

Credentials are not returned to the frontend or written to documentation. The local `.env` remains outside Git; do not include it in shared backups. Read-only verification succeeded for the supplied Alpaca paper-account credentials and FMP profile access. Other endpoint entitlements and NVIDIA inference have not been verified.

The old FMP v3 profile endpoint returned 403 while the stable endpoint succeeded. The adapter now uses `/stable/`, passes the symbol as a query parameter, and maps the unchanged agent tool operation `stock-screener` to `company-screener`. Authentication stays in the `apikey` header (verified live) and never enters evidence URLs. All other operation names, bounded retries and response validation remain intact. See [FMP endpoint documentation](https://site.financialmodelingprep.com/developer/docs) for the stable API; access to individual financial datasets depends on account entitlements.

- Reuse the installed `langchain-openai` client as an OpenAI-compatible transport; no dependency or lockfile changes are needed for this integration. Its package name does not select OpenAI's endpoint.
- Pin the NVIDIA URL and model; set the NVIDIA key explicitly, bounded node timeout, zero SDK retries, seed 0, low reasoning effort and 16,384 maximum output tokens. Normalize the SDK's `max_completion_tokens` spelling to NVIDIA's documented `max_tokens`.
- Use tool-based structured output with local Pydantic validation. NVIDIA's model reference documents tools but not native JSON-schema response formatting, forced tool choice or parallel-tool controls, so those parameters are omitted. Missing/malformed tool output follows existing bounded error handling; it does not grant execution authority.
- Preserve regular tool calls and tool-result messages. Provider reasoning is not deliberately requested as a UI artifact. API activity reporting continues to use existing safe event summaries.
- Kimi is not an embedding endpoint. The default and `--kimi` use the existing **synthetic-document-only** mock embeddings. Real-document semantic ingestion is not supplied by this integration. The pre-existing OpenAI embedding adapter remains available only through explicit separate configuration; it is not selected by this launcher or used as fallback. Hybrid retrieval, RRF, citations, filters and rewriting remain implemented.
- Automated tests use HTTP mocks and synthetic keys. Live `--kimi`/`--paper` launchers default to 120 seconds per node and 300 seconds per run, and honor `AGENTTRADE_NODE_TIMEOUT`/`AGENTTRADE_RUN_TIMEOUT` from the process environment or explicit dotenv file. Values remain validated against the existing maximum bounds. Offline demo defaults remain 30/90 seconds. An explicit older 30/90 setting overrides the new live defaults. Restart the server after configuration changes.
- A failed HDB run was traced to `supervisor: timeout` after 30 seconds, before any data tools ran. A subsequent live structured-routing diagnostic also timed out at 120 seconds. The larger budget fixes premature local cancellation but does not guarantee provider availability; no successful live end-to-end research result is claimed. The result card now displays structured error stages/codes and explains timeouts rather than only reporting absent evidence. No alternate model fallback or unbounded retry is used.

Protocol source: [NVIDIA Kimi API reference](https://build.nvidia.com/moonshotai/kimi-k3_1-pro/apireference).
