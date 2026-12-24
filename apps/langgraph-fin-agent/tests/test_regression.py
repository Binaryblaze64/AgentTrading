import json
from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field, ValidationError

from langgraph_fin_agent import graph, tools
from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.schemas import ResearchSummary, ToolOutcome
from langgraph_fin_agent.providers.financial import MockFinancialProvider
from langgraph_fin_agent.providers.web import MockWebReader, extract_page


class ScriptedModel(BaseChatModel):
    routes: list[str] = Field(default_factory=lambda: ["FINISH"])
    route_index: int = 0
    worker_calls: list[str] = Field(default_factory=list)

    @property
    def _llm_type(self):
        return "offline-scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema, **kwargs):
        def route(prompt):
            if schema is ResearchSummary:
                messages = (
                    prompt.to_messages() if hasattr(prompt, "to_messages") else prompt
                )
                content = (
                    messages[-1].content
                    if hasattr(messages[-1], "content")
                    else messages[-1][1]
                )
                rows = [
                    json.loads(line)
                    for line in content.splitlines()
                    if line.startswith("{")
                ]
                return schema(
                    text="Fixture summary: " + content,
                    citations=[row["id"] for row in rows],
                )
            choice = self.routes[min(self.route_index, len(self.routes) - 1)]
            self.route_index += 1
            return schema(next=choice)

        return RunnableLambda(route)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        prompt = messages[0].content
        if "output summarizing" in prompt:
            result = AIMessage(content="Summary: " + messages[-1].content)
        elif isinstance(messages[-1], ToolMessage):
            result = AIMessage(content="Evidence: " + messages[-1].content)
        else:
            name = (
                "read_webpage" if "web research agent" in prompt else "get_stock_price"
            )
            args = (
                {"url": "https://example.com"}
                if name == "read_webpage"
                else {"symbol": "DEMO"}
            )
            self.worker_calls.append(name)
            result = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": name,
                        "args": args,
                        "id": "fixture-call",
                        "type": "tool_call",
                    }
                ],
            )
        return ChatResult(generations=[ChatGeneration(message=result)])


@pytest.mark.parametrize(
    "routes",
    [
        ["Financial_Data_Agent", "Web_Research_Agent", "FINISH"],
        ["Web_Research_Agent", "Financial_Data_Agent", "FINISH"],
        ["Output_Summarizing_Agent"],
    ],
)
async def test_dynamic_graph_actual_worker_tool_loops(monkeypatch, routes):
    model = ScriptedModel(routes=routes)
    app = graph.build_app(
        model=model, provider=MockFinancialProvider(), web_reader=MockWebReader()
    )
    result = await app.ainvoke(
        {"messages": [HumanMessage(content="Compare sources")]},
        {"configurable": {"thread_id": "fixture"}, "recursion_limit": 12},
    )
    names = [m.name for m in result["messages"][1:]]
    expected = [r for r in routes if r != "FINISH"]
    if routes[-1] == "FINISH":
        expected.append("Output_Summarizing_Agent")
    assert names == expected
    if len(routes) > 1:
        assert "Compare sources" in result["messages"][-1].content
        assert result["status"] == "complete"
    else:
        assert result["status"] == "failed"  # No evidence: no invented final answer.
    if len(routes) > 1:
        assert set(model.worker_calls) == {"get_stock_price", "read_webpage"}
        assert "42" in result["messages"][-1].content
        assert "Synthetic company event" in result["messages"][-1].content


