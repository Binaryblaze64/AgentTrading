import asyncio
from datetime import timedelta

import pytest
from langchain_core.messages import HumanMessage

from langgraph_fin_agent.memory.models import PortfolioSnapshot
from langgraph_fin_agent.memory.runtime import open_session
from langgraph_fin_agent.memory.reflection import reflect
from langgraph_fin_agent.memory.observations import capture_portfolio, observe_outcome
from langgraph_fin_agent.trading.models import utcnow
from test_memory import (
    repository,
    research,
    setup_trade,
    settings,
    config,
    request,
    ReflectionModel,
)


def test_unknown_repository_schema_refused_without_rewriting_version(db_path):
    repo = repository(db_path)
    with repo.transaction() as db:
        db.execute("UPDATE metadata SET value='999' WHERE key='schema'")
    with pytest.raises(ValueError, match="Unsupported memory schema"):
        repository(db_path)
    with repo.reader() as db:
        assert (
            db.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()[0]
            == "999"
        )


def test_portfolio_history_orders_by_observation_time_and_rejects_future(db_path):
    repo = repository(db_path)
    now = utcnow()

    def snapshot(key, time):
        return PortfolioSnapshot(
            id=key,
            account_id="mock-a",
            backend="mock",
            started_at=time,
            captured_at=time,
            cash=100,
            buying_power=100,
            equity=100,
            positions=(),
        )

    repo.save_portfolio(snapshot("latest", now))
    repo.save_portfolio(snapshot("earlier", now - timedelta(hours=1)))
    assert [r["id"] for r in repo.list("portfolio")] == ["latest", "earlier"]
    with pytest.raises(ValueError, match="Future"):
        repo.save_portfolio(snapshot("future", now + timedelta(days=1)))


async def test_pending_reflection_changes_when_a_new_outcome_is_observed(db_path):
    repo, result, broker, ledger, service = await setup_trade(db_path)
    observe_outcome(repo, result["run_id"], ledger.path, "mock")
    pending = await reflect(repo, result["run_id"], ReflectionModel())
    service.decide(result["proposal"].id, "human", approve=False)
    observed = observe_outcome(repo, result["run_id"], ledger.path, "mock")
    rejected = await reflect(repo, result["run_id"], ReflectionModel())
    assert observed["status"] == "human_rejected"
    assert rejected["id"] != pending["id"]
    assert (
        len(repo.list("reflection", episode=result["run_id"])) == 2
        and broker.orders() == []
    )


async def test_reflection_includes_account_change_without_claiming_trade_return(
    db_path,
):
    repo, result, broker, ledger, service = await setup_trade(db_path)
    capture_portfolio(repo, broker, "mock", "first")
    service.decide(result["proposal"].id, "human", approve=True)
    service.execute(result["proposal"].id, "human")
    capture_portfolio(repo, broker, "mock", "second")
    observe_outcome(repo, result["run_id"], ledger.path, "mock")
    record = await reflect(repo, result["run_id"], ReflectionModel())
    assert (
        record["account_change"]["from"] == "first"
        and record["account_change"]["to"] == "second"
    )
    assert "causal" in record["account_change"]["limitation"]
    assert "trade_return" not in record["account_change"]


async def test_recorded_episode_not_visible_before_it_was_saved(db_path):
    repo = repository(db_path)
    cutoff = utcnow() - timedelta(seconds=1)
    result = await research(repo)
    assert repo.list("episode", before=cutoff) == []
    with pytest.raises(KeyError):
        await reflect(repo, result["run_id"], ReflectionModel(), cutoff=cutoff)


async def test_new_turn_resets_episode_selector_and_old_evidence(db_path):
    repo = repository(db_path)
    first = await research(repo, query="DEMO profile")
    async with open_session(repo, settings()) as app:
        recall = await app.ainvoke(
            request("recall", memory_episode=first["run_id"]), config()
        )
        result = await app.ainvoke(request("DEMO income"), config())
    assert recall["memory_episode"] == first["run_id"]
    assert result["memory_episode"] is None
    assert all(e.kind != "historical-episode" for e in result["evidence"].values())


async def test_caller_message_cannot_replace_trusted_repository_owner(db_path):
    repo = repository(db_path)
    await research(repo)
    async with open_session(repository(db_path, owner="bob"), settings()) as app:
        result = await app.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content="recall", additional_kwargs={"memory_owner": "alice"}
                    )
                ]
            },
            config(),
        )
    assert result["status"] == "failed" and result["evidence"] == {}


async def test_session_lease_released_after_cancellation(db_path):
    from langgraph_fin_agent.providers.financial import MockFinancialProvider

    ready = asyncio.Event()

    class Blocked(MockFinancialProvider):
        async def fetch(self, *args, **kwargs):
            ready.set()
            await asyncio.sleep(10)

    repo = repository(db_path)
    async with open_session(repo, settings(), provider=Blocked()) as app:
        task = asyncio.create_task(app.ainvoke(request(), config()))
        await asyncio.wait_for(ready.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    token = repo.acquire("conversation", 1)
    repo.release("conversation", token)
