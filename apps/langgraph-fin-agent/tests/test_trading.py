from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import sqlite3

import pytest

from langgraph_fin_agent.trading.execution import ExecutionService
from langgraph_fin_agent.trading.ledger import Ledger
from langgraph_fin_agent.trading.mock import MockBroker
from langgraph_fin_agent.trading.models import Proposal, RiskLimits, utcnow
from langgraph_fin_agent.trading.risk import assess


@pytest.fixture
def system(db_path):
    broker = MockBroker(db_path / "mock.sqlite")
    ledger = Ledger(db_path / "ledger.sqlite")
    service = ExecutionService(ledger, broker, RiskLimits(), {"human"})
    return service, broker


def proposal(**changes):
    now = utcnow()
    return Proposal(
        symbol="DEMO",
        decision="BUY",
        quantity=2,
        limit_price=Decimal("42"),
        created_at=now,
        expires_at=now + timedelta(minutes=10),
        data_timestamp=now,
        rationale="Human-authored synthetic paper test",
        **changes,
    )


def pending(service, p=None):
    p = p or proposal()
    assert service.propose(p)["status"] == "pending"
    return p


def approved(service, p=None):
    p = pending(service, p)
    assert service.decide(p.id, "human", approve=True)["status"] == "approved"
    return p


def test_success_and_duplicate_execution(system):
    service, broker = system
    p = approved(service)
    result = service.execute(p.id, "human")
    assert result["status"] == "filled"
    assert broker.snapshot("DEMO").cash == Decimal("9916")
    assert service.execute(p.id, "human")["status"] == "filled"
    assert len(broker.orders()) == 1
    assert len([a for a in service.ledger.history(p.id) if a["kind"] == "risk"]) == 3


def test_pending_and_rejected_never_submit(system):
    service, broker = system
    p = pending(service)
    assert service.execute(p.id, "human")["status"] == "pending"
    service.decide(p.id, "human", approve=False)
    assert service.execute(p.id, "human")["status"] == "human_rejected"
    assert broker.orders() == []


def test_unauthorized_approval(system):
    service, broker = system
    p = pending(service)
    with pytest.raises(PermissionError):
        service.decide(p.id, "agent", approve=True)
    with pytest.raises(PermissionError):
        service.execute(p.id, "agent")
    assert broker.orders() == []


def test_risk_rejection(system):
    service, broker = system
    p = proposal().model_copy(update={"quantity": 100})
    assert service.propose(p)["status"] == "risk_rejected"
    with pytest.raises(ValueError):
        service.decide(p.id, "human", approve=True)
    assert broker.orders() == []


def test_approval_revalidated(system):
    service, broker = system
    p = approved(service)
    broker.market_open = False
    assert service.execute(p.id, "human")["status"] == "risk_rejected"
    assert broker.orders() == []


def test_stale_price_after_approval(system):
    service, broker = system
    p = approved(service)
    broker.quote_age = 1000
    assert service.execute(p.id, "human")["status"] == "risk_rejected"
    assert broker.orders() == []


def test_approval_expiry(system):
    service, broker = system
    p = approved(service)
    service.clock = lambda: p.created_at + timedelta(hours=1)
    assert service.execute(p.id, "human")["status"] == "expired"
    assert broker.orders() == []


def test_restart_keeps_approval_and_fill(system):
    service, broker = system
    p = approved(service)
    restarted = ExecutionService(
        Ledger(service.ledger.path), MockBroker(broker.path), RiskLimits(), {"human"}
    )
    assert restarted.execute(p.id, "human")["status"] == "filled"
    assert service.execute(p.id, "human")["status"] == "filled"
    assert len(broker.orders()) == 1


def test_ambiguous_submission_reconciles_without_resubmission(system):
    service, broker = system
    p = approved(service)
    broker.mode = "ambiguous"
    assert service.execute(p.id, "human")["status"] == "unknown"
    assert service.execute(p.id, "human")["status"] == "unknown"
    assert len(broker.orders()) == 1
    assert service.reconcile(p.id)["status"] == "filled"
    assert len(broker.orders()) == 1


