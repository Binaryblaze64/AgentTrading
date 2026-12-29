# NVIDIA same-model inference diagnostic

Model remains `moonshotai/kimi-k3.1-pro`; no alternative provider or model was invoked. No orders were submitted. Diagnostics use a tiny neutral prompt, low reasoning effort and 256 maximum output tokens, outside LangGraph, to distinguish hosted inference availability from application orchestration.

## Observations

- The authenticated NVIDIA model catalog previously returned HTTP 200 and listed the requested model. Catalog access does not establish successful inference.
- Structured inference through the installed SDK previously timed out after 121.3 seconds.
- A direct streaming request received no response headers before its 60-second read timeout (60.5 seconds elapsed).
- A direct non-streaming request with `NVCF-POLL-SECONDS: 5` returned HTTP 504 after 7.94 seconds on 2026-12-29 at 04:48 UTC. Request ID: `8b591b7e-2d77-4d8d-ae6e-b5ca0cf47e08`. This short server wait is diagnostic only and is **not** an application configuration change or proof that the default server wait fails.
- The final direct non-streaming test used the default server wait, no poll-header override and a 330-second total client deadline. **NVIDIA returned HTTP 504 after 302.5 seconds**, before the client deadline. Started: **2026-12-29 04:49:27 UTC**. Request ID: **`d54e7d0e-39c6-43aa-aa8e-7c366ee0b4c5`**. The sanitized result is stored locally at `apps/langgraph-fin-agent/data/diagnostics/nvidia-default-wait.json`.

Conclusion: the final failure came from NVIDIA's hosted inference service, independently of the application's 120-second node timeout. No successful inference or end-to-end HDB research completion was obtained. Increasing the application timeout beyond this gateway failure cannot by itself make the model answer. Further automatic retries were stopped after these bounded tests; the model selection and production budgets were left unchanged.

The direct tests read the existing local NVIDIA credential without printing it. Reports contain timing, status and request IDs only; no prompts containing private portfolio information, responses, reasoning, or credentials are recorded.

## Independent HDB data checks

| Source | Result |
|---|---|
| FMP HDB profile | Parsed successfully; one real record |
| FMP HDB income statement | HTTP 402; unavailable with the current access |
| FMP HDB ratios | HTTP 402; unavailable with the current access |
| Alpaca HDB news | Parsed successfully; one real record |
| Alpaca HDB daily bars | Parsed successfully; 81 real records |

These are source-access checks, not a completed investment analysis. A future successful research report must disclose the financial-statement/ratio gaps and must not invent missing bank-specific metrics. No evidence or completed run was injected into the user's research history.

## References and escalation

NVIDIA's [model API reference](https://build.nvidia.com/moonshotai/kimi-k3_1-pro/apireference) documents the endpoint and streaming parameters. Other users have reported [HTTP 504 for the same hosted model](https://forums.developer.nvidia.com/t/hosted-api-kimi-k3-1-pro-and-minimax-m3-1-flash-return-http-504-after-303-s-other-models-work-with-the-same-key/393656) and [high latency and incomplete streams](https://forums.developer.nvidia.com/t/high-latency-and-frequent-timeouts-on-free-endpoint-moonshotai-kimi-k3-1-pro/390430). These are community reports, not an official incident confirmation or resolution timeline.

Provide NVIDIA support the model ID, endpoint, UTC timestamp, HTTP 504 status, 302.5-second elapsed time and final request ID above. Never send the API key. No support message has been sent on the user's behalf. Local timeout changes cannot repair an unavailable hosted inference service. Once the same-model endpoint returns successful inference, rerun the actual HDB workflow and verify its evidence, citations and declared limitations before claiming completion.
