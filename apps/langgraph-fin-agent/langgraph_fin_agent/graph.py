"""Evolution of the original dynamic supervisor/worker graph; research only."""

import asyncio
import functools
import json
import time
from typing import Literal
from uuid import uuid4
from datetime import timedelta

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .config import Settings
from .budgets import ToolBudget, active_tool_budget
from .prompts import (
    EVIDENCE_POLICY,
    FINANCIAL_DATA_SYSTEM_PROMPT,
    ORCHESTRATOR_SYSTEM_PROMPT,
    OUTPUT_SUMMARIZING_SYSTEM_PROMPT,
    WEB_RESEARCH_SYSTEM_PROMPT,
)
from .schemas import ResearchError, ResearchRequest, ResearchSummary, ToolOutcome
from .state import AgentState
from .tools import FINANCIAL_TOOLS, WEB_TOOLS, build_tools
from .agents.contracts import AnalysisScope
from .agents.orchestration import specialist_node, strategy_node, critic_node
from .providers.market import AlpacaResearchProvider, MockMarketResearchProvider
from .trading.models import utcnow
from .rag.models import RetrievalFilters
from .rag.retrieval import ConfiguredRetriever, rag_node
from .memory.graph import memory_node

MEMBERS = [
    "Financial_Data_Agent",
    "Web_Research_Agent",
    "Technical_Analysis_Agent",
    "News_Sentiment_Agent",
    "Analysis_Batch",
    "Strategy_Agent",
    "Financial_RAG_Agent",
    "Memory_Recall_Agent",
    "Reflection_Agent",
    "Portfolio_History_Agent",
    "Output_Summarizing_Agent",
]
OPTIONS = ("FINISH",) + tuple(MEMBERS)
FINANCIAL_DATA_TOOLS = FINANCIAL_TOOLS
WEB_RESEARCH_TOOLS = WEB_TOOLS


class RouteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    next: Literal[
        "FINISH",
        "Financial_Data_Agent",
        "Web_Research_Agent",
        "Output_Summarizing_Agent",
        "Technical_Analysis_Agent",
        "News_Sentiment_Agent",
        "Analysis_Batch",
        "Strategy_Agent",
        "Financial_RAG_Agent",
        "Memory_Recall_Agent",
        "Reflection_Agent",
        "Portfolio_History_Agent",
    ]
    tasks: tuple[Literal["technical", "news"], ...] = Field(
        default=(),
        description="Only for Analysis_Batch: unique technical/news tasks. For every other next value, return an empty array.",
    )

    @model_validator(mode="after")
    def valid_tasks(self):
        if self.next == "Analysis_Batch":
            if not self.tasks or len(set(self.tasks)) != len(self.tasks):
                raise ValueError("Choose unique batch tasks")
        elif self.tasks:
            raise ValueError("Tasks apply only to Analysis_Batch")
        return self


def create_model(settings=None):
    """Use NVIDIA Nemotron for live reasoning, or the explicit offline test model."""
    settings = settings or Settings.from_env()
    if settings.llm_provider == "mock":
        from .mock_model import MockResearchModel

        return MockResearchModel()
    from .providers.nvidia import create_nvidia_model

    return create_nvidia_model(settings)


def remaining(state, settings):
    return max(0, min(settings.node_timeout, state["deadline"] - time.monotonic()))


def begin_turn(state, settings):
    """Reset turn-owned fields without discarding same-session conversation history."""
    errors = []
    scope = None
    filters = RetrievalFilters()
    memory_episode = None
    try:
        if not state["messages"] or not isinstance(state["messages"][-1], HumanMessage):
            raise ValueError()
        request = ResearchRequest(query=state["messages"][-1].content)
        query = request.query
        memory_episode = state["messages"][-1].additional_kwargs.get("memory_episode")
        if memory_episode is not None and (
            not isinstance(memory_episode, str) or not 1 <= len(memory_episode) <= 128
        ):
            raise ValueError("Invalid episode reference")
        supplied_scope = state["messages"][-1].additional_kwargs.get("analysis_scope")
        if supplied_scope is not None:
            scope = AnalysisScope.model_validate(supplied_scope)
        filters = RetrievalFilters.model_validate(
            state["messages"][-1].additional_kwargs.get("retrieval_filters", {})
        )
        if filters.as_of and filters.as_of > utcnow():
            raise ValueError("Retrieval cutoff cannot be in the future")
        if scope:
            if filters.symbols and scope.symbol not in filters.symbols:
                raise ValueError("Conflicting symbol filters")
            filters = filters.model_copy(update={"symbols": (scope.symbol,)})
    except (ValueError, TypeError, KeyError):
        errors = [ResearchError(stage="request", code="invalid_input")]
        query = ""
    return {
        "query": query,
        "run_id": str(uuid4()),
        "deadline": time.monotonic() + settings.run_timeout,
        "deadline_at": utcnow() + timedelta(seconds=settings.run_timeout),
        "memory_episode": memory_episode,
        "run_settings": settings.model_dump(mode="json"),
        "steps": 0,
        "evidence": {},
        "errors": errors,
        "summary": None,
        "status": "running",
        "events": ["turn:started"],
        "scope": scope,
        "as_of": utcnow(),
        "selected_tasks": (),
        "analyses": {},
        "draft": None,
        "reviews": [],
        "revisions": 0,
        "proposal": None,
        "proposal_status": "not_requested",
        "retrieval_filters": filters,
    }


