"""Durable human approval and single-intent paper execution state machine."""

from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from .ledger import Ledger
from .models import Order, Proposal, RiskLimits, utcnow
from .risk import assess

ACTIVE = ("submitting", "unknown", "accepted", "partially_filled")


class ExecutionService:
    """Local trusted-user service, never an agent tool or unauthenticated web endpoint."""

    def __init__(
        self,
        ledger: Ledger,
        broker,
        limits: RiskLimits,
        approvers: set[str],
        *,
        clock=utcnow,
    ):
        self.ledger, self.broker, self.limits = ledger, broker, limits
        self.approvers, self.clock = frozenset(approvers), clock

    def _authorize(self, actor):
        if actor not in self.approvers:
            raise PermissionError("Approver not authorized")

    def _bind(self, db, account_id):
        row = db.execute("SELECT value FROM metadata WHERE key='account_id'").fetchone()
        if row and row[0] != account_id:
            raise ValueError("Ledger belongs to a different account")
        db.execute(
            "INSERT OR IGNORE INTO metadata VALUES('account_id',?)", (account_id,)
        )

    def _risk(self, db, proposal, *, own_intent=False):
        snapshot = self.broker.snapshot(proposal.symbol)
        self._bind(db, snapshot.account_id)
        now = self.clock()
        day = now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
        count = db.execute(
            "SELECT COUNT(*) FROM proposals WHERE submitted_day=?", (day,)
        ).fetchone()[0]
        if own_intent:
            count -= db.execute(
                "SELECT COUNT(*) FROM proposals WHERE id=? AND submitted_day=?",
                (proposal.id, day),
            ).fetchone()[0]
        kill = (
            db.execute("SELECT value FROM metadata WHERE key='kill_switch'").fetchone()[
                0
            ]
            == "true"
        )
        assessment = assess(
            proposal, snapshot, self.limits, now, kill_switch=kill, daily_orders=count
        )
        self.ledger.audit(
            db,
            proposal.id,
            "risk",
            {
                "assessment": assessment.model_dump(mode="json"),
                "snapshot": snapshot.model_dump(mode="json"),
                "limits": self.limits.model_dump(mode="json"),
            },
        )
        return assessment, day

    def propose(self, proposal: Proposal):
        proposal = Proposal.model_validate(proposal)
        with self.ledger.transaction() as db:
            db.execute(
                "INSERT INTO proposals(id,payload,status,client_id) VALUES(?,?,?,?)",
                (
                    proposal.id,
                    proposal.model_dump_json(),
                    "pending",
                    "at-" + str(uuid4()),
                ),
            )
            try:
                assessment, _ = self._risk(db, proposal)
                if not assessment.approved:
                    db.execute(
                        "UPDATE proposals SET status='risk_rejected' WHERE id=?",
                        (proposal.id,),
                    )
            except Exception:
                db.execute(
                    "UPDATE proposals SET status='risk_rejected' WHERE id=?",
                    (proposal.id,),
                )
                self.ledger.audit(
                    db,
                    proposal.id,
                    "risk_unavailable",
                    {"reason": "account_or_market_data_unavailable"},
                )
            self.ledger.audit(
                db, proposal.id, "proposal_created", {"version": proposal.version}
            )
        return self.ledger.get(proposal.id)

    def decide(self, proposal_id, actor: str, *, approve: bool):
        self._authorize(actor)
        with self.ledger.transaction() as db:
            row = db.execute(
                "SELECT * FROM proposals WHERE id=?", (proposal_id,)
            ).fetchone()
            if row is None:
                raise KeyError("Unknown proposal")
            if row["status"] != "pending":
                raise ValueError("Proposal is not pending")
            proposal = Proposal.model_validate_json(row["payload"])
            now = self.clock()
            expires = min(
                proposal.expires_at,
                now + timedelta(seconds=self.limits.approval_seconds),
            )
            decision = "approved" if approve else "human_rejected"
            if expires <= now:
                decision = "expired"
            db.execute(
                "INSERT INTO approvals VALUES(?,?,?,?,?,?)",
                (
                    proposal_id,
                    row["payload"],
                    actor,
                    decision,
                    now.isoformat(),
                    expires.isoformat(),
                ),
            )
            db.execute(
                "UPDATE proposals SET status=? WHERE id=?", (decision, proposal_id)
            )
            self.ledger.audit(
                db,
                proposal_id,
                "human_decision",
                {"actor": actor, "decision": decision},
            )
        return self.ledger.get(proposal_id)

    def execute(self, proposal_id, actor: str):
        self._authorize(actor)
        with self.ledger.transaction() as db:
            row = db.execute(
                "SELECT * FROM proposals WHERE id=?", (proposal_id,)
            ).fetchone()
            if row is None:
                raise KeyError("Unknown proposal")
            if row["status"] != "approved":
                return dict(row)  # No retry of any submitted intent.
            approval = db.execute(
                "SELECT * FROM approvals WHERE proposal_id=?", (proposal_id,)
            ).fetchone()
            if (
                not approval
                or approval["decision"] != "approved"
                or approval["payload"] != row["payload"]
                or approval["actor"] not in self.approvers
            ):
                raise PermissionError("Valid persisted approval required")
            if datetime.fromisoformat(approval["expires_at"]) <= self.clock():
                db.execute(
                    "UPDATE proposals SET status='expired' WHERE id=?", (proposal_id,)
                )
                self.ledger.audit(db, proposal_id, "approval_expired", {})
                return {**dict(row), "status": "expired"}
            pending = db.execute(
                "SELECT id FROM proposals WHERE status IN ('submitting','unknown','accepted','partially_filled')"
            ).fetchone()
            if pending:
                self.ledger.audit(
                    db, proposal_id, "execution_blocked", {"reason": "unresolved_order"}
                )
                return dict(row)
            proposal = Proposal.model_validate_json(row["payload"])
            try:
                risk, day = self._risk(db, proposal)
                approved = risk.approved
            except Exception:
                approved = False
                self.ledger.audit(
                    db,
                    proposal_id,
                    "risk_unavailable",
                    {"reason": "account_or_market_data_unavailable"},
                )
            if not approved:
                db.execute(
                    "UPDATE proposals SET status='risk_rejected' WHERE id=?",
                    (proposal_id,),
                )
                return {**dict(row), "status": "risk_rejected"}
            db.execute(
                "UPDATE proposals SET status='submitting',submitted_day=? WHERE id=?",
                (day, proposal_id),
            )
            self.ledger.audit(
                db,
                proposal_id,
                "intent_persisted",
                {"client_order_id": row["client_id"]},
            )
        # Commit precedes the side effect. Other processes now see an unresolved intent.
        try:
            existing = self.broker.lookup(row["client_id"])
            if existing is not None:
                self._record(proposal_id, existing)
            else:
                # Serialize the final gate and side effect with kill-switch/approval writers.
                # The previously committed intent remains recoverable if this process crashes.
                with self.ledger.transaction() as db:
                    current = db.execute(
                        "SELECT * FROM proposals WHERE id=?", (proposal_id,)
                    ).fetchone()
                    if current["status"] != "submitting":
                        return dict(current)
                    approval = db.execute(
                        "SELECT * FROM approvals WHERE proposal_id=?", (proposal_id,)
                    ).fetchone()
                    risk, _ = self._risk(db, proposal, own_intent=True)
                    if datetime.fromisoformat(approval["expires_at"]) <= self.clock():
                        db.execute(
                            "UPDATE proposals SET status='expired' WHERE id=?",
                            (proposal_id,),
                        )
                        self.ledger.audit(
                            db, proposal_id, "approval_expired_before_submit", {}
                        )
                        return {**dict(current), "status": "expired"}
                    if not risk.approved:
                        db.execute(
                            "UPDATE proposals SET status='risk_rejected' WHERE id=?",
                            (proposal_id,),
                        )
                        return {**dict(current), "status": "risk_rejected"}
                    order = self.broker.submit(proposal, row["client_id"])
                self._record(proposal_id, order)
        except Exception:
            self._unknown(proposal_id)
        return self.ledger.get(proposal_id)

    def _record(self, proposal_id, order):
        order = Order.model_validate(order)
        with self.ledger.transaction() as db:
            row = db.execute(
                "SELECT * FROM proposals WHERE id=?", (proposal_id,)
            ).fetchone()
            proposal = Proposal.model_validate_json(row["payload"])
            if (
                order.client_order_id != row["client_id"]
                or order.symbol != proposal.symbol
                or order.side != proposal.decision
                or order.quantity != proposal.quantity
                or order.limit_price != proposal.limit_price
            ):
                raise ValueError("Broker order does not match approved intent")
            # A stale reconciliation must never roll a terminal/further-filled state backwards.
            if row["outcome"]:
                previous = Order.model_validate_json(row["outcome"])
                if (
                    previous.status in ("filled", "canceled", "rejected")
                    or order.filled_quantity < previous.filled_quantity
                ):
                    return
            db.execute(
                "UPDATE proposals SET status=?,outcome=? WHERE id=?",
                (order.status, order.model_dump_json(), proposal_id),
            )
            self.ledger.audit(
                db, proposal_id, "broker_reconciled", order.model_dump(mode="json")
            )

    def _unknown(self, proposal_id):
        with self.ledger.transaction() as db:
            db.execute(
                "UPDATE proposals SET status='unknown' WHERE id=? AND status IN ('submitting','accepted','partially_filled','unknown')",
                (proposal_id,),
            )
            self.ledger.audit(
                db,
                proposal_id,
                "broker_uncertain",
                {"reason": "reconciliation_required"},
            )

    def reconcile(self, proposal_id):
        row = self.ledger.get(proposal_id)
        if row["status"] not in ACTIVE:
            return row
        try:
            order = self.broker.lookup(row["client_id"])
            if order is None:
                self._unknown(
                    proposal_id
                )  # Absence is not proof an ambiguous request failed.
            else:
                self._record(proposal_id, order)
        except Exception:
            self._unknown(proposal_id)
        return self.ledger.get(proposal_id)

    def cancel(self, proposal_id, actor):
        self._authorize(actor)
        row = self.reconcile(proposal_id)
        if row["status"] not in ("accepted", "partially_filled") or not row["outcome"]:
            return row
        try:
            self.broker.cancel(Order.model_validate_json(row["outcome"]).id)
        except Exception:
            self._unknown(proposal_id)
        return self.reconcile(proposal_id)

    def set_kill_switch(self, enabled: bool, actor):
        self._authorize(actor)
        with self.ledger.transaction() as db:
            db.execute(
                "UPDATE metadata SET value=? WHERE key='kill_switch'",
                ("true" if enabled else "false",),
            )
            self.ledger.audit(
                db, None, "kill_switch", {"enabled": enabled, "actor": actor}
            )
