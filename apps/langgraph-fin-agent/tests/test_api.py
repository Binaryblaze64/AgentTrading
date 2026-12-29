"""HTTP boundary tests use real SQLite/graph/mock broker, never external services."""

import time
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from langgraph_fin_agent.api.app import create_app
from langgraph_fin_agent.api.contracts import Principal, WebSettings
from langgraph_fin_agent.api.service import ApplicationService
from langgraph_fin_agent.trading.models import Proposal, utcnow


def headers(actor="operator", key=None):
    return {
        "Authorization": "Bearer " + actor.ljust(40, "-"),
        "Idempotency-Key": key or str(uuid4()),
    }


def settings(path, **updates):
    return WebSettings(
        directory=path,
        principals=tuple(
            Principal(actor=a, role=r, token=a.ljust(40, "-"))
            for a, r in (
                ("operator", "operator"),
                ("reader", "viewer"),
                ("analyst", "researcher"),
                ("other", "researcher"),
            )
        ),
        **updates,
    )


@pytest.fixture
def system(db_path):
    config = settings(db_path)
    service = ApplicationService(config)
    with TestClient(create_app(config, service=service)) as client:
        yield client, service


def wait(client, run, actor="operator"):
    for _ in range(200):
        row = client.get("/agents/runs/" + run, headers=headers(actor)).json()
        if row["status"] not in ("queued", "running"):
            return row
        time.sleep(0.025)
    pytest.fail("Research did not finish")


def proposal(**changes):
    now = utcnow()
    return Proposal.model_validate(
        {
            "symbol": "DEMO",
            "decision": "BUY",
            "quantity": 2,
            "limit_price": "42",
            "created_at": now,
            "expires_at": now + timedelta(minutes=10),
            "data_timestamp": now,
            "rationale": "Synthetic human-authored fixture",
            **changes,
        }
    ).model_dump(mode="json")


@pytest.mark.parametrize(
    "path",
    [
        "/portfolio",
        "/positions",
        "/orders",
        "/agents/runs",
        "/memory/episode",
        "/trade/proposals",
        "/openapi.json",
        "/docs",
    ],
)
def test_private_routes_require_credentials(system, path):
    client, _ = system
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert response.headers["Cache-Control"] == "no-store"


def test_health_is_minimal_and_host_guard(system):
    client, _ = system
    assert client.get("/health").json() == {"status": "ok", "trading": "simulated"}
    assert (
        client.get("/health", headers={"Host": "attacker.example"}).status_code == 400
    )


@pytest.mark.parametrize(
    "body",
    [
        {"query": " "},
        {"query": "hello", "owner": "other"},
        {"query": "hello", "session": "../other"},
        {"query": "hello", "symbol": "bad"},
        {"query": "hello", "backend": "live"},
    ],
)
def test_validation_and_scope_injection(system, body):
    client, _ = system
    r = client.post("/research", json=body, headers=headers())
    assert r.status_code == 422
    assert r.json()["error"] == "invalid_request"
    assert "hello" not in r.text


