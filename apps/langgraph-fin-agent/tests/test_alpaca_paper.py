import json
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
import requests

from langgraph_fin_agent.trading.alpaca import (
    AlpacaPaperBroker,
    RestrictedSession,
    PAPER_URL,
    DATA_URL,
)
from langgraph_fin_agent.trading.broker import BrokerUnavailable
from langgraph_fin_agent.trading.models import Proposal, utcnow


def proposal():
    now = utcnow()
    return Proposal(
        symbol="AAPL",
        decision="BUY",
        quantity=1,
        limit_price=Decimal("42"),
        rationale="Paper fixture",
        data_timestamp=now,
        expires_at=now + timedelta(minutes=5),
    )


def raw_order(client="client-test", status="new"):
    now = utcnow().isoformat()
    return {
        "id": str(uuid4()),
        "client_order_id": client,
        "created_at": now,
        "updated_at": now,
        "submitted_at": now,
        "order_class": "simple",
        "time_in_force": "day",
        "status": status,
        "extended_hours": False,
        "symbol": "AAPL",
        "side": "buy",
        "qty": "1",
        "limit_price": "42",
        "filled_qty": "0",
        "filled_avg_price": None,
        "type": "limit",
    }


def response(code, body):
    result = requests.Response()
    result.status_code = code
    result._content = json.dumps(body).encode()
    return result


def test_real_sdk_submit_request_is_paper_limit_and_idempotent_key(monkeypatch):
    calls = []

    def fake(session, method, url, **kwargs):
        calls.append((method, url, kwargs))
        return response(200, raw_order())

    monkeypatch.setattr(requests.Session, "request", fake)
    broker = AlpacaPaperBroker("fixture-key", "fixture-secret")
    order = broker.submit(proposal(), "client-test")
    assert order.status == "accepted"
    assert len(calls) == 1
    method, url, kwargs = calls[0]
    assert method == "POST" and url == PAPER_URL + "/v2/orders"
    assert kwargs["json"]["type"] == "limit"
    assert kwargs["json"]["client_order_id"] == "client-test"
    assert kwargs["json"]["extended_hours"] is False
    assert kwargs["timeout"] == (5, 10)
    assert kwargs["allow_redirects"] is False
    assert broker._trade._retry == 0


@pytest.mark.parametrize("code", [429, 500, 503])
def test_no_sdk_submission_retry(monkeypatch, code):
    calls = []

    def fake(*args, **kwargs):
        calls.append(1)
        return response(code, {"code": code, "message": "private-secret"})

    monkeypatch.setattr(requests.Session, "request", fake)
    broker = AlpacaPaperBroker("fixture", "fixture")
    with pytest.raises(BrokerUnavailable) as exc:
        broker.submit(proposal(), "client")
    assert len(calls) == 1
    assert "private-secret" not in str(exc.value)


def test_timeout_submission_not_retried(monkeypatch):
    calls = []

    def fake(*a, **k):
        calls.append(1)
        raise requests.Timeout("private-secret")

    monkeypatch.setattr(requests.Session, "request", fake)
    with pytest.raises(BrokerUnavailable):
        AlpacaPaperBroker("fixture", "fixture").submit(proposal(), "client")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "url",
    [
        "https://api.alpaca.markets/v2/orders",
        "http://paper-api.alpaca.markets/v2/orders",
        "https://paper-api.alpaca.markets.evil.test/v2/orders",
        "https://user:pass@paper-api.alpaca.markets/v2/orders",
    ],
)
def test_transport_rejects_live_or_override_urls(url):
    with pytest.raises(BrokerUnavailable):
        RestrictedSession(PAPER_URL).request("POST", url)


def test_paper_configuration_and_mutation(monkeypatch):
    with pytest.raises(ValueError):
        AlpacaPaperBroker("fixture", "fixture", paper=False)
    monkeypatch.setenv("ALPACA_PAPER", "false")
    with pytest.raises(ValueError):
        AlpacaPaperBroker("fixture", "fixture")
    monkeypatch.setenv("ALPACA_PAPER", "true")
    broker = AlpacaPaperBroker("fixture", "fixture")
    broker._trade._base_url = "https://api.alpaca.markets"
    with pytest.raises(BrokerUnavailable):
        broker.submit(proposal(), "client")


def test_data_transport_is_read_only():
    with pytest.raises(BrokerUnavailable):
        RestrictedSession(DATA_URL).request("POST", DATA_URL + "/v2/orders")


def test_lookup_404_only_means_absent(monkeypatch):
    monkeypatch.setattr(
        requests.Session,
        "request",
        lambda *a, **k: response(404, {"message": "not found"}),
    )
    broker = AlpacaPaperBroker("fixture", "fixture")
    assert broker.lookup("missing") is None
    monkeypatch.setattr(
        requests.Session, "request", lambda *a, **k: response(500, {"message": "error"})
    )
    with pytest.raises(BrokerUnavailable):
        broker.lookup("missing")


def test_sdk_snapshot_mapping(monkeypatch):
    broker = AlpacaPaperBroker("fixture", "fixture")
    monkeypatch.setattr(
        broker._trade,
        "get_account",
        lambda: SimpleNamespace(
            id="paper-account",
            cash="10000",
            buying_power="40000",
            equity="10000",
            last_equity="10000",
            currency="USD",
            trading_blocked=False,
            account_blocked=False,
        ),
    )
    monkeypatch.setattr(broker._trade, "get_all_positions", lambda: [])
    monkeypatch.setattr(
        broker._trade, "get_clock", lambda: SimpleNamespace(is_open=True)
    )
    monkeypatch.setattr(
        broker._trade,
        "get_asset",
        lambda _: SimpleNamespace(
            asset_class="us_equity", exchange="NASDAQ", tradable=True
        ),
    )
    monkeypatch.setattr(broker._trade, "get_orders", lambda **k: [])
    monkeypatch.setattr(
        broker._data,
        "get_stock_latest_quote",
        lambda _: {
            "AAPL": SimpleNamespace(bid_price=42, ask_price=42, timestamp=utcnow())
        },
    )
    snapshot = broker.snapshot("AAPL")
    assert snapshot.eligible_asset and snapshot.market_open
    assert snapshot.cash == 10000 and snapshot.buying_power == 40000
    assert snapshot.quote.symbol == "AAPL"


def test_incomplete_history_fails_closed(monkeypatch):
    broker = AlpacaPaperBroker("fixture", "fixture")
    monkeypatch.setattr(broker._trade, "get_orders", lambda **k: [None] * 500)
    with pytest.raises(BrokerUnavailable):
        broker.orders()