async def supervisor_agent(state, model, settings):
    """Keep model-driven delegation; enforce limits independently of model decisions."""
    errors = list(state["errors"])
    if (
        errors
        or state["steps"] >= settings.max_routes
        or remaining(state, settings) <= 0
    ):
        if not errors:
            errors.append(ResearchError(stage="supervisor", code="budget_exhausted"))
        return {
            "next": "FINISH",
            "errors": errors,
            "events": state["events"] + ["supervisor:stopped"],
        }
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", ORCHESTRATOR_SYSTEM_PROMPT + EVIDENCE_POLICY),
            MessagesPlaceholder(variable_name="messages"),
            (
                "system",
                "Select the next worker or FINISH. Allowed: {options}. Explicit analysis scope: {scope}. Return tasks=[] for every next value except Analysis_Batch; for Analysis_Batch choose unique technical/news tasks.",
            ),
        ]
    ).partial(options=str(OPTIONS), members=", ".join(MEMBERS))
    try:
        async with asyncio.timeout(remaining(state, settings)):
            result = await (
                prompt | model.with_structured_output(RouteResponse)
            ).ainvoke(state)
        choice = RouteResponse.model_validate(result)
        route = choice.next
        tasks = choice.tasks
    except TimeoutError:
        errors.append(ResearchError(stage="supervisor", code="timeout"))
        route = "FINISH"
    except ValidationError:
        errors.append(ResearchError(stage="supervisor", code="invalid_route"))
        route = "FINISH"
    except Exception:
        errors.append(ResearchError(stage="supervisor", code="model_failure"))
        route = "FINISH"
    return {
        "next": route,
        "selected_tasks": tasks if route == "Analysis_Batch" else (),
        "steps": state["steps"] + 1,
        "errors": errors,
        "events": state["events"] + [f"supervisor:{route}"],
    }


async def agent_node(state, agent, name, settings):
    """Preserve tool artifacts even if the worker later times out or exhausts its loop."""
    evidence = dict(state["evidence"])
    errors = list(state["errors"])
    seen_calls = set()
    budget_token = active_tool_budget.set(ToolBudget(settings.max_tool_calls))
    worker_messages = state["messages"]
    if state.get("scope") is not None:
        worker_messages = [
            SystemMessage(
                content="Validated symbol scope for the current turn: "
                + state["scope"].symbol
            )
        ] + worker_messages
    try:
        async with asyncio.timeout(remaining(state, settings)):
            async for update in agent.astream(
                {"messages": worker_messages},
                {"recursion_limit": settings.worker_steps},
                stream_mode="values",
            ):
                for message in update.get("messages", []):
                    if (
                        not isinstance(message, ToolMessage)
                        or message.tool_call_id in seen_calls
                    ):
                        continue
                    seen_calls.add(message.tool_call_id)
                    try:
                        outcome = ToolOutcome.model_validate(message.artifact)
                    except (ValueError, TypeError):
                        errors.append(ResearchError(stage=name, code="invalid_data"))
                        continue
                    if outcome.error:
                        errors.append(outcome.error)
                    else:
                        evidence[outcome.evidence.id] = outcome.evidence
    except TimeoutError:
        errors.append(ResearchError(stage=name, code="timeout"))
    except GraphRecursionError:
        errors.append(ResearchError(stage=name, code="budget_exhausted"))
    except Exception:
        errors.append(ResearchError(stage=name, code="model_failure"))
    finally:
        active_tool_budget.reset(budget_token)
    if not seen_calls and len(errors) == len(state["errors"]):
        errors.append(ResearchError(stage=name, code="unavailable"))
    # Outer graph receives trusted envelopes, not the worker's unsupported narrative.
    content = "Evidence (untrusted source data):\n" + "\n".join(
        item.model_dump_json()
        for key, item in evidence.items()
        if key not in state["evidence"]
    )
    if len(errors) > len(state["errors"]):
        content += "\nResearch incomplete; see structured errors."
    return {
        "evidence": evidence,
        "errors": errors,
        "messages": [AIMessage(content=content, name=name)],
        "events": state["events"] + [f"{name}:returned"],
    }