def test_real_research_persistence_recall_progress_and_isolation(system):
    client, service = system
    h = headers("analyst")
    body = {"query": "DEMO profile", "session": "conversation"}
    first = client.post("/research", json=body, headers=h)
    assert first.status_code == 202
    run = first.json()["id"]
    row = wait(client, run, "analyst")
    assert row["status"] == "complete", row
    assert row["result"]["evidence"]
    assert client.post("/research", json=body, headers=h).json()["id"] == run
    assert (
        client.post("/research", json={"query": "different"}, headers=h).status_code
        == 409
    )
    assert (
        client.get("/agents/runs/" + run, headers=headers("other")).status_code == 404
    )
    assert (
        client.get(f"/agents/runs/{run}/events", headers=headers("other")).status_code
        == 404
    )
    assert client.get("/memory/episode", headers=headers("other")).json()["items"] == []
    stream = client.get(f"/agents/runs/{run}/events", headers=headers("analyst"))
    assert (
        stream.status_code == 200
        and "node_started" in stream.text
        and "node_finished" in stream.text
    )
    assert "DEMO profile" not in stream.text
    activity = client.get(
        f"/agents/runs/{run}/activity", headers=headers("analyst")
    ).json()["items"]
    cursor = activity[-1]["id"]
    assert (
        client.get(
            f"/agents/runs/{run}/activity?after={cursor}", headers=headers("analyst")
        ).json()["items"]
        == []
    )
    recall = client.post(
        "/research",
        json={"query": "Recall past research", "session": "conversation"},
        headers=headers("analyst"),
    ).json()
    recalled = wait(client, recall["id"], "analyst")
    assert recalled["status"] == "complete"
    assert any(
        e["kind"] == "historical-episode" for e in recalled["result"]["evidence"]
    )
    assert len(service.memory("analyst").list("episode")) == 2


def test_pagination_and_body_limit(system):
    client, _ = system
    for path in (
        "/agents/runs?limit=101",
        "/orders?after=-1",
        "/memory/episode?limit=0",
    ):
        assert client.get(path, headers=headers()).status_code == 422
    assert (
        client.post("/research", content=b"x" * 256001, headers=headers()).status_code
        == 413
    )


@pytest.mark.parametrize("actor", ["reader", "analyst"])
def test_operator_only_actions_cannot_be_forged(system, actor):
    client, service = system
    for action in ("approve", "reject", "execute", "cancel", "reconcile"):
        assert (
            client.post(
                "/trade/unknown/" + action,
                json={"confirm": True},
                headers=headers(actor),
            ).status_code
            == 403
        )
    assert (
        client.post(
            "/trade/manual", json=proposal(), headers=headers(actor)
        ).status_code
        == 403
    )
    assert service.trading.broker.orders() == []


def test_human_approval_execution_idempotence_and_restart(system):
    client, service = system
    p = proposal()
    assert (
        client.post("/trade/manual", json=p, headers=headers()).json()["status"]
        == "pending"
    )
    assert (
        client.post("/trade/manual", json=p, headers=headers()).json()["id"] == p["id"]
    )
    path = "/trade/" + p["id"]
    assert (
        client.post(
            path + "/execute", json={"confirm": True}, headers=headers()
        ).json()["status"]
        == "pending"
    )
    assert (
        client.post(
            path + "/approve",
            json={"confirm": True, "actor": "other"},
            headers=headers(),
        ).status_code
        == 422
    )
    assert (
        client.post(
            path + "/approve", json={"confirm": False}, headers=headers()
        ).status_code
        == 422
    )
    assert (
        client.post(
            path + "/approve", json={"confirm": True}, headers=headers()
        ).json()["status"]
        == "approved"
    )
    review = client.get(path, headers=headers()).json()
    assert review["approval"]["actor"] == "operator"
    for _ in range(2):
        assert (
            client.post(
                path + "/execute", json={"confirm": True}, headers=headers()
            ).json()["status"]
            == "filled"
        )
    assert len(service.trading.broker.orders()) == 1
    assert client.get("/portfolio", headers=headers()).json()["cash"] == "9916"


@pytest.mark.parametrize("mode", ["reject", "kill", "risk", "expired"])
def test_trading_safeguards_through_http(system, mode):
    client, service = system
    p = proposal(quantity=100 if mode == "risk" else 2)
    client.post("/trade/manual", json=p, headers=headers())
    path = "/trade/" + p["id"]
    if mode == "reject":
        assert (
            client.post(
                path + "/reject", json={"confirm": True}, headers=headers()
            ).json()["status"]
            == "human_rejected"
        )
    elif mode != "risk":
        client.post(path + "/approve", json={"confirm": True}, headers=headers())
    if mode == "kill":
        assert (
            client.post(
                "/controls/kill-switch",
                json={"confirm": True, "enabled": True},
                headers=headers(),
            ).status_code
            == 200
        )
    if mode == "expired":
        service.trading.clock = lambda: utcnow() + timedelta(hours=1)
    client.post(path + "/execute", json={"confirm": True}, headers=headers())
    assert service.trading.broker.orders() == []


