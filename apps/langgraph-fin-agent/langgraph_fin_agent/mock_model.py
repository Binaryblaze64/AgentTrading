"""Deterministic offline demonstration model, never presented as AI inference."""

import json

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from .schemas import ResearchSummary
from .rag.models import RewrittenQueries
from .memory.models import ReflectionDraft
from .agents.contracts import (
    TechnicalInterpretation,
    NewsInterpretation,
    StrategyDraft,
    CriticReview,
)


class MockResearchModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "synthetic-research-demo"

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema, **kwargs):
        def respond(prompt):
            messages = (
                prompt.to_messages() if hasattr(prompt, "to_messages") else prompt
            )
            if schema is RewrittenQueries:
                last = (
                    messages[-1].content
                    if hasattr(messages[-1], "content")
                    else messages[-1][1]
                )
                query = json.loads(last)["original_query"]
                alternative = query.replace("cash", "liquidity").replace(
                    "sales", "revenue"
                )
                return schema(queries=(alternative,) if alternative != query else ())
            if schema is ReflectionDraft:
                last = (
                    messages[-1].content
                    if hasattr(messages[-1], "content")
                    else messages[-1][1]
                )
                data = json.loads(last)
                return schema(
                    summary="Synthetic reflection on recorded evidence, not a performance claim.",
                    observations=(
                        "The record distinguishes research from observed execution.",
                    ),
                    mistakes=(),
                    lessons=(
                        "Keep evidence and execution observations linked; recheck current conditions.",
                    ),
                    uncertainties=(
                        "Subsequent trade performance and causal attribution are not established.",
                    ),
                    references=tuple(data["allowed_references"]),
                )
            if schema in (
                TechnicalInterpretation,
                NewsInterpretation,
                StrategyDraft,
                CriticReview,
            ):
                last = (
                    messages[-1].content
                    if hasattr(messages[-1], "content")
                    else messages[-1][1]
                )
                data = json.loads(last)
                if schema is TechnicalInterpretation:
                    return schema(
                        summary="Synthetic upward trend; indicator values are calculated in Python.",
                        citations=(data["id"],),
                        risks=("Synthetic data; not a forecast.",),
                    )
                if schema is NewsInterpretation:
                    return schema(
                        summary="Synthetic launch with mixed outlook.",
                        articles=tuple(
                            {
                                "evidence_id": e["id"],
                                "sentiment": "mixed",
                                "catalyst": "Synthetic product launch",
                                "risk": "Uncertain demand and execution costs",
                            }
                            for e in data
                        ),
                    )
                ids = tuple(
                    e["id"] for e in data["evidence"] if e["kind"] != "daily-bars"
                )
                if schema is StrategyDraft:
                    return schema(
                        symbol=data["symbol"],
                        decision="HOLD",
                        quantity=0,
                        limit_price="42.00",
                        evidence=ids,
                        rationale="Synthetic learning fixture; insufficient basis for a trade.",
                        fundamental_summary="Synthetic company fundamentals.",
                        technical_summary="Deterministic synthetic trend indicators.",
                        sentiment_summary="Synthetic mixed product-launch sentiment.",
                        risks=("Synthetic evidence and uncalibrated model output.",),
                        horizon="Educational only",
                    )
                return schema(verdict="accept", issues=(), citations=ids)
            if schema is ResearchSummary:
                last = (
                    messages[-1].content
                    if hasattr(messages[-1], "content")
                    else messages[-1][1]
                )
                rows = [
                    json.loads(line)
                    for line in last.splitlines()
                    if line.startswith("{")
                ]
                return schema(
                    text="Synthetic demonstration evidence: "
                    + "; ".join(row["kind"] for row in rows),
                    citations=[row["id"] for row in rows],
                    limitations=["Deterministic mock model; no LLM inference used."],
                )
            start = max(
                i
                for i, message in enumerate(messages)
                if isinstance(message, HumanMessage)
            )
            turn = messages[start:]
            names = {message.name for message in turn}
            query = turn[0].content.lower()
            memory_route = (
                "Reflection_Agent"
                if "reflect" in query
                else "Portfolio_History_Agent"
                if "portfolio history" in query
                else "Memory_Recall_Agent"
                if any(
                    word in query for word in ("recall", "remember", "past research")
                )
                else None
            )
            if memory_route:
                return schema(next="FINISH" if memory_route in names else memory_route)
            document_query = any(
                word in query
                for word in ("document", "filing", "transcript", "annual report")
            )
            if document_query and "Financial_RAG_Agent" not in names:
                choice = "Financial_RAG_Agent"
            elif document_query and "strategy" not in query:
                choice = "FINISH"
            elif "Financial_Data_Agent" not in names:
                choice = "Financial_Data_Agent"
            elif any(
                word in query for word in ("strategy", "technical", "news")
            ) and not names.intersection(
                {"Analysis_Batch", "Technical_Analysis_Agent", "News_Sentiment_Agent"}
            ):
                tasks = (
                    ("technical", "news")
                    if "strategy" in query or ("technical" in query and "news" in query)
                    else ("technical",)
                    if "technical" in query
                    else ("news",)
                )
                return schema(next="Analysis_Batch", tasks=tasks)
            elif "strategy" in query:
                choice = "Strategy_Agent"
            elif "web" in query and "Web_Research_Agent" not in names:
                choice = "Web_Research_Agent"
            else:
                choice = "FINISH"
            return schema(next=choice)

        return RunnableLambda(respond)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if isinstance(messages[-1], ToolMessage):
            response = AIMessage(content="Synthetic evidence retrieved.")
        else:
            query = next(
                m.content.lower()
                for m in reversed(messages)
                if isinstance(m, HumanMessage)
            )
            if "web research agent" in messages[0].content:
                name, args = "read_webpage", {"url": "https://example.com"}
            else:
                name, args = "get_stock_price", {"symbol": "DEMO"}
                choices = [
                    ("profile", "get_company_profile"),
                    ("ratio", "get_financial_ratios"),
                    ("metric", "get_key_metrics"),
                    ("capitalization", "get_market_cap"),
                ]
                for keyword, tool in choices:
                    if keyword in query:
                        name = tool
                if "strategy" in query:
                    name = "get_company_profile"
                if "screen" in query:
                    name, args = "get_stock_screener", {}
                for keyword, statement in [
                    ("income", "income-statement"),
                    ("balance", "balance-sheet-statement"),
                    ("cash", "cash-flow-statement"),
                ]:
                    if keyword in query:
                        name, args = (
                            "generate_single_line_item_query",
                            {"ticker": "DEMO", "statement": statement},
                        )
            response = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": name,
                        "args": args,
                        "id": "demo-tool-call",
                        "type": "tool_call",
                    }
                ],
            )
        return ChatResult(generations=[ChatGeneration(message=response)])