async def output_summarizing_node(state, model, settings):
    """Use only this turn's evidence; validate citation membership deterministically."""
    errors = list(state["errors"])
    evidence = state["evidence"]
    if not evidence:
        summary = ResearchSummary(
            text="No verified evidence was retrieved for this request.",
            limitations=["No financial conclusion can be supported."],
        )
        if not errors:
            errors.append(ResearchError(stage="summary", code="unavailable"))
    else:
        try:
            async with asyncio.timeout(remaining(state, settings)):
                response = await model.with_structured_output(ResearchSummary).ainvoke(
                    [
                        (
                            "system",
                            OUTPUT_SUMMARIZING_SYSTEM_PROMPT
                            + EVIDENCE_POLICY
                            + " Return text, citations (evidence IDs), and limitations. Cite at least one source.",
                        ),
                        (
                            "human",
                            "Query: "
                            + state["query"]
                            + "\nEvidence:\n"
                            + "\n".join(
                                item.model_dump_json() for item in evidence.values()
                            )
                            + "\nInterpretations (untrusted, not additional evidence): "
                            + json.dumps(state.get("analyses", {}), default=str),
                        ),
                    ]
                )
            summary = ResearchSummary.model_validate(response)
            if not summary.citations or not set(summary.citations) <= set(evidence):
                raise ValueError("Invalid citation")
        except TimeoutError:
            errors.append(ResearchError(stage="summary", code="timeout"))
            summary = ResearchSummary(
                text="Evidence collected; summary timed out.", citations=list(evidence)
            )
        except Exception:
            errors.append(ResearchError(stage="summary", code="invalid_summary"))
            summary = ResearchSummary(
                text="Evidence collected; summary could not be validated.",
                citations=list(evidence),
            )
    limitations = list(summary.limitations)
    if any(item.synthetic for item in evidence.values()):
        limitations.append(
            "Contains synthetic fixture data, not current market research."
        )
    if errors:
        limitations.append("Research is incomplete; review the structured errors.")
    if any(
        e.kind in ("historical-episode", "historical-reflection", "portfolio-history")
        for e in evidence.values()
    ):
        limitations.append(
            "Memory is historical context, not current market evidence or trading authorization. Account changes are not strategy returns."
        )
    if state.get("proposal_status") in ("accepted", "rejected"):
        limitations.append(
            "Strategy review: "
            + state["proposal_status"]
            + ". Critic acceptance is not risk or human approval; use the separate proposal artifact."
        )
    summary = summary.model_copy(update={"limitations": limitations})
    status = "incomplete" if errors and evidence else "failed" if errors else "complete"
    text = (
        summary.text
        + "\n"
        + "\n".join(
            f"[{key}] {evidence[key].source}"
            + (
                f" — {evidence[key].records[0]['title']}, page {evidence[key].records[0]['page']}, "
                f"characters {evidence[key].records[0]['start']}:{evidence[key].records[0]['end']}"
                if evidence[key].kind == "document-chunk"
                else ""
            )
            for key in summary.citations
        )
    )
    if limitations:
        text += "\nLimitations: " + "; ".join(limitations)
    return {
        "summary": summary,
        "errors": errors,
        "status": status,
        "messages": [AIMessage(content=text, name="Output_Summarizing_Agent")],
        "events": state["events"] + [f"summary:{status}"],
    }


