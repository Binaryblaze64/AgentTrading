import asyncio
import time

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.graph import build_app
from langgraph_fin_agent.providers.financial import MockFinancialProvider, ProviderError
from langgraph_fin_agent.providers.web import MockWebReader
from langgraph_fin_agent.schemas import ResearchSummary
from test_regression import ScriptedModel


async def run(
    model, *, provider=None, settings=None, query="Research DEMO", web_reader=None
):
    app = build_app(
        model=model,
        provider=provider or MockFinancialProvider(),
        web_reader=web_reader or MockWebReader(),
        settings=settings,
    )
    return await app.ainvoke(
        {"messages": [HumanMessage(content=query)]},
        {"configurable": {"thread_id": "test"}},
    )


async def test_bad_citation_rejected():
    class BadCitation(ScriptedModel):
        def with_structured_output(self, schema, **kwargs):
            if schema is ResearchSummary:
                return RunnableLambda(
                    lambda _: schema(text="Unverified claim", citations=["invented"])
                )
            return super().with_structured_output(schema, **kwargs)

    result = await run(BadCitation(routes=["Financial_Data_Agent", "FINISH"]))
    assert result["status"] == "incomplete"
    assert result["errors"][-1].code == "invalid_summary"
    assert "Unverified claim" not in result["messages"][-1].content
    assert result["evidence"]


async def test_invalid_model_route_is_safe():
    class InvalidRoute(ScriptedModel):
        def with_structured_output(self, schema, **kwargs):
            return RunnableLambda(lambda _: {"next": "execute_order"})

    result = await run(InvalidRoute())
    assert result["status"] == "failed"
    assert result["errors"][0].code == "invalid_route"


async def test_slow_supervisor_and_total_deadline():
    class Slow(ScriptedModel):
        def with_structured_output(self, schema, **kwargs):
            async def slow(_):
                await asyncio.sleep(1)

            return RunnableLambda(slow)

    started = time.monotonic()
    result = await run(Slow(), settings=Settings(run_timeout=0.03, node_timeout=0.5))
    assert time.monotonic() - started < 0.5
    assert result["status"] == "failed"
    assert result["errors"][0].code == "timeout"


async def test_worker_timeout():
    class SlowProvider:
        async def fetch(self, *args, **kwargs):
            await asyncio.sleep(1)

    result = await run(
        ScriptedModel(routes=["Financial_Data_Agent"]),
        provider=SlowProvider(),
        settings=Settings(node_timeout=0.02),
    )
    assert result["status"] == "failed"
    assert any(e.code == "timeout" for e in result["errors"])


async def test_partial_evidence_survives_web_failure():
    class BrokenWeb:
        async def read(self, url):
            raise ProviderError("unavailable")

    result = await run(
        ScriptedModel(routes=["Financial_Data_Agent", "Web_Research_Agent", "FINISH"]),
        web_reader=BrokenWeb(),
    )
    assert result["status"] == "incomplete"
    assert result["evidence"]
    assert result["summary"].citations
    assert result["errors"][0].code == "unavailable"


async def test_turn_reset_retains_history_not_old_evidence():
    model = ScriptedModel(routes=["Financial_Data_Agent", "FINISH", "FINISH"])
    app = build_app(model=model, provider=MockFinancialProvider())
    config = {"configurable": {"thread_id": "same"}}
    first = await app.ainvoke({"messages": [HumanMessage(content="DEMO")]}, config)
    second = await app.ainvoke(
        {"messages": [HumanMessage(content="New question")]}, config
    )
    assert first["status"] == "complete"
    assert second["status"] == "failed"
    assert second["evidence"] == {}
    assert second["steps"] == 1
    assert second["run_id"] != first["run_id"]
    assert len(second["messages"]) > len(first["messages"])
    assert not set(second["summary"].citations) & set(first["evidence"])


async def test_parallel_sessions_keep_evidence_separate():
    class AlwaysFinancialThenFinish(ScriptedModel):
        def with_structured_output(self, schema, **kwargs):
            if schema is ResearchSummary:
                return super().with_structured_output(schema, **kwargs)

            def route(prompt):
                messages = prompt.to_messages()
                recent = messages[-2]
                return schema(
                    next="FINISH"
                    if recent.name == "Financial_Data_Agent"
                    else "Financial_Data_Agent"
                )

            return RunnableLambda(route)

    app = build_app(model=AlwaysFinancialThenFinish(), provider=MockFinancialProvider())

    async def invoke(thread):
        return await app.ainvoke(
            {"messages": [HumanMessage(content="DEMO")]},
            {"configurable": {"thread_id": thread}},
        )

    one, two = await asyncio.gather(invoke("one"), invoke("two"))
    assert one["status"] == two["status"] == "complete"
    assert set(one["evidence"]).isdisjoint(two["evidence"])


async def test_tool_call_budget_within_single_worker_step():
    class ManyCalls(ScriptedModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            calls = [
                {
                    "name": "get_stock_price",
                    "args": {"symbol": "DEMO"},
                    "id": f"call-{i}",
                    "type": "tool_call",
                }
                for i in range(5)
            ]
            return ChatResult(
                generations=[
                    ChatGeneration(message=AIMessage(content="", tool_calls=calls))
                ]
            )

    class Counting(MockFinancialProvider):
        calls = 0

        async def fetch(self, *args, **kwargs):
            self.calls += 1
            return await super().fetch(*args, **kwargs)

    provider = Counting()
    result = await run(
        ManyCalls(routes=["Financial_Data_Agent"]),
        provider=provider,
        settings=Settings(max_tool_calls=2, worker_steps=3),
    )
    assert provider.calls == 2
    assert result["status"] == "incomplete"
    assert any(e.code == "budget_exhausted" for e in result["errors"])


async def test_input_validation_without_model_call():
    result = await run(ScriptedModel(), query=" ")
    assert result["steps"] == 0
    assert result["errors"][0].code == "invalid_input"


def test_env_configuration(monkeypatch):
    monkeypatch.setenv("AGENTTRADE_MAX_ROUTES", "2")
    assert Settings.from_env().max_routes == 2
    monkeypatch.setenv("AGENTTRADE_MAX_ROUTES", "0")
    with pytest.raises(ValueError):
        Settings.from_env()


@pytest.mark.parametrize(
    "query,kind",
    [
        ("profile", "profile"),
        ("ratios", "ratios"),
        ("metrics", "key-metrics"),
        ("capitalization", "market-capitalization"),
        ("screen", "stock-screener"),
        ("income", "income-statement"),
        ("balance", "balance-sheet-statement"),
        ("cash flow", "cash-flow-statement"),
        ("price and web", "quote-short"),
    ],
)
async def test_offline_cli_app_all_capabilities(query, kind):
    from langgraph_fin_agent.main import configured_app

    app = configured_app(mock=True)
    result = await app.ainvoke(
        {"messages": [HumanMessage(content="DEMO " + query)]},
        {"configurable": {"thread_id": "demo"}},
    )
    assert result["status"] == "complete"
    assert kind in {item.kind for item in result["evidence"].values()}
    assert all(item.synthetic for item in result["evidence"].values())
    assert any(
        "Synthetic" in text or "synthetic" in text
        for text in result["summary"].limitations
    )