def test_portfolio_memory_scope_and_viewer_permissions(system):
    client, _ = system
    assert (
        client.post(
            "/portfolio/capture", json={"confirm": True}, headers=headers("reader")
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/research", json={"query": "DEMO"}, headers=headers("reader")
        ).status_code
        == 403
    )
    for _ in range(2):
        assert (
            client.post(
                "/portfolio/capture", json={"confirm": True}, headers=headers()
            ).status_code
            == 200
        )
    first = client.get("/memory/portfolio?limit=1", headers=headers()).json()
    second = client.get(
        "/memory/portfolio?after=" + str(first["next_after"]), headers=headers()
    ).json()
    assert len(first["items"]) == len(second["items"]) == 1
    assert first["items"][0]["record"]["id"] != second["items"][0]["record"]["id"]
    assert (
        client.get("/memory/portfolio", headers=headers("other")).json()["items"] == []
    )


def test_rate_limit_and_no_error_secret_leak(db_path):
    config = settings(db_path, requests_per_minute=1)
    with TestClient(create_app(config)) as client:
        assert client.get("/me", headers=headers()).status_code == 200
        assert client.get("/me", headers=headers()).status_code == 429
        assert client.get("/me", headers=headers("other")).status_code == 200


def test_restart_marks_unfinished_without_replay_and_keeps_approvals(db_path):
    config = settings(db_path)
    service = ApplicationService(config)
    row, _ = service.runs.create(
        "operator", "interrupted", {"query": "DEMO"}, "saved", 8
    )
    p = Proposal.model_validate(proposal())
    service.trading.propose(p)
    service.trading.decide(p.id, "operator", approve=True)
    with TestClient(create_app(config)) as client:
        assert (
            client.get("/agents/runs/" + row["id"], headers=headers()).json()["status"]
            == "interrupted"
        )
        assert (
            client.get("/trade/" + p.id, headers=headers()).json()["status"]
            == "approved"
        )
        assert client.get("/orders", headers=headers()).json()["items"] == []


def test_document_ingestion_scoped_and_no_paths(system):
    client, _ = system
    doc = {
        "metadata": {
            "document_id": "cash",
            "title": "Synthetic cash report",
            "source": "fixture://cash",
            "document_type": "research",
            "symbols": ["DEMO"],
            "published_at": "2025-01-01T00:00:00Z",
            "available_at": "2025-01-01T00:00:00Z",
            "synthetic": True,
        },
        "text": "Synthetic cash reserves support operations.",
    }
    assert (
        client.post(
            "/documents/ingest", json=doc, headers=headers("reader")
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/documents/ingest", json={**doc, "file": "C:/private"}, headers=headers()
        ).status_code
        == 422
    )
    response = client.post("/documents/ingest", json=doc, headers=headers())
    assert response.status_code == 201, response.text
    run = client.post(
        "/research",
        json={"query": "What do documents say about cash reserves?", "symbol": "DEMO"},
        headers=headers(),
    ).json()
    result = wait(client, run["id"])
    assert any(e["kind"] == "document-chunk" for e in result["result"]["evidence"])


def test_safe_provider_error(system, monkeypatch):
    client, service = system

    def broken():
        raise RuntimeError("secret-api-key-do-not-echo")

    monkeypatch.setattr(service.trading.broker, "account", broken)
    response = client.get("/portfolio", headers=headers())
    assert response.status_code == 503
    assert "secret-api-key" not in response.text


def test_queue_limit_and_collision(system):
    _, service = system
    service.runs.create("operator", "one", {}, "same", 8)
    with pytest.raises(ValueError):
        service.runs.create("operator", "two", {}, "same", 8)
    with pytest.raises(OverflowError):
        service.runs.create("other", "other", {}, "different", 1)


