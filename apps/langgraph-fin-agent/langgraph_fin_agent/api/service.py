"""Application service: reuse research/memory and delegate every trading gate."""

import asyncio
import json
import os
import re
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import HumanMessage

from ..memory.models import MemoryScope
from ..memory.repository import MemoryRepository
from ..memory.runtime import open_session
from ..providers.web import MockWebReader
from ..trading.execution import ExecutionService
from ..trading.ledger import Ledger
from ..trading.mock import MockBroker
from ..trading.models import RiskLimits
from .contracts import ResearchRequest
from .store import RunStore


class Progress(AsyncCallbackHandler):
    """Emit node lifecycle metadata only, never chain/model inputs or outputs."""

    def __init__(self, store, run):
        self.store, self.run, self.active = store, run, {}

    async def on_chain_start(
        self, serialized, inputs, *, run_id, metadata=None, tags=None, **kwargs
    ):
        node = (metadata or {}).get("langgraph_node")
        if node and any(t.startswith("graph:step:") for t in tags or []):
            self.active[run_id] = (node, time.monotonic())
            self.store.event(self.run, "node_started", node)

    async def on_chain_end(self, outputs, *, run_id, **kwargs):
        if run_id in self.active:
            node, start = self.active.pop(run_id)
            self.store.event(
                self.run,
                "node_finished",
                node,
                round((time.monotonic() - start) * 1000),
            )

    async def on_chain_error(self, error, *, run_id, **kwargs):
        if run_id in self.active:
            node, _ = self.active.pop(run_id)
            self.store.event(self.run, "node_failed", node)

    async def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        name = (serialized or {}).get("name", "tool")
        name = name if re.fullmatch(r"[A-Za-z0-9_-]{1,100}", name) else "tool"
        self.active[run_id] = (name, time.monotonic())
        self.store.event(self.run, "tool_started", name)

    async def on_tool_end(self, output, *, run_id, **kwargs):
        if run_id in self.active:
            name, start = self.active.pop(run_id)
            self.store.event(
                self.run,
                "tool_finished",
                name,
                round((time.monotonic() - start) * 1000),
            )

    async def on_tool_error(self, error, *, run_id, **kwargs):
        if run_id in self.active:
            name, _ = self.active.pop(run_id)
            self.store.event(self.run, "tool_failed", name)


def public_run(row):
    return {
        key: row[key]
        for key in ("seq", "id", "session", "status", "created", "episode", "error")
    }


def proposal_view(row):
    return {
        "id": row["id"],
        "status": row["status"],
        "proposal": json.loads(row["payload"]),
        "order": json.loads(row["outcome"]) if row["outcome"] else None,
    }


