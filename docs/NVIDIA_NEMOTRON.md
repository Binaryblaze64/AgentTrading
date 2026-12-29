# NVIDIA Nemotron setup

The user-selected live model is now **`nvidia/nemotron-3.5-super-vl-120b-a12b`**, replacing Kimi. There is no automatic provider or model fallback. The existing `NVIDIA_API_KEY` is reused privately from the process environment or an explicitly loaded `.env` file. Old Kimi diagnostic records remain historical; they do not describe this model's availability.

From `apps/langgraph-fin-agent`, stop the old server and start:

```powershell
uv run --no-sync python -m langgraph_fin_agent.api --env-file .env --paper --port 8000
```

Open `http://127.0.0.1:8000/ui` and reconnect with the new temporary login token printed by the launcher. Start a new research run after switching models; an old failed run is not automatically rerun. Set `AGENTTRADE_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b` for normal environment-configured CLI/API launches. The local ignored `.env` and `.env.example` have been updated.

For NVIDIA inference with mock market data/broker, use `--nvidia` instead of `--paper`. The old `--kimi` flag remains a compatibility alias for this same NVIDIA launcher; it now selects Nemotron too and retains the existing `data/web-kimi` directory to avoid losing local history. `--demo` stays fully offline. The paper workspace still uses `data/web-paper`.

## Adapter decisions

- Reuse the existing SDK and fixed NVIDIA endpoint; no dependency changes.
- Use the supplied sampling configuration: temperature 1, top-p 0.95, seed 42, maximum output tokens 16,384 and `chat_template_kwargs.enable_thinking=true`. Remove Kimi-specific `reasoning_effort`.
- Enable parallel tool calls for ordinary workers. Structured contracts select their named schema tool and disable parallel calls for that single response. This is supported by the [Nemotron API reference](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference).
- Retain non-streaming SDK aggregation for validated graph results. The UI continues to receive safe lifecycle events. Provider reasoning content is not printed as in the supplied demonstration snippet.
- Preserve the dynamic supervisor, every worker/tool, memory, deterministic risk checks, human approvals and paper-only execution. Model selection does not grant trading authority or change the empty default paper symbol allowlist.
- Retain bounded 120-second node / 300-second run launcher defaults and zero automatic SDK retries. Real-document embeddings are still a separate capability; this model switch does not add an embedding endpoint.

The initial live structured-routing check succeeded in 4.1 seconds. The HDB financial statement and ratio endpoints previously returned FMP HTTP 402, so changing the LLM does not unlock those datasets. Research must disclose any unavailable evidence instead of inventing values.
