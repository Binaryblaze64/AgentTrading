"""Explicit operator reads of portfolio and ledger state. No execution calls."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from .models import PortfolioSnapshot
from ..trading.models import Order, Proposal, utcnow


def capture_portfolio(repository, broker, backend, observation_id=None):
    observation_id = observation_id or str(uuid4())
    try:
        existing = repository.get("portfolio", observation_id)
        if existing["backend"] != backend:
            raise ValueError("Observation belongs to another backend")
        return existing
    except KeyError:
        pass
    start = utcnow()
    account = broker.account()
    positions = account["positions"] if "positions" in account else broker.positions()
    snapshot = PortfolioSnapshot(
        id=observation_id,
        account_id=account["account_id"],
        backend=backend,
        started_at=start,
        captured_at=utcnow(),
        cash=account["cash"],
        buying_power=account["buying_power"],
        equity=account["equity"],
        positions=positions,
        realized_pnl=account.get("realized_pnl"),
        unrealized_pnl=account.get("unrealized_pnl"),
    )
    return repository.save_portfolio(snapshot)


def portfolio_change(earlier, later):
    earlier, later = (
        PortfolioSnapshot.model_validate(earlier),
        PortfolioSnapshot.model_validate(later),
    )
    if (
        earlier.account_id != later.account_id
        or earlier.backend != later.backend
        or earlier.captured_at > later.captured_at
    ):
        raise ValueError("Portfolio observations are not comparable")
    result = {
        "from": earlier.id,
        "to": later.id,
        "equity_change": str(later.equity - earlier.equity),
        "cash_change": str(later.cash - earlier.cash),
        "limitation": "Account changes include all activity and cash flows; not strategy returns or causal trade attribution.",
    }
    for name in ("realized_pnl", "unrealized_pnl"):
        before, after = getattr(earlier, name), getattr(later, name)
        result[name + "_change"] = (
            str(after - before) if before is not None and after is not None else None
        )
    return result


def observe_outcome(repository, episode_id, ledger_path, backend):
    episode = repository.get("episode", episode_id)
    if not episode["proposal"]:
        raise ValueError("Episode has no proposal")
    proposal = Proposal.model_validate(episode["proposal"])
    path = Path(ledger_path).resolve()
    if not path.is_file():
        raise ValueError("Ledger must already exist")
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        schema = db.execute(
            "SELECT value FROM metadata WHERE key='schema_version'"
        ).fetchone()
        account = db.execute(
            "SELECT value FROM metadata WHERE key='account_id'"
        ).fetchone()
        row = db.execute(
            "SELECT * FROM proposals WHERE id=?", (proposal.id,)
        ).fetchone()
        if not schema or schema[0] != "1" or not account or not row:
            raise ValueError("Compatible account-bound proposal ledger required")
        if (backend == "mock") != account[0].startswith("mock-"):
            raise ValueError("Ledger backend does not match account")
        if Proposal.model_validate_json(row["payload"]) != proposal:
            raise ValueError("Ledger proposal differs from research proposal")
        outcome = (
            Order.model_validate_json(row["outcome"]).model_dump(mode="json")
            if row["outcome"]
            else None
        )
        approval = db.execute(
            "SELECT decision,created_at,expires_at FROM approvals WHERE proposal_id=?",
            (proposal.id,),
        ).fetchone()
        audits = db.execute(
            "SELECT seq,kind,created_at,detail FROM audit WHERE proposal_id=? ORDER BY seq DESC LIMIT 100",
            (proposal.id,),
        ).fetchall()
        high_water = max((a["seq"] for a in audits), default=0)
        # Persist only current risk/market conditions and event identifiers, not arbitrary full logs.
        risk = next(
            (json.loads(a["detail"]) for a in audits if a["kind"] == "risk"), None
        )
        record_id = episode_id + ":" + str(high_water)
        payload = {
            "id": record_id,
            "episode_id": episode_id,
            "proposal_id": proposal.id,
            "account_id": account[0],
            "backend": backend,
            "status": row["status"],
            "order": outcome,
            "approval": dict(approval) if approval else None,
            "ledger_sequence": high_water,
            "market_and_risk": risk,
            "events": [
                {"kind": a["kind"], "at": a["created_at"]} for a in reversed(audits)
            ],
        }
    repository.bind_account(account[0], backend, str(path))
    return repository.put("outcome", record_id, payload, episode=episode_id)