class ApplicationService:
    def __init__(self, settings, *, broker=None, limits=None):
        self.settings = settings
        self.root = settings.directory.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.runs = RunStore(self.root / "runs.sqlite")
        if broker is None:
            if settings.backend == "mock":
                broker = MockBroker(self.root / "mock-broker.sqlite")
            else:
                from ..trading.alpaca import AlpacaPaperBroker

                broker = AlpacaPaperBroker(
                    os.getenv("ALPACA_API_KEY", ""), os.getenv("ALPACA_SECRET_KEY", "")
                )
        # Prevent a synthetic injected broker from being labeled as a paper account.
        if isinstance(broker, MockBroker) != (settings.backend == "mock"):
            raise ValueError("Broker/backend mismatch")
        if limits is None:
            limits_file = os.getenv("AGENTTRADE_WEB_LIMITS")
            limits = (
                RiskLimits.model_validate_json(
                    Path(limits_file).read_text(encoding="utf-8")
                )
                if limits_file
                else RiskLimits(
                    allowed_symbols=frozenset({"DEMO"})
                    if settings.backend == "mock"
                    else frozenset()
                )
            )
        self.trading = ExecutionService(
            Ledger(self.root / "trading.sqlite"),
            broker,
            limits,
            {p.actor for p in settings.principals if p.role == "operator"},
        )
        self.tasks = set()
        self.research_lock = asyncio.Lock()

    def memory(self, actor):
        return MemoryRepository(
            self.root / "memory",
            MemoryScope(owner=actor, account=self.settings.account),
        )

    def research_settings(self, repo):
        return self.settings.research.model_copy(
            update={"rag_index": str(self.root / "corpora" / repo.scope_id)}
        )

    async def close(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def submit(self, actor, request, key, *, resume=None):
        if resume:
            previous = self.runs.get(actor, resume)
            if previous["status"] in ("queued", "running"):
                raise ValueError("Run is still active")
            payload, session = {"resume": resume}, previous["session"]
        else:
            payload = request.model_dump(mode="json")
            session = request.session or str(uuid4())
        row, created = self.runs.create(
            actor, key, payload, session, self.settings.max_pending
        )
        if created:
            task = asyncio.create_task(self.run(row))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return public_run(row)

    async def run(self, row):
        run, actor = row["id"], row["actor"]
        try:
            # A single local Qdrant writer/research job; HTTP and SSE stay responsive.
            async with self.research_lock:
                self.runs.update(run, "running")
                self.runs.event(run, "running")
                repo = self.memory(actor)
                settings = self.research_settings(repo)
                payload = json.loads(row["request"])
                value = None
                if "resume" not in payload:
                    request = ResearchRequest.model_validate(payload)
                    scope = {
                        "retrieval_filters": request.retrieval_filters.model_dump(
                            mode="json"
                        )
                    }
                    if request.symbol:
                        scope["analysis_scope"] = {"symbol": request.symbol}
                    if request.memory_episode:
                        scope["memory_episode"] = request.memory_episode
                    value = {
                        "messages": [
                            HumanMessage(content=request.query, additional_kwargs=scope)
                        ]
                    }
                async with open_session(
                    repo,
                    settings,
                    web_reader=MockWebReader()
                    if settings.financial_provider == "mock"
                    else None,
                ) as session:
                    result = await session.ainvoke(
                        value,
                        {
                            "configurable": {"thread_id": row["session"]},
                            "callbacks": [Progress(self.runs, run)],
                        },
                    )
                self.runs.update(run, result["status"], episode=result["run_id"])
                self.runs.event(run, result["status"])
        except asyncio.CancelledError:
            self.runs.update(run, "interrupted", error="server_stopped")
            raise
        except Exception:
            self.runs.update(run, "failed", error="research_failed")
            self.runs.event(run, "failed")

    def detail(self, actor, run):
        row = self.runs.get(actor, run)
        result = public_run(row)
        result["result"] = (
            self.memory(actor).get("episode", row["episode"])
            if row["episode"]
            else None
        )
        return result

    def stage(self, actor, run):
        from ..proposal_review import stage_for_review

        row = self.runs.get(actor, run)
        if not row["episode"]:
            raise ValueError("Completed research required")
        episode = self.memory(actor).get("episode", row["episode"])
        artifact = {**episode, "status": "accepted"}
        proposal = episode.get("proposal")
        if not proposal:
            raise ValueError("No reviewed proposal")
        try:
            existing = self.trading.ledger.get(proposal["id"])
        except KeyError:
            existing = stage_for_review(artifact, self.trading)
        if json.loads(existing["payload"]) != proposal:
            raise ValueError("Conflicting proposal")
        self.runs.save_review(proposal["id"], artifact)
        return proposal_view(existing)

    def proposals(self, limit, after):
        with closing(self.trading.ledger.connect()) as db:
            rows = db.execute(
                "SELECT rowid AS seq,* FROM proposals WHERE rowid>? ORDER BY rowid LIMIT ?",
                (after, limit),
            ).fetchall()
        return [{"seq": row["seq"], **proposal_view(row)} for row in rows]

    def review(self, proposal):
        row = self.trading.ledger.get(proposal)
        with closing(self.trading.ledger.connect()) as db:
            approval = db.execute(
                "SELECT actor,decision,created_at,expires_at FROM approvals WHERE proposal_id=?",
                (proposal,),
            ).fetchone()
            audits = db.execute(
                "SELECT seq,kind,created_at,detail FROM audit WHERE proposal_id=? ORDER BY seq DESC LIMIT 100",
                (proposal,),
            ).fetchall()
        return {
            **proposal_view(row),
            "approval": dict(approval) if approval else None,
            "research_review": self.runs.review(proposal),
            "audit": [{**dict(a), "detail": json.loads(a["detail"])} for a in audits],
        }

    async def ingest(self, actor, request):
        from ..rag.store import Corpus
        from ..rag.models import Page
        from ..rag.embeddings import create_embeddings

        async with self.research_lock:
            repo = self.memory(actor)
            settings = self.research_settings(repo)
            with Corpus(
                settings.rag_index,
                create_embeddings(settings.rag_embedding),
                create=True,
            ) as corpus:
                version = await corpus.ingest(
                    request.metadata,
                    [Page(number=1, text=request.text)],
                    request.chunking,
                )
        return {"document_id": request.metadata.document_id, "version_id": version}