def test_crash_after_intent_before_submit_stays_unknown(system):
    service, broker = system
    p = approved(service)
    with service.ledger.transaction() as db:
        db.execute("UPDATE proposals SET status='submitting' WHERE id=?", (p.id,))
    assert service.reconcile(p.id)["status"] == "unknown"
    assert service.execute(p.id, "human")["status"] == "unknown"
    assert broker.orders() == []


def test_unresolved_intent_blocks_other_approvals(system):
    service, broker = system
    a, b = approved(service), approved(service)
    with service.ledger.transaction() as db:
        db.execute("UPDATE proposals SET status='unknown' WHERE id=?", (a.id,))
    assert service.execute(b.id, "human")["status"] == "approved"
    assert broker.orders() == []


def test_concurrent_duplicate_execution(system):
    service, broker = system
    p = approved(service)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: service.execute(p.id, "human"), range(2)))
    assert service.reconcile(p.id)["status"] == "filled"
    assert len(broker.orders()) == 1


def test_concurrent_orders_recheck_cash(system):
    service, broker = system
    with broker.state() as data:
        data["cash"] = "100"
        data["baseline"] = "100"
    service.limits = RiskLimits(max_concentration=1, max_exposure_fraction=1)
    a, b = approved(service), approved(service)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda p: service.execute(p.id, "human"), [a, b]))
    # A blocked second intent may remain approved; retry once the first reconciles.
    service.reconcile(a.id)
    service.reconcile(b.id)
    service.execute(a.id, "human")
    service.execute(b.id, "human")
    assert len(broker.orders()) == 1
    assert broker.snapshot("DEMO").cash == 16


def test_partial_fill_cancellation(system):
    service, broker = system
    p = approved(service)
    broker.mode = "partial"
    result = service.execute(p.id, "human")
    assert result["status"] == "partially_filled"
    assert broker.snapshot("DEMO").cash == 9958
    assert service.cancel(p.id, "human")["status"] == "canceled"
    assert broker.snapshot("DEMO").positions[0].quantity == 1


def test_sell_accounting_and_no_short(system):
    service, broker = system
    buy = approved(service)
    service.execute(buy.id, "human")
    sell = proposal().model_copy(update={"decision": "SELL", "quantity": 1})
    approved(service, sell)
    assert service.execute(sell.id, "human")["status"] == "filled"
    assert broker.snapshot("DEMO").positions[0].quantity == 1
    too_many = proposal().model_copy(update={"decision": "SELL", "quantity": 2})
    assert service.propose(too_many)["status"] == "risk_rejected"


def test_persisted_kill_switch(system):
    service, broker = system
    p = approved(service)
    service.set_kill_switch(True, "human")
    restarted = ExecutionService(
        Ledger(service.ledger.path), broker, RiskLimits(), {"human"}
    )
    assert restarted.execute(p.id, "human")["status"] == "risk_rejected"
    assert broker.orders() == []


def test_immutable_payload_and_single_approval(system):
    service, broker = system
    p = approved(service)
    with pytest.raises(sqlite3.IntegrityError):
        with service.ledger.transaction() as db:
            db.execute("UPDATE proposals SET payload='{}' WHERE id=?", (p.id,))
    with pytest.raises(ValueError):
        service.decide(p.id, "human", approve=True)


def test_provider_failure_fails_closed(system, monkeypatch):
    service, broker = system
    p = approved(service)

    def broken(_):
        raise RuntimeError("private-secret")

    monkeypatch.setattr(broker, "snapshot", broken)
    assert service.execute(p.id, "human")["status"] == "risk_rejected"
    assert "private-secret" not in str(service.ledger.history(p.id))
    assert broker.orders() == []


