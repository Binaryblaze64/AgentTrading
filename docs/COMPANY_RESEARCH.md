# Company lookup and financial-source recovery

The app uses NVIDIA `nvidia/nemotron-3.5-super-vl-120b-a12b` for research. Run the paper workspace as before:

```powershell
uv run --no-sync python -m langgraph_fin_agent.api --env-file .env --paper --port 8000
```

Restart after updating code, reconnect with the new temporary login token, and start a fresh research request.

## Search by name

In **AI Research** or **Terminal**, enter a company name or ticker in **Company name or symbol** and click **Find company**. Results show `name — symbol · exchange · currency`. Choose a listing explicitly; the app fills the research/market/order symbol fields. Direct symbol entry still works. Lookup requires workspace authentication and is read-only.

For HDFC Bank, select **HDFC Bank Limited — HDB · NYSE · USD** for the current US-data workflow. `HDFCBANK.NS` (NSE/INR) and `HDFCBANK.BO` (BSE/INR) are different listings. Search visibility is not a guarantee of Alpaca eligibility. NSE/BSE execution is unsupported; all existing paper-only eligibility, risk, allowlist and human-approval checks remain enforced.

Lookup combines FMP's stable `search-name` and `search-symbol` results, deduplicates by ticker, preserves exchange/currency and escapes labels in the browser. An empty search is distinguished from total provider failure. Offline mock mode searches only the synthetic Demo Company.

## What changed for missing financials

The current FMP credential returns HTTP 402 for several HDB datasets. That is surfaced as `access_restricted`, without retrying the same rejected request or exposing provider response bodies. This change does not unlock a subscription or bypass access controls.

For the explicitly supported HDFC listings, restricted statement/ratio/metric tools can return the bank's [public September 2026 earnings release](https://www.hdfc.bank.in/content/dam/hdfcbankpws/in/en/pdf/press-release/2026/q4-oct-dec/october/press-release-september-2026.pdf), published October 17, 2026. It is labeled `issuer-financial-release`, retains the reporting period and INR currency, and explains that it is a dated alternative rather than a normalized vendor dataset. One disclosure is fetched per symbol per provider instance, even if tools ask for multiple equivalent datasets concurrently. Missing ratios or statement fields must remain unavailable.

The release URL and reporting date are curated, not automatically discovered. They must be updated when a newer issuer disclosure is verified. The report must state the source period, never claim that an older release is current. No generic public-source fallback is claimed for other companies yet; their access errors remain visible.

Restricted quote/market-cap tools may return the available FMP **profile snapshot**, explicitly marked as not an executable live quote. Order execution still obtains its own broker quote. Provider errors other than the recognized access restriction do not silently trigger alternatives.

The existing public reader now accepts text PDFs with the same DNS/IP pinning, redirect validation, response-byte and time limits as HTML. It rejects encrypted, excessive-page and malformed PDFs. PDF parsing uses the already-installed optional `rag` extra (`pypdf`); no dependency version was changed. Scanned documents without extracted text are not fabricated.

## Research behavior

The supervisor remains dynamic. Instructions now emphasize obtaining both financial evidence and news for investment research and finishing once coverage is obtained. The financial worker stores source artifacts without echoing entire documents in a second model response. The summarizer is instructed to include financials, news, risks, bull/bear cases and limitations, with dates, currencies, standalone/consolidated distinctions and citations. It must distinguish bank INR figures from USD ADR prices and label stale news.

These instructions do not override deadlines, validation, missing-source failures, the critic, risk assessment or human approvals. No model can execute a trade. A report should be treated as complete only when its persisted status and actual evidence support that description.

## Verification

Run `uv run --no-sync python -m pytest -q -p no:cacheprovider` and `node tests/frontend.test.mjs`. The focused real-browser check is `uv run --no-project --with playwright --python .venv/Scripts/python.exe scripts/company_lookup_smoke.py`; it uses an isolated mock workspace and submits no orders.
