"""Deterministic, fail-closed long-only equity risk checks. No model involvement."""

from datetime import datetime
from decimal import Decimal

from .models import Proposal, RiskAssessment, RiskLimits, Snapshot


def assess(
    proposal: Proposal,
    snapshot: Snapshot,
    limits: RiskLimits,
    now: datetime,
    *,
    kill_switch: bool,
    daily_orders: int,
    duplicate: bool = False,
) -> RiskAssessment:
    reasons = []
    value = proposal.limit_price * proposal.quantity
    if kill_switch:
        reasons.append("kill_switch")
    if proposal.decision == "HOLD":
        reasons.append("hold_not_executable")
    if proposal.quantity <= 0:
        reasons.append("invalid_quantity")
    if duplicate:
        reasons.append("duplicate_order")
    if now >= proposal.expires_at or proposal.created_at > now:
        reasons.append("proposal_expired_or_future")
    if proposal.symbol not in limits.allowed_symbols:
        reasons.append("symbol_not_allowed")
    if not snapshot.eligible_asset:
        reasons.append("not_tradable_us_equity")
    if snapshot.account_blocked:
        reasons.append("account_blocked")
    if not snapshot.market_open:
        reasons.append("market_closed")
    if snapshot.quote.symbol != proposal.symbol:
        reasons.append("quote_symbol_mismatch")
    age = (now - snapshot.quote.timestamp).total_seconds()
    if age < -2 or age > limits.max_quote_age:
        reasons.append("stale_or_future_quote")
    age = (now - snapshot.captured_at).total_seconds()
    if age < -2 or age > limits.max_snapshot_age:
        reasons.append("stale_or_future_account")
    if snapshot.daily_pnl <= -limits.max_daily_loss:
        reasons.append("daily_loss_limit")
    if max(daily_orders, snapshot.daily_orders) >= limits.max_daily_orders:
        reasons.append("daily_order_limit")
    if value > limits.max_order_value:
        reasons.append("order_value_limit")
    # Phase 2 serializes pending orders conservatively, including external open orders.
    if snapshot.open_orders:
        reasons.append("open_orders_present")
    reference = snapshot.quote.ask if proposal.decision == "BUY" else snapshot.quote.bid
    if abs(proposal.limit_price - reference) / reference > limits.max_price_deviation:
        reasons.append("price_deviation")
    holding = next((p for p in snapshot.positions if p.symbol == proposal.symbol), None)
    if proposal.decision == "SELL":
        if holding is None or holding.quantity < proposal.quantity:
            reasons.append("short_sale_forbidden")
    if proposal.decision == "BUY":
        if value + limits.fee_reserve > min(snapshot.cash, snapshot.buying_power):
            reasons.append("insufficient_cash_or_buying_power")
        added_exposure = (
            max(proposal.limit_price, snapshot.quote.ask) * proposal.quantity
        )
        position_value = (
            holding.market_value if holding else Decimal(0)
        ) + added_exposure
        exposure = (
            sum((p.market_value for p in snapshot.positions), Decimal(0))
            + added_exposure
        )
        if position_value > limits.max_position_value:
            reasons.append("position_value_limit")
        if position_value / snapshot.equity > limits.max_concentration:
            reasons.append("concentration_limit")
        if exposure / snapshot.equity > limits.max_exposure_fraction:
            reasons.append("exposure_limit")
        if holding is None and len(snapshot.positions) >= limits.max_positions:
            reasons.append("position_count_limit")
    return RiskAssessment(
        approved=not reasons,
        reasons=tuple(reasons) or ("all_checks_passed",),
        checked_at=now,
        estimated_value=value,
    )
