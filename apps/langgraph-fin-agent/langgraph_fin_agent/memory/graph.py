"""Dynamic historical-memory workers; no broker/ledger/execution handles."""

import asyncio
import json
import time
from datetime import datetime

from langchain_core.messages import AIMessage
from ..schemas import Evidence, ResearchError
from .observations import portfolio_change
from .reflection import reflect


async def memory_node(state, repository, model, settings, kind):
    name = {
        "recall": "Memory_Recall_Agent",
        "reflect": "Reflection_Agent",
        "portfolio": "Portfolio_History_Agent",
    }[kind]
    evidence = dict(state["evidence"])
    errors = list(state["errors"])
    found = {}
    try:
        if repository is None:
            raise ValueError("Persistent memory is not configured")
        budget = max(
            0, min(settings.node_timeout, state["deadline"] - time.monotonic())
        )
        async with asyncio.timeout(budget):
            if kind == "portfolio":
                records = repository.list("portfolio", limit=2, before=state["as_of"])
                for record in records:
                    change = (
                        portfolio_change(records[1], records[0])
                        if len(records) == 2
                        else None
                    )
                    item = Evidence(
                        id="portfolio-" + record["id"],
                        source=f"memory://{repository.scope_id}/portfolio/{record['id']}",
                        kind="portfolio-history",
                        published_at=datetime.fromisoformat(
                            record["captured_at"].replace("Z", "+00:00")
                        ),
                        synthetic=record["backend"] == "mock",
                        records=[
                            {**record, "historical": True, "account_change": change}
                        ],
                    )
                    found[item.id] = item
            else:
                records = (
                    [
                        repository.get(
                            "episode", state["memory_episode"], before=state["as_of"]
                        )
                    ]
                    if state.get("memory_episode")
                    else repository.list("episode", limit=100, before=state["as_of"])
                )
                if state.get("scope"):
                    records = [
                        r for r in records if r["symbol"] == state["scope"].symbol
                    ]
                if state.get("memory_episode"):
                    records = [
                        r for r in records if r["run_id"] == state["memory_episode"]
                    ]
                for record in records[
                    : 1 if kind == "reflect" else settings.memory_recall_limit
                ]:
                    if kind == "reflect":
                        reflection = await reflect(
                            repository,
                            record["run_id"],
                            model,
                            attempts=settings.reflection_attempts,
                            timeout=budget,
                            cutoff=state["as_of"],
                        )
                        item = Evidence(
                            id="reflection-" + reflection["id"],
                            source=f"memory://{repository.scope_id}/reflection/{reflection['id']}",
                            kind="historical-reflection",
                            published_at=state["as_of"],
                            records=[reflection],
                            synthetic=reflection["synthetic"],
                        )
                    else:
                        outcomes = repository.list(
                            "outcome",
                            episode=record["run_id"],
                            limit=1,
                            before=state["as_of"],
                        )
                        reflections = repository.list(
                            "reflection",
                            episode=record["run_id"],
                            limit=1,
                            before=state["as_of"],
                        )
                        item = Evidence(
                            id="episode-" + record["run_id"],
                            source=f"memory://{repository.scope_id}/episode/{record['run_id']}",
                            kind="historical-episode",
                            published_at=datetime.fromisoformat(
                                record["as_of"].replace("Z", "+00:00")
                            ),
                            synthetic=any(e["synthetic"] for e in record["evidence"])
                            or any(r["synthetic"] for r in reflections),
                            records=[
                                {
                                    "run_id": record["run_id"],
                                    "as_of": record["as_of"],
                                    "query": record["query"],
                                    "summary": record["summary"],
                                    "proposal": record["proposal"],
                                    "historical": True,
                                    "observed_outcomes": outcomes,
                                    "reflections": reflections,
                                }
                            ],
                        )
                    found[item.id] = item
            if not found:
                raise ValueError("No scoped historical records available")
        evidence.update(found)
    except TimeoutError:
        errors.append(ResearchError(stage=name, code="timeout"))
        found = {}
    except Exception:
        errors.append(ResearchError(stage=name, code="unavailable"))
        found = {}
    return {
        "evidence": evidence,
        "errors": errors,
        "events": state["events"] + [name + ":returned"],
        "messages": [
            AIMessage(
                name=name,
                content="Historical memory only, not live data or authorization:\n"
                + json.dumps([e.model_dump(mode="json") for e in found.values()]),
            )
        ],
    }
