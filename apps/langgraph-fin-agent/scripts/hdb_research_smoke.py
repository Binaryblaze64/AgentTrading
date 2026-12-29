"""Opt-in live HDB research validation; no broker or trading tools are constructed."""

import asyncio, json, time
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_core.callbacks import AsyncCallbackHandler
from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.graph import build_app, MEMBERS


class Events(AsyncCallbackHandler):
    async def on_chain_start(self, serialized, inputs, **kwargs):
        name = kwargs.get("name", "")
        if name in MEMBERS + ["Supervisor_Agent"]:
            print("Started:", name, flush=True)


async def main():
    load_dotenv(".env")
    settings = Settings(node_timeout=120, run_timeout=300)
    query = "Research HDFC Bank (NYSE ADR HDB) for a potential long-term investment. Include financial results, asset quality, deposit and loan growth, profitability, recent news, financial and business risks, bull and bear cases. Cite sources and dates, preserve currencies and reporting periods, distinguish facts from assumptions and identify unavailable data. Do not execute a trade."
    started = time.monotonic()
    async with asyncio.timeout(320):
        result = await build_app(settings=settings).ainvoke(
            {
                "messages": [
                    HumanMessage(
                        query, additional_kwargs={"analysis_scope": {"symbol": "HDB"}}
                    )
                ]
            },
            {"configurable": {"thread_id": str(uuid4())}, "callbacks": [Events()]},
        )
    report = {
        "model": settings.model,
        "status": result["status"],
        "summary": result["summary"].model_dump(mode="json"),
        "errors": [e.model_dump(mode="json") for e in result["errors"]],
        "evidence": [e.model_dump(mode="json") for e in result["evidence"].values()],
        "events": result["events"],
        "elapsed_seconds": round(time.monotonic() - started, 1),
    }
    folder = Path("data/diagnostics")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "hdb-financials-news-research.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    kinds = {e["kind"] for e in report["evidence"]}
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in ("summary", "evidence")}
        ),
        flush=True,
    )
    print("Evidence kinds:", sorted(kinds), flush=True)
    assert report["status"] == "complete", "Research did not complete"
    assert {"issuer-financial-release", "news"} <= kinds, (
        "Missing financials/news coverage"
    )
    assert "risk" in report["summary"]["text"].lower(), "Missing risk discussion"
    assert report["summary"]["citations"], "Missing citations"
    text = (
        "# HDFC Bank (HDB): research report\n\nModel: "
        + settings.model
        + "\n\n"
        + report["summary"]["text"]
        + "\n\n## Limitations\n\n"
        + "\n".join("- " + x for x in report["summary"]["limitations"])
        + "\n\n## Sources\n\n"
        + "\n".join(
            "- "
            + e["id"]
            + ": "
            + e["source"]
            + " (published "
            + str(e.get("published_at"))
            + ")"
            for e in report["evidence"]
        )
    )
    (folder / "HDFC-Bank-research.md").write_text(text, encoding="utf-8")
    print("Verified complete financials/news/risks report saved.", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
