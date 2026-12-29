"""Authenticated FastAPI adapter; identities and filesystem paths are server-owned."""

import asyncio
import json
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4
from pathlib import Path
from contextlib import closing
import sqlite3

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import (
    JSONResponse,
    StreamingResponse,
    FileResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..memory.observations import capture_portfolio, observe_outcome
from ..trading.models import Proposal, Symbol, utcnow
from .contracts import (
    Confirmation,
    IngestRequest,
    KillSwitch,
    ResearchRequest,
    StageRequest,
    WebSettings,
    DocumentSearch,
)
from .service import ApplicationService, proposal_view, public_run


def create_app(settings=None, *, service=None):
    settings = settings or WebSettings.from_env()
    rates = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(app):
        import portalocker

        settings.directory.mkdir(parents=True, exist_ok=True)
        # A process lock prevents multiple workers from recovering each other's jobs.
        with portalocker.Lock(str(settings.directory / "api.lock"), timeout=0):
            identity = settings.directory / "deployment.json"
            binding = {"account": settings.account, "backend": settings.backend}
            if identity.exists() and json.loads(identity.read_text()) != binding:
                raise ValueError(
                    "Use a separate directory for a different account/backend"
                )
            if not identity.exists():
                identity.write_text(json.dumps(binding), encoding="utf-8")
            app.state.service = service or ApplicationService(settings)
            app.state.service.runs.recover()
            try:
                yield
            finally:
                await app.state.service.close()

    app = FastAPI(
        title="AgentTrade AI — simulated trading",
        version="0.6.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"],
    )
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    app.mount("/assets", StaticFiles(directory=frontend), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/ui")

    @app.get("/ui", include_in_schema=False)
    def ui():
        return FileResponse(frontend / "index.html")

    @app.middleware("http")
    async def boundary(request, call_next):
        request.state.request_id = str(uuid4())
        # Enforce actual bytes, including chunked bodies, before JSON parsing.
        if request.method in ("POST", "PUT", "PATCH"):
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 256_000:
                    return JSONResponse(
                        {
                            "error": "body_too_large",
                            "request_id": request.state.request_id,
                        },
                        status_code=413,
                    )
            request._body = bytes(body)
        try:
            response = await call_next(request)
        except Exception:
            response = JSONResponse(
                {"error": "operation_failed", "request_id": request.state.request_id},
                status_code=503,
            )
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path == "/ui" or request.url.path.startswith("/assets/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def error_response(request, status, code):
        return JSONResponse(
            {"error": code, "request_id": request.state.request_id}, status_code=status
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Pydantic input echoes can contain secrets or document text.
        return error_response(request, 422, "invalid_request")

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error_response(request, exc.status_code, str(exc.detail))

    for cls, code, status in (
        (KeyError, "not_found", 404),
        (ValueError, "conflict", 409),
        (PermissionError, "forbidden", 403),
        (OverflowError, "queue_full", 429),
    ):

        async def handler(request, exc, code=code, status=status):
            return error_response(request, status, code)

        app.add_exception_handler(cls, handler)

    async def principal(
        request: Request, authorization: Annotated[str | None, Header()] = None
    ):
        token = (authorization or "").removeprefix("Bearer ")
        found = None
        if authorization and authorization.startswith("Bearer ") and len(token) <= 4096:
            for p in settings.principals:
                if secrets.compare_digest(
                    token.encode(), p.token.get_secret_value().encode()
                ):
                    found = p
        if found is None:
            raise HTTPException(401, "unauthorized")
        now = time.monotonic()
        window = rates[found.actor]
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= settings.requests_per_minute:
            raise HTTPException(429, "rate_limited")
        window.append(now)
        return found

    def researcher(p=Depends(principal)):
        if p.role == "viewer":
            raise HTTPException(403, "research_role_required")
        return p

    def operator(p=Depends(principal)):
        if p.role != "operator":
            raise HTTPException(403, "operator_role_required")
        return p

    def svc(request: Request):
        return request.app.state.service

    def key(
        idempotency_key: Annotated[
            str, Header(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
        ],
    ):
        return idempotency_key

    Limit = Annotated[int, Query(ge=1, le=100)]
    Cursor = Annotated[int, Query(ge=0, le=9223372036854775807)]

    @app.get("/health")
    def health():
        return {"status": "ok", "trading": "simulated"}

    @app.get("/me")
    def me(p=Depends(principal)):
        return {
            "actor": p.actor,
            "role": p.role,
            "account": settings.account,
            "backend": settings.backend,
        }

    @app.get("/openapi.json", include_in_schema=False)
    def schema(p=Depends(principal)):
        return app.openapi()

    @app.get("/docs", include_in_schema=False)
    def docs(p=Depends(principal)):
        return get_swagger_ui_html(openapi_url="/openapi.json", title=app.title)

    @app.post("/research", status_code=202)
    @app.post("/analysis", status_code=202)
    async def research(
        body: ResearchRequest,
        p=Depends(researcher),
        s=Depends(svc),
        request_key=Depends(key),
    ):
        return s.submit(p.actor, body, request_key)

    @app.get("/agents/runs")
    def runs(
        limit: Limit = 20, after: Cursor = 0, p=Depends(principal), s=Depends(svc)
    ):
        items = [public_run(r) for r in s.runs.list(p.actor, limit, after)]
        return {"items": items, "next_after": items[-1]["seq"] if items else after}

    @app.get("/agents/runs/{run_id}")
    def run(run_id: str, p=Depends(principal), s=Depends(svc)):
        return s.detail(p.actor, run_id)

    @app.post("/agents/runs/{run_id}/resume", status_code=202)
    async def resume(
        run_id: str,
        body: Confirmation,
        p=Depends(researcher),
        s=Depends(svc),
        request_key=Depends(key),
    ):
        return s.submit(p.actor, None, request_key, resume=run_id)

    @app.get("/agents/runs/{run_id}/events")
    async def events(
        run_id: str,
        request: Request,
        after: Cursor = 0,
        p=Depends(principal),
        s=Depends(svc),
    ):
        s.runs.get(p.actor, run_id)

        async def stream():
            cursor, deadline = after, time.monotonic() + 25
            while time.monotonic() < deadline and not await request.is_disconnected():
                batch = s.runs.events(run_id, cursor)
                for event in batch:
                    cursor = event["id"]
                    yield f"id: {cursor}\nevent: activity\ndata: {json.dumps(event)}\n\n"
                status = s.runs.get(p.actor, run_id)["status"]
                if status not in ("queued", "running") and len(batch) < 100:
                    yield f"event: status\ndata: {json.dumps({'status': status})}\n\n"
                    return
                yield ": heartbeat\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @app.get("/agents/runs/{run_id}/activity")
    def activity(run_id: str, after: Cursor = 0, p=Depends(principal), s=Depends(svc)):
        s.runs.get(p.actor, run_id)
        return {"items": s.runs.events(run_id, after)}

    @app.post("/trade/propose")
    def propose(body: StageRequest, p=Depends(researcher), s=Depends(svc)):
        return s.stage(p.actor, body.run_id)

    @app.post("/trade/manual", status_code=201)
    def manual(body: Proposal, p=Depends(operator), s=Depends(svc)):
        # Operator-authored proposals are already supported by Phase 2.
        try:
            row = s.trading.ledger.get(body.id)
        except KeyError:
            return proposal_view(s.trading.propose(body))
        if json.loads(row["payload"]) != body.model_dump(mode="json"):
            raise ValueError("Conflicting immutable proposal")
        return proposal_view(row)

    @app.get("/trade/proposals")
    def proposals(
        limit: Limit = 20, after: Cursor = 0, p=Depends(principal), s=Depends(svc)
    ):
        items = s.proposals(limit, after)
        return {"items": items, "next_after": items[-1]["seq"] if items else after}

    @app.get("/trade/{proposal_id}")
    def review(proposal_id: str, p=Depends(principal), s=Depends(svc)):
        return s.review(proposal_id)

    @app.post("/trade/{proposal_id}/approve")
    def approve(
        proposal_id: str, body: Confirmation, p=Depends(operator), s=Depends(svc)
    ):
        return proposal_view(s.trading.decide(proposal_id, p.actor, approve=True))

    @app.post("/trade/{proposal_id}/reject")
    def reject(
        proposal_id: str, body: Confirmation, p=Depends(operator), s=Depends(svc)
    ):
        return proposal_view(s.trading.decide(proposal_id, p.actor, approve=False))

    @app.post("/trade/{proposal_id}/execute")
    def execute(
        proposal_id: str, body: Confirmation, p=Depends(operator), s=Depends(svc)
    ):
        return proposal_view(s.trading.execute(proposal_id, p.actor))

    @app.post("/trade/{proposal_id}/reconcile")
    def reconcile(
        proposal_id: str, body: Confirmation, p=Depends(operator), s=Depends(svc)
    ):
        return proposal_view(s.trading.reconcile(proposal_id))

    @app.post("/trade/{proposal_id}/cancel")
    def cancel(
        proposal_id: str, body: Confirmation, p=Depends(operator), s=Depends(svc)
    ):
        return proposal_view(s.trading.cancel(proposal_id, p.actor))

    @app.post("/controls/kill-switch")
    def kill(body: KillSwitch, p=Depends(operator), s=Depends(svc)):
        s.trading.set_kill_switch(body.enabled, p.actor)
        return {"enabled": body.enabled}

    @app.get("/portfolio")
    def portfolio(p=Depends(principal), s=Depends(svc)):
        return s.trading.broker.account()

    @app.get("/positions")
    def positions(
        limit: Limit = 20, after: Cursor = 0, p=Depends(principal), s=Depends(svc)
    ):
        values = s.trading.broker.positions()
        return {
            "items": values[after : after + limit],
            "next_after": after + len(values[after : after + limit]),
        }

    @app.get("/orders")
    def orders(
        limit: Limit = 20, after: Cursor = 0, p=Depends(principal), s=Depends(svc)
    ):
        values = s.trading.broker.orders()
        return {
            "items": values[after : after + limit],
            "next_after": after + len(values[after : after + limit]),
        }

    @app.get("/orders/{order_id}")
    def order(order_id: str, p=Depends(principal), s=Depends(svc)):
        result = s.trading.broker.order(order_id)
        if result is None:
            raise KeyError("Order not found")
        return result

    @app.post("/portfolio/capture")
    def capture(body: Confirmation, p=Depends(researcher), s=Depends(svc)):
        return capture_portfolio(s.memory(p.actor), s.trading.broker, settings.backend)

    @app.get("/memory/{kind}")
    def memory(
        kind: str,
        limit: Limit = 20,
        after: Cursor = 0,
        p=Depends(principal),
        s=Depends(svc),
    ):
        if kind not in ("episode", "outcome", "portfolio", "reflection"):
            raise HTTPException(404, "not_found")
        repo = s.memory(p.actor)
        with repo.reader() as db:
            rows = db.execute(
                "SELECT rowid AS seq,payload FROM records WHERE scope=? AND kind=? AND rowid>? ORDER BY rowid LIMIT ?",
                (repo.scope_id, kind, after, limit),
            ).fetchall()
        items = [{"seq": r["seq"], "record": json.loads(r["payload"])} for r in rows]
        return {"items": items, "next_after": items[-1]["seq"] if items else after}

    @app.post("/memory/episode/{episode_id}/observe")
    def observe(
        episode_id: str, body: Confirmation, p=Depends(researcher), s=Depends(svc)
    ):
        return observe_outcome(
            s.memory(p.actor), episode_id, s.trading.ledger.path, settings.backend
        )

    @app.post("/documents/ingest", status_code=201)
    async def ingest(body: IngestRequest, p=Depends(researcher), s=Depends(svc)):
        return await s.ingest(p.actor, body)

    @app.get("/controls/risk")
    def risk_state(p=Depends(principal), s=Depends(svc)):
        with closing(s.trading.ledger.connect()) as db:
            enabled = (
                db.execute(
                    "SELECT value FROM metadata WHERE key='kill_switch'"
                ).fetchone()[0]
                == "true"
            )
        return {
            "kill_switch": enabled,
            "limits": s.trading.limits.model_dump(mode="json"),
            "backend": settings.backend,
            "override_allowed": False,
        }

    @app.get("/companies/search")
    async def companies(
        q: Annotated[str, Query(min_length=1, max_length=100)], p=Depends(principal)
    ):
        from ..providers.companies import search_companies

        return {"items": await search_companies(q, settings.research)}

    @app.get("/market/{symbol}/bars")
    async def market_bars(symbol: Symbol, p=Depends(principal), s=Depends(svc)):
        from ..providers.market import (
            MockMarketResearchProvider,
            AlpacaResearchProvider,
        )

        provider = (
            MockMarketResearchProvider()
            if settings.research.financial_provider == "mock"
            else AlpacaResearchProvider(settings.research)
        )
        return (await provider.bars(symbol, utcnow())).model_dump(mode="json")

    @app.get("/agents/catalog")
    def catalog(p=Depends(principal)):
        from ..graph import MEMBERS

        return {
            "nodes": ["Supervisor_Agent", *MEMBERS, "Critic_Agent"],
            "routing": "dynamic",
            "layout": "schematic",
            "execution_authority": False,
        }

    @app.get("/documents")
    def documents(
        limit: Limit = 20, after: Cursor = 0, p=Depends(principal), s=Depends(svc)
    ):
        repo = s.memory(p.actor)
        path = Path(s.research_settings(repo).rag_index) / "corpus.sqlite"
        items = []
        if path.is_file():
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA query_only=ON")
                for row in db.execute(
                    "SELECT rowid AS seq,id,metadata,ingested_at,(SELECT COUNT(*) FROM chunks WHERE version_id=versions.id) AS chunks FROM versions WHERE rowid>? ORDER BY rowid LIMIT ?",
                    (after, limit),
                ):
                    items.append(
                        {
                            "seq": row["seq"],
                            "version_id": row["id"],
                            "metadata": json.loads(row["metadata"]),
                            "chunks": row["chunks"],
                            "ingested_at": row["ingested_at"],
                        }
                    )
        return {"items": items, "next_after": items[-1]["seq"] if items else after}

    @app.post("/documents/search")
    async def search(body: DocumentSearch, p=Depends(researcher), s=Depends(svc)):
        from ..rag.retrieval import ConfiguredRetriever

        async with s.research_lock:
            configured = s.research_settings(s.memory(p.actor))
            evidence = await ConfiguredRetriever(configured).search(
                [body.query], body.filters, utcnow()
            )
        return {"items": [e.model_dump(mode="json") for e in evidence.values()]}

    return app
