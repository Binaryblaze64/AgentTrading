"""Streamlit rendering and explicit human action tests with a fake HTTP boundary."""

from pathlib import Path
import httpx
from streamlit.testing.v1 import AppTest

SCRIPT = Path(__file__).resolve().parents[1] / "langgraph_fin_agent" / "dashboard.py"


def test_dashboard_signed_out_has_no_portfolio_or_side_effects():
    app = AppTest.from_file(str(SCRIPT), default_timeout=15).run()
    assert not app.exception
    assert app.title[0].value == "AgentTrade AI"
    assert len(app.metric) == 0
    assert app.text_input[0].label == "API access token"


def test_dashboard_connect_portfolio_and_explicit_capture(monkeypatch):
    calls = []

    def request(self, method, path, **kwargs):
        calls.append((method, path, kwargs))
        payload = {
            "/me": {
                "actor": "operator",
                "role": "operator",
                "account": "demo",
                "backend": "mock",
            },
            "/portfolio": {"equity": "10000", "cash": "10000", "buying_power": "10000"},
            "/positions?limit=100": {"items": []},
            "/memory/portfolio?limit=100": {"items": []},
            "/portfolio/capture": {"id": "observation"},
        }[path]
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(httpx.Client, "request", request)
    app = AppTest.from_file(str(SCRIPT), default_timeout=15).run()
    app.text_input[0].set_value("synthetic-test-token")
    app.button[0].click().run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["$10000", "$10000", "$10000"]
    assert all(method == "GET" for method, _, _ in calls)
    button = next(b for b in app.button if b.label == "Capture portfolio snapshot")
    button.click().run()
    assert not app.exception
    assert len([c for c in calls if c[0] == "POST"]) == 1


def test_dashboard_approval_needs_review_and_does_not_auto_execute(monkeypatch):
    calls = []

    def request(self, method, path, **kwargs):
        calls.append((method, path))
        if path == "/me":
            payload = {
                "actor": "operator",
                "role": "operator",
                "account": "demo",
                "backend": "mock",
            }
        elif path == "/portfolio":
            payload = {"equity": "10000", "cash": "10000", "buying_power": "10000"}
        elif path == "/trade/proposals?limit=100":
            payload = {"items": [{"id": "proposal"}]}
        elif path.startswith("/trade/proposal"):
            payload = {
                "status": "pending",
                "proposal": {"symbol": "DEMO", "quantity": 2},
                "approval": None,
                "research_review": {
                    "reviews": [{"verdict": "accept", "citations": ["critic-fixture"]}]
                },
                "audit": [],
                "order": None,
            }
        else:
            payload = {"items": []}
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(httpx.Client, "request", request)
    app = AppTest.from_file(str(SCRIPT), default_timeout=15).run()
    app.text_input[0].set_value("synthetic-test-token")
    app.button[0].click().run()
    app.radio[0].set_value("Approvals").run()
    assert not app.exception
    assert "critic-fixture" in str([element.value for element in app.json])
    assert next(b for b in app.button if b.label == "Approve proposal").disabled
    app.checkbox[0].check().run()
    next(b for b in app.button if b.label == "Approve proposal").click().run()
    assert not app.exception
    assert ("POST", "/trade/proposal/approve") in calls
    assert not any(path.endswith("/execute") for _, path in calls)


def test_dashboard_failure_does_not_echo_sensitive_detail(monkeypatch):
    def request(*args, **kwargs):
        return httpx.Response(403, json={"detail": "private-secret"})

    monkeypatch.setattr(httpx.Client, "request", request)
    app = AppTest.from_file(str(SCRIPT), default_timeout=15).run()
    app.button[0].click().run()
    assert not app.exception
    assert app.error and "private-secret" not in app.error[0].value