def test_account_binding(system, db_path):
    service, broker = system
    p = approved(service)
    other = MockBroker(db_path / "other.sqlite")
    wrong = ExecutionService(service.ledger, other, RiskLimits(), {"human"})
    assert wrong.execute(p.id, "human")["status"] == "risk_rejected"
    assert other.orders() == []


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"max_order_value": Decimal("10")}, "order_value_limit"),
        ({"max_position_value": Decimal("10")}, "position_value_limit"),
        ({"max_exposure_fraction": Decimal(".001")}, "exposure_limit"),
        ({"max_concentration": Decimal(".001")}, "concentration_limit"),
        ({"allowed_symbols": frozenset({"OTHER"})}, "symbol_not_allowed"),
    ],
)
def test_risk_limits(system, change, reason):
    service, broker = system
    assessment = assess(
        proposal(),
        broker.snapshot("DEMO"),
        RiskLimits(**change),
        utcnow(),
        kill_switch=False,
        daily_orders=0,
    )
    assert not assessment.approved
    assert reason in assessment.reasons


@pytest.mark.parametrize(
    "snapshot_change,reason",
    [
        ({"daily_pnl": Decimal("-500")}, "daily_loss_limit"),
        ({"cash": Decimal("0")}, "insufficient_cash_or_buying_power"),
        ({"buying_power": Decimal("0")}, "insufficient_cash_or_buying_power"),
        ({"market_open": False}, "market_closed"),
        ({"eligible_asset": False}, "not_tradable_us_equity"),
        ({"account_blocked": True}, "account_blocked"),
        ({"daily_orders": 10}, "daily_order_limit"),
    ],
)
def test_snapshot_checks(system, snapshot_change, reason):
    service, broker = system
    snapshot = broker.snapshot("DEMO").model_copy(update=snapshot_change)
    assessment = assess(
        proposal(), snapshot, RiskLimits(), utcnow(), kill_switch=False, daily_orders=0
    )
    assert reason in assessment.reasons


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity": -1},
        {"quantity": 1.5},
        {"quantity": True},
        {"limit_price": "NaN"},
        {"limit_price": "1.001"},
        {"decision": "SHORT"},
    ],
)
def test_proposal_validation(changes):
    data = proposal().model_dump() | changes
    with pytest.raises(ValueError):
        Proposal.model_validate(data)


def test_approval_expiring_during_lookup_prevents_submission(system, monkeypatch):
    service, broker = system
    p = approved(service)

    def delayed_lookup(_):
        service.clock = lambda: p.created_at + timedelta(minutes=6)
        return None

    monkeypatch.setattr(broker, "lookup", delayed_lookup)
    assert service.execute(p.id, "human")["status"] == "expired"
    assert broker.orders() == []


def test_kill_switch_during_lookup_prevents_submission(system, monkeypatch):
    service, broker = system
    p = approved(service)

    def lookup(_):
        service.set_kill_switch(True, "human")
        return None

    monkeypatch.setattr(broker, "lookup", lookup)
    assert service.execute(p.id, "human")["status"] == "risk_rejected"
    assert broker.orders() == []


def test_daily_count_does_not_double_count_own_intent(system):
    service, broker = system
    service.limits = RiskLimits(max_daily_orders=1)
    p = approved(service)
    assert service.execute(p.id, "human")["status"] == "filled"
    assert service.propose(proposal())["status"] == "risk_rejected"


def test_position_count_and_open_order_risk(system):
    from langgraph_fin_agent.trading.models import Position

    service, broker = system
    snapshot = broker.snapshot("DEMO").model_copy(
        update={
            "positions": (
                Position(symbol="OTHER", quantity=1, market_value=42, cost_basis=42),
            )
        }
    )
    result = assess(
        proposal(),
        snapshot,
        RiskLimits(max_positions=1),
        utcnow(),
        kill_switch=False,
        daily_orders=0,
    )
    assert "position_count_limit" in result.reasons
    broker.mode = "accept"
    p = approved(service)
    service.execute(p.id, "human")
    assert broker.snapshot("DEMO").buying_power == 9916
    assert service.propose(proposal())["status"] == "risk_rejected"