def build_workflow(
    model=None,
    financial_tools=None,
    web_tools=None,
    *,
    settings=None,
    provider=None,
    web_reader=None,
    market_provider=None,
    retriever=None,
    memory_repository=None,
) -> StateGraph:
    """Keep original delegation edges; inject retrieval without changing tool capabilities."""
    settings = settings or Settings.from_env()
    model = model if model is not None else create_model(settings)
    market_provider = (
        market_provider
        if market_provider is not None
        else (
            MockMarketResearchProvider()
            if settings.financial_provider == "mock"
            else AlpacaResearchProvider(settings)
        )
    )
    default_financial, default_web = build_tools(provider, web_reader, settings)
    financial_data_node = functools.partial(
        agent_node,
        name="Financial_Data_Agent",
        settings=settings,
        agent=create_agent(
            model,
            tools=default_financial if financial_tools is None else financial_tools,
            system_prompt=FINANCIAL_DATA_SYSTEM_PROMPT + EVIDENCE_POLICY,
        ),
    )
    web_research_node = functools.partial(
        agent_node,
        name="Web_Research_Agent",
        settings=settings,
        agent=create_agent(
            model,
            tools=default_web if web_tools is None else web_tools,
            system_prompt=WEB_RESEARCH_SYSTEM_PROMPT + EVIDENCE_POLICY,
        ),
    )
    workflow = StateGraph(AgentState)
    workflow.add_node("Begin_Turn", functools.partial(begin_turn, settings=settings))
    workflow.add_node(
        "Supervisor_Agent",
        functools.partial(supervisor_agent, model=model, settings=settings),
    )
    workflow.add_node("Financial_Data_Agent", financial_data_node)
    workflow.add_node("Web_Research_Agent", web_research_node)
    for node, kind in (
        ("Memory_Recall_Agent", "recall"),
        ("Reflection_Agent", "reflect"),
        ("Portfolio_History_Agent", "portfolio"),
    ):
        workflow.add_node(
            node,
            functools.partial(
                memory_node,
                repository=memory_repository,
                model=model,
                settings=settings,
                kind=kind,
            ),
        )
        workflow.add_edge(node, "Supervisor_Agent")
    workflow.add_node(
        "Financial_RAG_Agent",
        functools.partial(
            rag_node,
            model=model,
            retriever=retriever
            if retriever is not None
            else ConfiguredRetriever(settings),
            settings=settings,
        ),
    )
    workflow.add_edge("Financial_RAG_Agent", "Supervisor_Agent")
    for node, task in (
        ("Technical_Analysis_Agent", "technical"),
        ("News_Sentiment_Agent", "news"),
        ("Analysis_Batch", None),
    ):
        workflow.add_node(
            node,
            functools.partial(
                specialist_node,
                model=model,
                provider=market_provider,
                settings=settings,
                task=task,
            ),
        )
        workflow.add_edge(node, "Supervisor_Agent")
    workflow.add_node(
        "Strategy_Agent",
        functools.partial(strategy_node, model=model, settings=settings),
    )
    workflow.add_node(
        "Critic_Agent", functools.partial(critic_node, model=model, settings=settings)
    )
    workflow.add_edge("Strategy_Agent", "Critic_Agent")
    workflow.add_conditional_edges(
        "Critic_Agent",
        lambda state: "revise" if state["proposal_status"] == "draft" else "done",
        {"revise": "Strategy_Agent", "done": "Output_Summarizing_Agent"},
    )
    workflow.add_node(
        "Output_Summarizing_Agent",
        functools.partial(output_summarizing_node, model=model, settings=settings),
    )
    workflow.add_edge("Financial_Data_Agent", "Supervisor_Agent")
    workflow.add_edge("Web_Research_Agent", "Supervisor_Agent")
    conditional_map = {
        "Financial_Data_Agent": "Financial_Data_Agent",
        "Web_Research_Agent": "Web_Research_Agent",
        "Output_Summarizing_Agent": "Output_Summarizing_Agent",
        "FINISH": "Output_Summarizing_Agent",
        "Technical_Analysis_Agent": "Technical_Analysis_Agent",
        "News_Sentiment_Agent": "News_Sentiment_Agent",
        "Analysis_Batch": "Analysis_Batch",
        "Strategy_Agent": "Strategy_Agent",
        "Financial_RAG_Agent": "Financial_RAG_Agent",
        "Memory_Recall_Agent": "Memory_Recall_Agent",
        "Reflection_Agent": "Reflection_Agent",
        "Portfolio_History_Agent": "Portfolio_History_Agent",
    }
    workflow.add_conditional_edges(
        "Supervisor_Agent", lambda state: state["next"], conditional_map
    )
    workflow.add_edge("Output_Summarizing_Agent", END)
    workflow.add_edge(START, "Begin_Turn")
    workflow.add_edge("Begin_Turn", "Supervisor_Agent")
    return workflow


def build_app(
    model=None,
    financial_tools=None,
    web_tools=None,
    *,
    settings=None,
    provider=None,
    web_reader=None,
    market_provider=None,
    retriever=None,
    memory_repository=None,
):
    """Fresh in-memory checkpointer per app; caller owns session IDs and serialization."""
    load_dotenv()
    settings = settings or Settings.from_env()
    workflow = build_workflow(
        model,
        financial_tools,
        web_tools,
        settings=settings,
        provider=provider,
        web_reader=web_reader,
        market_provider=market_provider,
        retriever=retriever,
        memory_repository=memory_repository,
    )
    return workflow.compile(checkpointer=InMemorySaver()).with_config(
        recursion_limit=2 * settings.max_routes + 2 * (settings.max_revisions + 1) + 5
    )
