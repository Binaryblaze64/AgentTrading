"""Scoped async checkpoints, explicit resume and recoverable episode archival."""

import math
import time
from contextlib import asynccontextmanager
from datetime import datetime

from ..trading.models import utcnow


class PersistentSession:
    def __init__(self, app, repository, settings):
        self.app, self.repository, self.settings = app, repository, settings

    async def ainvoke(self, value, config):
        configurable = config.get("configurable", {})
        if set(configurable) != {"thread_id"}:
            raise ValueError(
                "Supply only a thread_id; historical checkpoint overrides are unsupported"
            )
        session = configurable["thread_id"]
        token = self.repository.acquire(
            session, math.ceil(self.settings.run_timeout) + 60
        )
        try:
            previous = await self.app.aget_state(config)
            if value is not None and previous.next:
                raise ValueError(
                    "Unfinished session: resume it explicitly or use a new session ID"
                )
            if value is None:
                if not previous.values:
                    raise ValueError("No checkpoint to resume")
                if previous.next and previous.values.get(
                    "run_settings", self.settings.model_dump(mode="json")
                ) != self.settings.model_dump(mode="json"):
                    raise ValueError("Resume requires the original research settings")
                expiry = previous.values.get("deadline_at")
                if previous.next and expiry and expiry <= utcnow():
                    raise ValueError("Research deadline expired; start a fresh session")
            result = await self.app.ainvoke(value, config)
            final = await self.app.aget_state(config)
            if not final.next and result.get("status") in (
                "complete",
                "incomplete",
                "failed",
            ):
                # An archive failure leaves the completed checkpoint recoverable.
                # Resuming it repeats this idempotent write, not graph work.
                self.repository.save_episode(result, session)
            return result
        finally:
            self.repository.release(session, token)


@asynccontextmanager
async def open_session(repository, settings, *, interrupt_after=None, **dependencies):
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    from ..graph import build_workflow

    class RebasedSaver(AsyncSqliteSaver):
        def __init__(self, conn):
            serde = JsonPlusSerializer(
                pickle_fallback=False,
                allowed_msgpack_modules=[
                    ("langgraph_fin_agent.schemas", name)
                    for name in ("Evidence", "ResearchError", "ResearchSummary")
                ]
                + [
                    ("langgraph_fin_agent.agents.contracts", "AnalysisScope"),
                    ("langgraph_fin_agent.trading.models", "Proposal"),
                    ("langgraph_fin_agent.rag.models", "RetrievalFilters"),
                ],
            )
            super().__init__(conn, serde=serde)

        async def aget_tuple(self, config):
            record = await super().aget_tuple(config)
            if record:
                values = dict(record.checkpoint["channel_values"])
                expiry = values.get("deadline_at")
                if isinstance(expiry, datetime):
                    values["deadline"] = time.monotonic() + max(
                        0, (expiry - utcnow()).total_seconds()
                    )
                pending = record.pending_writes or []
                expiries = {
                    task: value
                    for task, channel, value in pending
                    if channel == "deadline_at"
                }
                pending = [
                    (
                        task,
                        channel,
                        time.monotonic()
                        + max(0, (expiries[task] - utcnow()).total_seconds())
                        if channel == "deadline" and task in expiries
                        else value,
                    )
                    for task, channel, value in pending
                ]
                record = record._replace(
                    checkpoint={**record.checkpoint, "channel_values": values},
                    pending_writes=pending,
                )
            return record

    directory = repository.root / "checkpoints"
    directory.mkdir(parents=True, exist_ok=True)
    async with RebasedSaver.from_conn_string(
        str(directory / (repository.scope_id + ".sqlite"))
    ) as saver:
        workflow = build_workflow(
            settings=settings, memory_repository=repository, **dependencies
        )
        app = workflow.compile(
            checkpointer=saver, interrupt_after=interrupt_after
        ).with_config(
            recursion_limit=2 * settings.max_routes
            + 2 * (settings.max_revisions + 1)
            + 5
        )
        yield PersistentSession(app, repository, settings)
