"""Persistent synthetic broker with transactional fills and idempotent client IDs."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from .broker import BrokerUnavailable
from .models import Order, Position, Proposal, Quote, Snapshot, utcnow


class MockBroker:
    def __init__(self, path, *, mode="fill", clock=utcnow):
        self.path = str(Path(path).resolve())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.mode = mode
        self.clock = clock
        self.quote_age = 0
        self.market_open = True
        with self.state() as data:
            if not data:
                data.update(
                    account_id="mock-" + str(uuid4()),
                    cash="10000",
                    baseline="10000",
                    positions={},
                    orders={},
                    order_days={},
                    price="42",
                    realized="0",
                    history=[],
                    baseline_day=self.clock()
                    .astimezone(ZoneInfo("America/New_York"))
                    .date()
                    .isoformat(),
                    last_equity="10000",
                )

    @contextmanager
    def state(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute(
                "CREATE TABLE IF NOT EXISTS mock_state(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)"
            )
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM mock_state WHERE id=1").fetchone()
            data = json.loads(row[0]) if row else {}
            yield data
            db.execute(
                "INSERT OR REPLACE INTO mock_state VALUES(1,?)", (json.dumps(data),)
            )
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def snapshot(self, symbol):
        if symbol != "DEMO":
            raise BrokerUnavailable("Mock quote unavailable")
        with self.state() as data:
            price, cash = Decimal(data["price"]), Decimal(data["cash"])
            positions = tuple(
                Position(
                    symbol=s,
                    quantity=p["qty"],
                    market_value=Decimal(p["qty"]) * price,
                    cost_basis=p["basis"],
                )
                for s, p in data["positions"].items()
                if Decimal(p["qty"]) > 0
            )
            equity = cash + sum((p.market_value for p in positions), Decimal(0))
            day = (
                self.clock().astimezone(ZoneInfo("America/New_York")).date().isoformat()
            )
            if data.get("baseline_day") != day:
                data["baseline"] = data.get("last_equity", str(equity))
                data["baseline_day"] = day
            data["last_equity"] = str(equity)
            data["history"].append(
                {"timestamp": self.clock().isoformat(), "equity": str(equity)}
            )
            data["history"] = data["history"][-1000:]
            orders = [Order.model_validate(o) for o in data["orders"].values()]
            reserved = sum(
                (
                    (o.quantity - o.filled_quantity) * o.limit_price
                    for o in orders
                    if o.side == "BUY"
                    and o.status in ("accepted", "partially_filled", "unknown")
                ),
                Decimal(0),
            )
            return Snapshot(
                account_id=data["account_id"],
                captured_at=self.clock(),
                cash=cash,
                buying_power=max(Decimal(0), cash - reserved),
                equity=equity,
                daily_pnl=equity - Decimal(data["baseline"]),
                positions=positions,
                open_orders=tuple(
                    o
                    for o in orders
                    if o.status in ("accepted", "partially_filled", "unknown")
                ),
                market_open=self.market_open,
                daily_orders=sum(d == day for d in data.get("order_days", {}).values()),
                eligible_asset=True,
                quote=Quote(
                    symbol=symbol,
                    bid=price,
                    ask=price,
                    timestamp=self.clock() - timedelta(seconds=self.quote_age),
                ),
            )

    def submit(self, proposal: Proposal, client_id: str) -> Order:
        with self.state() as data:
            if client_id in data["orders"]:
                return Order.model_validate(data["orders"][client_id])
            order = Order(
                id=str(uuid4()),
                client_order_id=client_id,
                symbol=proposal.symbol,
                side=proposal.decision,
                quantity=proposal.quantity,
                limit_price=proposal.limit_price,
                status="accepted",
            )
            data["orders"][client_id] = order.model_dump(mode="json")
            data.setdefault("order_days", {})[client_id] = (
                self.clock().astimezone(ZoneInfo("America/New_York")).date().isoformat()
            )
            if self.mode == "reject":
                order = order.model_copy(update={"status": "rejected"})
                data["orders"][client_id] = order.model_dump(mode="json")
            else:
                price = Decimal(data["price"])
                crosses = (
                    price <= proposal.limit_price
                    if order.side == "BUY"
                    else price >= proposal.limit_price
                )
                if crosses and self.mode in ("fill", "partial", "ambiguous"):
                    qty = (
                        order.quantity
                        if self.mode != "partial"
                        else max(Decimal(1), order.quantity // 2)
                    )
                    order = self._fill(data, order, qty, price)
        if self.mode == "ambiguous":
            raise BrokerUnavailable("Submission outcome unknown")
        return order

    @staticmethod
    def _fill(data, order, quantity, price):
        remaining = order.quantity - order.filled_quantity
        if (
            quantity <= 0
            or quantity > remaining
            or order.status not in ("accepted", "partially_filled")
        ):
            raise ValueError("Invalid fill")
        if (order.side == "BUY" and price > order.limit_price) or (
            order.side == "SELL" and price < order.limit_price
        ):
            raise ValueError("Fill violates limit")
        position = data["positions"].get(order.symbol, {"qty": "0", "basis": "0"})
        held, basis = Decimal(position["qty"]), Decimal(position["basis"])
        cash, cost = Decimal(data["cash"]), quantity * price
        if order.side == "BUY":
            if cost > cash:
                raise ValueError("Insufficient cash")
            cash -= cost
            held += quantity
            basis += cost
        else:
            if quantity > held:
                raise ValueError("Short selling forbidden")
            removed_basis = basis * quantity / held
            data["realized"] = str(Decimal(data["realized"]) + cost - removed_basis)
            cash += cost
            held -= quantity
            basis -= removed_basis
        previous_value = order.filled_quantity * (order.filled_price or Decimal(0))
        filled = order.filled_quantity + quantity
        order = order.model_copy(
            update={
                "filled_quantity": filled,
                "filled_price": (previous_value + cost) / filled,
                "status": "filled" if filled == order.quantity else "partially_filled",
            }
        )
        data["cash"] = str(cash)
        data["positions"][order.symbol] = {"qty": str(held), "basis": str(basis)}
        data["orders"][order.client_order_id] = order.model_dump(mode="json")
        return order

    def fill(self, client_id, quantity, price):
        with self.state() as data:
            return self._fill(
                data,
                Order.model_validate(data["orders"][client_id]),
                Decimal(quantity),
                Decimal(price),
            )

    def lookup(self, client_id):
        with self.state() as data:
            raw = data["orders"].get(client_id)
            return Order.model_validate(raw) if raw else None

    def cancel(self, order_id):
        with self.state() as data:
            for key, raw in data["orders"].items():
                order = Order.model_validate(raw)
                if order.id == order_id and order.status in (
                    "accepted",
                    "partially_filled",
                ):
                    data["orders"][key] = order.model_copy(
                        update={"status": "canceled"}
                    ).model_dump(mode="json")
                    return

    def orders(self):
        with self.state() as data:
            return [Order.model_validate(o) for o in data["orders"].values()]

    def portfolio_history(self):
        with self.state() as data:
            return data["history"]

    def account(self):
        snapshot = self.snapshot("DEMO")
        with self.state() as data:
            return {
                "account_id": snapshot.account_id,
                "cash": str(snapshot.cash),
                "equity": str(snapshot.equity),
                "buying_power": str(snapshot.buying_power),
                "realized_pnl": data["realized"],
                "unrealized_pnl": str(
                    sum(
                        (p.market_value - p.cost_basis for p in snapshot.positions),
                        Decimal(0),
                    )
                ),
            }

    def positions(self):
        return self.snapshot("DEMO").positions

    def market_status(self):
        return {
            "is_open": self.market_open,
            "timestamp": self.clock().isoformat(),
            "synthetic": True,
        }

    def quote(self, symbol):
        return self.snapshot(symbol).quote

    def order(self, order_id):
        return next((order for order in self.orders() if order.id == order_id), None)
