"""Static shell and new authenticated reads for the supplied frontend designs."""

import pytest
from fastapi.testclient import TestClient

from langgraph_fin_agent.api.app import create_app
from langgraph_fin_agent.api.contracts import WebSettings, Principal


@pytest.fixture
def frontend(db_path):
    config = WebSettings(
        directory=db_path,
        principals=(
            Principal(actor="human", role="operator", token="a" * 40),
            Principal(actor="other", role="researcher", token="b" * 40),
            Principal(actor="viewer", role="viewer", token="c" * 40),
        ),
    )
    with TestClient(create_app(config)) as client:
        yield client


AUTH = {"Authorization": "Bearer " + "a" * 40}
OTHER = {"Authorization": "Bearer " + "b" * 40}
VIEWER = {"Authorization": "Bearer " + "c" * 40}


def test_company_lookup_requires_auth_and_supports_names(frontend):
    assert frontend.get("/companies/search?q=Demo").status_code == 401
    result = frontend.get("/companies/search?q=Demo", headers=VIEWER)
    assert result.status_code == 200
    assert result.json()["items"][0]["name"] == "Demo Company (synthetic)"
    assert (
        frontend.get("/companies/search?q=Unknown", headers=AUTH).json()["items"] == []
    )
    assert frontend.get("/companies/search?q=", headers=AUTH).status_code == 422
    assert (
        frontend.get("/companies/search?q=" + "x" * 101, headers=AUTH).status_code
        == 422
    )


def test_shell_public_but_contains_no_portfolio_data(frontend):
    shell = frontend.get("/ui")
    assert shell.status_code == 200
    assert "AgentTrade" in shell.text and "10000" not in shell.text
    assert "frame-ancestors 'none'" in shell.headers["Content-Security-Policy"]
    assert "script-src 'self'" in shell.headers["Content-Security-Policy"]
    assert frontend.get("/").url.path == "/ui"
    for asset in ("styles.css", "app.js", "client.js", "spatial.js"):
        response = frontend.get("/assets/" + asset)
        assert response.status_code == 200
        assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert frontend.get("/assets/%2e%2e/api/app.py").status_code == 404


@pytest.mark.parametrize(
    "path", ["/controls/risk", "/market/DEMO/bars", "/agents/catalog", "/documents"]
)
def test_new_reads_require_authentication(frontend, path):
    assert frontend.get(path).status_code == 401


def test_risk_reads_track_actual_kill_switch_and_no_override(frontend):
    first = frontend.get("/controls/risk", headers=AUTH).json()
    assert first["limits"]["allowed_symbols"] == ["DEMO"]
    assert first["override_allowed"] is False and first["kill_switch"] is False
    response = frontend.post(
        "/controls/kill-switch", headers=AUTH, json={"confirm": True, "enabled": True}
    )
    assert response.status_code == 200
    assert frontend.get("/controls/risk", headers=VIEWER).json()["kill_switch"] is True
    assert (
        frontend.post(
            "/controls/kill-switch",
            headers=VIEWER,
            json={"confirm": True, "enabled": False},
        ).status_code
        == 403
    )


def test_market_bars_are_explicit_synthetic_and_validated(frontend):
    response = frontend.get("/market/DEMO/bars", headers=AUTH)
    assert response.status_code == 200
    data = response.json()
    assert data["synthetic"] is True
    assert data["kind"] == "daily-bars" and len(data["records"]) == 40
    assert frontend.get("/market/bad/bars", headers=AUTH).status_code == 422
    assert frontend.get("/market/UNKNOWN/bars", headers=AUTH).status_code == 503


def test_catalog_matches_existing_graph_members(frontend):
    from langgraph_fin_agent.graph import MEMBERS

    result = frontend.get("/agents/catalog", headers=AUTH).json()
    assert set(MEMBERS) <= set(result["nodes"])
    assert result["routing"] == "dynamic" and result["execution_authority"] is False
    assert result["layout"] == "schematic"


def test_scoped_document_browsing_search_and_citations(frontend):
    assert frontend.get("/documents", headers=AUTH).json()["items"] == []
    body = {
        "text": "Synthetic cash reserves support DEMO operations.",
        "metadata": {
            "document_id": "cash",
            "title": "Synthetic liquidity report",
            "source": "fixture://cash",
            "document_type": "research",
            "symbols": ["DEMO"],
            "published_at": "2025-01-01T00:00:00Z",
            "available_at": "2025-01-01T00:00:00Z",
            "synthetic": True,
        },
    }
    assert (
        frontend.post("/documents/ingest", headers=AUTH, json=body).status_code == 201
    )
    listed = frontend.get("/documents?limit=1", headers=AUTH).json()
    assert listed["items"][0]["metadata"]["title"] == body["metadata"]["title"]
    assert listed["items"][0]["chunks"] == 1
    assert (
        frontend.get(
            "/documents?after=" + str(listed["next_after"]), headers=AUTH
        ).json()["items"]
        == []
    )
    assert frontend.get("/documents", headers=OTHER).json()["items"] == []
    assert frontend.get("/documents?limit=101", headers=AUTH).status_code == 422
    result = frontend.post(
        "/documents/search", headers=AUTH, json={"query": "cash reserves"}
    ).json()
    assert result["items"][0]["records"][0]["page"] == 1
    assert result["items"][0]["kind"] == "document-chunk"
    filtered = frontend.post(
        "/documents/search",
        headers=AUTH,
        json={"query": "cash reserves", "filters": {"symbols": ["OTHER"]}},
    )
    assert filtered.json()["items"] == []
    assert (
        frontend.post(
            "/documents/search", headers=OTHER, json={"query": "cash reserves"}
        ).status_code
        == 409
    )
    assert (
        frontend.post(
            "/documents/search", headers=VIEWER, json={"query": "cash reserves"}
        ).status_code
        == 403
    )


def test_search_rejects_path_and_identity_overrides(frontend):
    assert (
        frontend.post(
            "/documents/search",
            headers=AUTH,
            json={"query": "cash", "directory": "../private"},
        ).status_code
        == 422
    )
    assert frontend.post("/documents/search", json={"query": "cash"}).status_code == 401