def test_hold_cannot_execute(system):
    service, broker = system
    hold = proposal().model_copy(update={"decision": "HOLD", "quantity": 0})
    assert service.propose(hold)["status"] == "risk_rejected"
    assert broker.orders() == []


def test_cli_noninteractive_approval_refused(system, monkeypatch):
    from langgraph_fin_agent.trading import __main__ as cli

    service, broker = system
    p = pending(service)
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "paper",
            "--ledger",
            service.ledger.path,
            "--mock-db",
            broker.path,
            "approve",
            p.id,
        ],
    )
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit):
        cli.main()
    assert service.ledger.get(p.id)["status"] == "pending"


def test_cli_exact_human_confirmation_persists(system, monkeypatch):
    from langgraph_fin_agent.trading import __main__ as cli

    service, broker = system
    p = pending(service)
    monkeypatch.setattr(cli.getpass, "getuser", lambda: "human")
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "paper",
            "--ledger",
            service.ledger.path,
            "--mock-db",
            broker.path,
            "approve",
            p.id,
        ],
    )
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "APPROVE " + p.id)
    cli.main()
    assert service.ledger.get(p.id)["status"] == "approved"
    assert broker.orders() == []


def test_invalid_constructed_proposal_cannot_bypass_validation(system):
    service, broker = system
    invalid = proposal().model_copy(update={"quantity": -1})
    with pytest.raises(ValueError):
        service.propose(invalid)
    assert broker.orders() == []


def test_regression_research_tools_do_not_expose_execution():
    from langgraph_fin_agent.graph import FINANCIAL_DATA_TOOLS, WEB_RESEARCH_TOOLS

    names = {tool.name for tool in FINANCIAL_DATA_TOOLS + WEB_RESEARCH_TOOLS}
    assert not names & {
        "submit_order",
        "execute",
        "approve",
        "cancel",
        "set_kill_switch",
    }


def test_price_drift_and_stale_account(system):
    service, broker = system
    snapshot = broker.snapshot("DEMO")
    drift = proposal().model_copy(update={"limit_price": Decimal("50")})
    result = assess(
        drift, snapshot, RiskLimits(), utcnow(), kill_switch=False, daily_orders=0
    )
    assert "price_deviation" in result.reasons
    snapshot = snapshot.model_copy(
        update={"captured_at": utcnow() - timedelta(minutes=5)}
    )
    result = assess(
        proposal(), snapshot, RiskLimits(), utcnow(), kill_switch=False, daily_orders=0
    )
    assert "stale_or_future_account" in result.reasons


def test_reconcile_mismatched_order_keeps_unknown(system, monkeypatch):
    service, broker = system
    p = approved(service)
    broker.mode = "ambiguous"
    service.execute(p.id, "human")
    original = broker.lookup(service.ledger.get(p.id)["client_id"])
    monkeypatch.setattr(
        broker, "lookup", lambda _: original.model_copy(update={"symbol": "WRONG"})
    )
    assert service.reconcile(p.id)["status"] == "unknown"


def test_partial_fill_reconciliation_to_full(system):
    service, broker = system
    p = approved(service)
    broker.mode = "partial"
    result = service.execute(p.id, "human")
    assert result["status"] == "partially_filled"
    broker.fill(result["client_id"], "1", "42")
    assert service.reconcile(p.id)["status"] == "filled"
    assert broker.snapshot("DEMO").cash == 9916


def test_broker_rejection_not_retried(system):
    service, broker = system
    p = approved(service)
    broker.mode = "reject"
    assert service.execute(p.id, "human")["status"] == "rejected"
    service.execute(p.id, "human")
    assert len(broker.orders()) == 1
    assert broker.snapshot("DEMO").cash == 10000