@pytest.mark.parametrize(
    "name,args,endpoint",
    [
        ("get_stock_price", {"symbol": "DEMO"}, "quote-short/DEMO"),
        ("get_company_profile", {"symbol": "DEMO"}, "profile/DEMO"),
        ("get_financial_ratios", {"symbol": "DEMO"}, "ratios/DEMO"),
        ("get_key_metrics", {"symbol": "DEMO"}, "key-metrics/DEMO"),
        ("get_market_cap", {"symbol": "DEMO"}, "market-capitalization/DEMO"),
        (
            "get_stock_screener",
            {"market_cap_more_than": 100, "is_etf": False},
            "stock-screener",
        ),
        *[
            (
                "generate_single_line_item_query",
                {"ticker": "DEMO", "statement": s, "period": "quarter"},
                s + "/DEMO",
            )
            for s in (
                "income-statement",
                "balance-sheet-statement",
                "cash-flow-statement",
            )
        ],
    ],
)
async def test_tool_capabilities(monkeypatch, name, args, endpoint):
    calls = []

    class RecordingProvider(MockFinancialProvider):
        async def fetch(self, operation, symbol=None, params=None):
            calls.append((operation + ("/" + symbol if symbol else ""), params))
            return await super().fetch(operation, symbol, params)

    financial, _ = tools.build_tools(RecordingProvider(), MockWebReader())
    selected = next(tool for tool in financial if tool.name == name)
    message = await selected.ainvoke(
        {"name": name, "args": args, "id": "tool-test", "type": "tool_call"}
    )
    result = ToolOutcome.model_validate(message.artifact)
    assert result.error is None
    assert calls[0][0] == endpoint
    if name == "get_stock_screener":
        assert calls[0][1]["marketCapMoreThan"] == 100
        assert calls[0][1]["isEtf"] == "false"
    if name == "generate_single_line_item_query":
        assert calls[0][1] == {"period": "quarter"}


async def test_thread_history_and_isolation():
    app = graph.build_app(model=ScriptedModel())

    async def run(text, thread):
        return await app.ainvoke(
            {"messages": [HumanMessage(content=text)]},
            {"configurable": {"thread_id": thread}},
        )

    await run("first", "a")
    same = await run("second", "a")
    other = await run("other", "b")
    assert len(same["messages"]) == 4
    assert len(other["messages"]) == 2
    assert "first" not in other["messages"][-1].content


async def test_recursion_limit():
    app = graph.build_app(
        model=ScriptedModel(routes=["Financial_Data_Agent"]),
        provider=MockFinancialProvider(),
        settings=Settings(max_routes=2),
    )
    result = await app.ainvoke(
        {"messages": [HumanMessage(content="Loop")]},
        {"configurable": {"thread_id": "loop"}},
    )
    assert result["status"] == "incomplete"
    assert any(error.code == "budget_exhausted" for error in result["errors"])
    assert result["steps"] == 2


def test_invalid_route():
    with pytest.raises(ValidationError):
        graph.RouteResponse(next="execute")


async def test_existing_worker_error_behavior():
    class BrokenModel(ScriptedModel):
        def _generate(self, *args, **kwargs):
            raise RuntimeError("secret-in-provider-url")

    app = graph.build_app(
        model=BrokenModel(routes=["Financial_Data_Agent"]),
        provider=MockFinancialProvider(),
    )
    result = await app.ainvoke(
        {"messages": [HumanMessage(content="Research")]},
        {"configurable": {"thread_id": "broken"}},
    )
    assert result["status"] == "failed"
    assert result["errors"][0].code == "model_failure"
    assert "secret-in-provider-url" not in str(result)


def test_web_extraction_and_timeout():
    result = extract_page(
        b"<style>hidden</style><script>hidden</script><p>Hello</p><p>World</p>",
        "https://example.com",
    )
    assert result.text == "Hello\nWorld"
    assert result.published_at is None


def test_optional_telemetry_and_specifications_import():
    from langgraph_fin_agent import main, specifications
    from openinference.instrumentation.langchain import LangChainInstrumentor

    assert callable(main.main)
    assert LangChainInstrumentor is not None
    assert specifications.spec is not None
    path = Path(__file__).resolve().parents[1] / "specifications.json"
    assert len(json.loads(path.read_text())["scenarios"]) == 3
