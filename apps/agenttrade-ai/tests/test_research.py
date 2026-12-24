import asyncio

import pytest
from pydantic import ValidationError

from agenttrade_ai.config import Settings
from agenttrade_ai.llm import MockSummaryModel, build_summary_model
from agenttrade_ai.orchestration.graph import run_research
from agenttrade_ai.providers import MockFinancialProvider, parse_statement
from agenttrade_ai.schemas import ResearchSummary, UserRequest


def request(**kwargs):
    return UserRequest(query="Summarize fundamentals", symbol="DEMO", **kwargs)


async def test_research_end_to_end():
    result = await run_research(request())
    assert result.status == "complete"
    assert result.evidence.synthetic is True
    assert result.evidence.total_debt == 0
    assert result.evidence.operating_cash_flow is None
    assert result.events == ["supervisor:fundamental", "fundamental:complete", "summary:complete"]
    assert "Synthetic" in result.summary.text


async def test_overview_skips_provider():
    class Forbidden:
        async def fundamentals(self, symbol):
            raise AssertionError("Must not invoke provider")

    result = await run_research(request(task="overview"), provider=Forbidden())
    assert result.status == "complete"
    assert result.evidence is None
    assert result.events == ["supervisor:summary", "summary:complete"]


async def test_runs_are_isolated():
    first, second = await asyncio.gather(run_research(request()), run_research(request()))
    assert first.run_id != second.run_id
    assert first.events == second.events
    assert len(first.events) == 3


async def test_failure_is_sanitized():
    class Broken:
        async def fundamentals(self, symbol):
            raise RuntimeError("secret-key-in-provider-url")

    result = await run_research(request(), provider=Broken())
    assert result.status == "failed"
    assert result.error == "provider_failure"
    assert result.summary is None
    assert "secret-key" not in result.model_dump_json()


async def test_timeout():
    class Slow:
        async def fundamentals(self, symbol):
            await asyncio.sleep(1)

    result = await run_research(request(), Settings(timeout_seconds=0.01), provider=Slow())
    assert result.error == "timeout"


async def test_wrong_symbol_rejected():
    result = await run_research(UserRequest(query="Research", symbol="AAPL"))
    assert result.status == "failed"


async def test_invalid_model_output_rejected():
    class Invalid:
        async def summarize(self, request, evidence):
            return {"text": "", "trade": "BUY"}

    result = await run_research(request(), model=Invalid())
    assert result.status == "failed"


@pytest.mark.parametrize(
    "changes", [{"intent": "trade"}, {"symbol": "../bad"}, {"query": " "}, {"task": "execute"}]
)
def test_request_validation(changes):
    data = {"query": "Research", "symbol": "DEMO"} | changes
    with pytest.raises(ValidationError):
        UserRequest(**data)


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "not-a-number"])
def test_financial_parser_rejects_invalid_numbers(bad):
    with pytest.raises(ValidationError):
        parse_statement(
            "DEMO",
            {
                "symbol": "DEMO",
                "date": "2025-12-31",
                "observed_at": "2026-01-15T00:00:00Z",
                "source": "fixture://demo",
                "synthetic": True,
                "revenue": bad,
            },
        )


async def test_parser_missing_zero_and_roundtrip():
    data = await MockFinancialProvider().fundamentals("DEMO")
    assert data.revenue == 1000000
    assert data.total_debt == 0
    assert data.operating_cash_flow is None
    assert data.observed_at.utcoffset().total_seconds() == 0


def test_mock_factory_and_config():
    assert isinstance(build_summary_model(Settings()), MockSummaryModel)
    with pytest.raises(ValidationError):
        Settings(llm_provider="unknown")
    with pytest.raises(ValidationError):
        Settings(timeout_seconds=0)
    with pytest.raises(ValidationError):
        ResearchSummary(text="", unknown="field")


async def test_openai_adapter_with_fake_sdk(monkeypatch):
    import langchain_openai

    captured = {}

    class FakeChat:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def with_structured_output(self, schema):
            assert schema is ResearchSummary
            return self

        async def ainvoke(self, messages):
            assert "fixture://synthetic" in messages[1][1]
            return {"text": "Fixture summary", "limitations": ["Synthetic"]}

    monkeypatch.setattr(langchain_openai, "ChatOpenAI", FakeChat)
    model = build_summary_model(Settings(llm_provider="openai", model="test-model"))
    result = await run_research(request(), model=model)
    assert result.status == "complete"
    assert captured["model"] == "test-model"
    assert captured["max_retries"] == 0


async def test_provider_symbol_mismatch():
    class Mismatch:
        async def fundamentals(self, symbol):
            data = await MockFinancialProvider().fundamentals("DEMO")
            return data.model_copy(update={"symbol": "WRONG"})

    result = await run_research(request(), provider=Mismatch())
    assert result.error == "provider_failure"


def test_parser_error_response():
    with pytest.raises(ValueError):
        parse_statement("DEMO", {"Error Message": "Unavailable"})