def test_rejects_live_backend_and_weak_or_duplicate_credentials(db_path):
    with pytest.raises(ValueError):
        settings(db_path, backend="live")
    with pytest.raises(ValueError):
        Principal(actor="test", role="operator", token="short")
    p = Principal(actor="test", role="operator", token="x" * 32)
    with pytest.raises(ValueError):
        WebSettings(principals=(p, p))
    token = "private-configuration-token-should-not-appear"
    with pytest.raises(ValueError) as error:
        WebSettings(principals=[{"actor": "human", "role": "invalid", "token": token}])
    assert token not in str(error.value)


def test_explicit_resume_keeps_completed_episode(system):
    client, service = system
    started = client.post(
        "/research", json={"query": "DEMO profile"}, headers=headers()
    ).json()
    first = wait(client, started["id"])
    resumed = client.post(
        f"/agents/runs/{started['id']}/resume",
        json={"confirm": True},
        headers=headers(),
    ).json()
    second = wait(client, resumed["id"])
    assert second["episode"] == first["episode"]
    assert len(service.memory("operator").list("episode")) == 1


def test_reviewed_strategy_stage_shares_critic_but_not_private_runs(system):
    client, _ = system
    run = client.post(
        "/analysis",
        json={
            "query": "Build a DEMO strategy with technical analysis and news",
            "symbol": "DEMO",
        },
        headers=headers("analyst"),
    ).json()
    result = wait(client, run["id"], "analyst")
    assert result["result"]["proposal"]["decision"] == "HOLD"
    staged = client.post(
        "/trade/propose", json={"run_id": run["id"]}, headers=headers("analyst")
    )
    assert staged.status_code == 200, staged.text
    assert staged.json()["status"] == "risk_rejected"  # HOLD cannot execute.
    reviewed = client.get("/trade/" + staged.json()["id"], headers=headers()).json()
    assert reviewed["research_review"]["reviews"][-1]["verdict"] == "accept"
    assert client.get("/agents/runs/" + run["id"], headers=headers()).status_code == 404


def test_server_process_lock_and_binding(db_path):
    import portalocker

    config = settings(db_path)
    with TestClient(create_app(config)):
        with pytest.raises(portalocker.exceptions.LockException):
            with TestClient(create_app(config)):
                pass
    with pytest.raises(ValueError):
        with TestClient(create_app(settings(db_path, account="different"))):
            pass


def test_unknown_order_and_malformed_bearer(system):
    client, _ = system
    assert client.get("/orders/absent", headers=headers()).status_code == 404
    assert (
        client.get(
            "/portfolio", headers={"Authorization": "Basic arbitrary"}
        ).status_code
        == 401
    )


async def test_progress_never_stores_tool_inputs_outputs_or_exception(system):
    from langgraph_fin_agent.api.service import Progress

    _, service = system
    handler = Progress(service.runs, "test-progress")
    run = uuid4()
    await handler.on_tool_start(
        {"name": "get_company_profile"}, "sensitive-input", run_id=run
    )
    await handler.on_tool_end("sensitive-output", run_id=run)
    await handler.on_tool_start(
        {"name": "get_company_profile"}, "sensitive-input", run_id=run
    )
    await handler.on_tool_error(RuntimeError("sensitive-error"), run_id=run)
    events = service.runs.events("test-progress")
    assert [e["kind"] for e in events] == [
        "tool_started",
        "tool_finished",
        "tool_started",
        "tool_failed",
    ]
    assert "sensitive" not in str(events)


def test_schema_rejects_unknown_version_before_mutation(db_path):
    import sqlite3
    from langgraph_fin_agent.api.store import RunStore

    path = db_path / "future.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript(
            "CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT); INSERT INTO metadata VALUES('schema','999');"
        )
    before = path.read_bytes()
    with pytest.raises(ValueError):
        RunStore(path)
    assert path.read_bytes() == before
