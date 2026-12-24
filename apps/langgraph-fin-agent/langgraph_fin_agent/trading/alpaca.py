"""Official alpaca-py adapter with a paper-only HTTP boundary and no blind retries."""

import os
from datetime import datetime, time, timezone
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests

from .broker import BrokerUnavailable
from .models import Order, Position, Proposal, Quote, Snapshot, utcnow

PAPER_URL = "https://paper-api.alpaca.markets"
DATA_URL = "https://data.alpaca.markets"


class RestrictedSession(requests.Session):
    """Prevent endpoint overrides/redirects and bound each SDK request."""

    def __init__(self, origin: str):
        super().__init__()
        self.origin = origin
        self.trust_env = False

    def request(self, method, url, **kwargs):
        parsed = urlsplit(url)
        if (
            parsed.scheme + "://" + parsed.netloc != self.origin
            or parsed.username
            or parsed.password
            or (self.origin == DATA_URL and method.upper() != "GET")
        ):
            raise BrokerUnavailable("Non-paper endpoint forbidden")
        kwargs["verify"] = True
        kwargs["allow_redirects"] = False
        kwargs["timeout"] = (5, 10)
        return super().request(method, url, **kwargs)


class AlpacaPaperBroker:
    def __init__(self, api_key: str, secret_key: str, *, paper: bool = True):
        if paper is not True or os.getenv("ALPACA_PAPER", "true").lower() != "true":
            raise ValueError("Live trading is forbidden")
        if not api_key or not secret_key:
            raise ValueError("Paper credentials required")
        from alpaca.trading.client import TradingClient
        from alpaca.data.historical import StockHistoricalDataClient

        self._trade = TradingClient(api_key=api_key, secret_key=secret_key, paper=True)
        self._data = StockHistoricalDataClient(api_key=api_key, secret_key=secret_key)
        self._trade._session.close()
        self._data._session.close()
        self._trade._session = RestrictedSession(PAPER_URL)
        self._data._session = RestrictedSession(DATA_URL)
        self._trade._retry = self._data._retry = 0
        self._assert_paper()

    def _assert_paper(self):
        if getattr(
            self._trade._base_url, "value", self._trade._base_url
        ) != PAPER_URL or not isinstance(self._trade._session, RestrictedSession):
            raise BrokerUnavailable("Paper boundary changed")
        if self._trade._session.origin != PAPER_URL:
            raise BrokerUnavailable("Paper boundary changed")
        if os.getenv("ALPACA_PAPER", "true").lower() != "true":
            raise BrokerUnavailable("Live trading is forbidden")
        self._trade._retry = 0

    @staticmethod
    def _order(raw) -> Order:
        status = raw.status.value if hasattr(raw.status, "value") else str(raw.status)
        mapping = {
            "new": "accepted",
            "accepted": "accepted",
            "pending_new": "accepted",
            "accepted_for_bidding": "accepted",
            "partially_filled": "partially_filled",
            "filled": "filled",
            "canceled": "canceled",
            "expired": "canceled",
            "rejected": "rejected",
        }
        side = raw.side.value if hasattr(raw.side, "value") else str(raw.side)
        return Order(
            id=str(raw.id),
            client_order_id=raw.client_order_id,
            symbol=raw.symbol,
            side=side.upper(),
            quantity=raw.qty,
            limit_price=raw.limit_price,
            filled_quantity=raw.filled_qty,
            filled_price=raw.filled_avg_price,
            status=mapping.get(status, "unknown"),
        )

    def lookup(self, client_id):
        from alpaca.common.exceptions import APIError

        self._assert_paper()
        try:
            return self._order(self._trade.get_order_by_client_id(client_id))
        except APIError as exc:
            if exc.status_code == 404:
                return None
            raise BrokerUnavailable("Order lookup unavailable") from None
        except Exception:
            raise BrokerUnavailable("Order lookup unavailable") from None

    def submit(self, proposal: Proposal, client_id: str) -> Order:
        from alpaca.trading.requests import LimitOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce

        self._assert_paper()
        proposal = Proposal.model_validate(proposal)
        if proposal.decision not in ("BUY", "SELL") or proposal.quantity <= 0:
            raise ValueError("Invalid paper order")
        try:
            request = LimitOrderRequest(
                symbol=proposal.symbol,
                qty=proposal.quantity,
                side=OrderSide.BUY if proposal.decision == "BUY" else OrderSide.SELL,
                time_in_force=TimeInForce.DAY,
                limit_price=float(proposal.limit_price),
                extended_hours=False,
                client_order_id=client_id,
            )
            return self._order(self._trade.submit_order(order_data=request))
        except Exception:
            raise BrokerUnavailable("Submission outcome unknown") from None

    def cancel(self, order_id):
        self._assert_paper()
        try:
            self._trade.cancel_order_by_id(order_id)
        except Exception:
            raise BrokerUnavailable("Cancellation outcome unknown") from None

    def positions(self):
        self._assert_paper()
        try:
            return tuple(
                Position(
                    symbol=p.symbol,
                    quantity=p.qty,
                    market_value=p.market_value,
                    cost_basis=p.cost_basis,
                )
                for p in self._trade.get_all_positions()
            )
        except Exception:
            raise BrokerUnavailable("Positions unavailable") from None

    def market_status(self):
        self._assert_paper()
        try:
            clock = self._trade.get_clock()
            return {
                "is_open": clock.is_open,
                "timestamp": clock.timestamp.isoformat(),
                "next_open": clock.next_open.isoformat(),
                "next_close": clock.next_close.isoformat(),
            }
        except Exception:
            raise BrokerUnavailable("Market status unavailable") from None

    def order(self, order_id):
        self._assert_paper()
        try:
            return self._order(self._trade.get_order_by_id(order_id))
        except Exception:
            raise BrokerUnavailable("Order unavailable") from None

    def account(self):
        self._assert_paper()
        try:
            raw = self._trade.get_account()
            positions = self.positions()
            equity = Decimal(raw.equity)
            exposure = sum((p.market_value for p in positions), Decimal(0))
            return {
                "account_id": str(raw.id),
                "cash": str(raw.cash),
                "buying_power": str(raw.buying_power),
                "cash_only_buying_power": str(
                    min(Decimal(raw.cash), Decimal(raw.buying_power))
                ),
                "equity": str(equity),
                "positions": [p.model_dump(mode="json") for p in positions],
                "exposure": str(exposure),
                "exposure_fraction": str(exposure / equity),
                "unrealized_pnl": str(
                    sum((p.market_value - p.cost_basis for p in positions), Decimal(0))
                ),
                "realized_pnl": None,
            }
        except Exception:
            raise BrokerUnavailable("Account unavailable") from None

    def quote(self, symbol):
        from alpaca.data.requests import StockLatestQuoteRequest
        from alpaca.data.enums import DataFeed

        try:
            raw = self._data.get_stock_latest_quote(
                StockLatestQuoteRequest(symbol_or_symbols=symbol, feed=DataFeed.IEX)
            )[symbol]
            return Quote(
                symbol=symbol,
                bid=raw.bid_price,
                ask=raw.ask_price,
                timestamp=raw.timestamp,
            )
        except Exception:
            raise BrokerUnavailable("Quote unavailable") from None

    def orders(self, *, after=None):
        from alpaca.trading.requests import GetOrdersRequest
        from alpaca.trading.enums import QueryOrderStatus

        self._assert_paper()
        try:
            rows = self._trade.get_orders(
                filter=GetOrdersRequest(
                    status=QueryOrderStatus.ALL, limit=500, after=after
                )
            )
            if len(rows) >= 500:
                raise ValueError("History page incomplete")
            return [self._order(row) for row in rows]
        except Exception:
            raise BrokerUnavailable("Order history incomplete or unavailable") from None

    def snapshot(self, symbol):
        from alpaca.trading.requests import GetOrdersRequest
        from alpaca.trading.enums import QueryOrderStatus

        self._assert_paper()
        started = utcnow()
        try:
            account = self._trade.get_account()
            positions = self._trade.get_all_positions()
            clock = self._trade.get_clock()
            asset = self._trade.get_asset(symbol)
            open_orders = self._trade.get_orders(
                filter=GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500)
            )
            if len(open_orders) >= 500:
                raise ValueError("Incomplete orders")
            day = datetime.combine(
                started.astimezone(ZoneInfo("America/New_York")).date(),
                time.min,
                tzinfo=ZoneInfo("America/New_York"),
            ).astimezone(timezone.utc)
            history = self.orders(after=day)
            asset_class = (
                asset.asset_class.value
                if hasattr(asset.asset_class, "value")
                else str(asset.asset_class)
            )
            exchange = (
                asset.exchange.value
                if hasattr(asset.exchange, "value")
                else str(asset.exchange)
            )
            if account.currency != "USD":
                raise ValueError("USD required")
            return Snapshot(
                account_id=str(account.id),
                captured_at=started,
                cash=account.cash,
                buying_power=account.buying_power,
                equity=account.equity,
                daily_pnl=Decimal(account.equity) - Decimal(account.last_equity),
                positions=tuple(
                    Position(
                        symbol=p.symbol,
                        quantity=p.qty,
                        market_value=p.market_value,
                        cost_basis=p.cost_basis,
                    )
                    for p in positions
                ),
                open_orders=tuple(self._order(o) for o in open_orders),
                daily_orders=len(history),
                market_open=clock.is_open,
                eligible_asset=asset.tradable
                and asset_class == "us_equity"
                and exchange in {"NYSE", "NASDAQ", "AMEX", "ARCA", "BATS", "NYSEARCA"},
                account_blocked=account.trading_blocked or account.account_blocked,
                quote=self.quote(symbol),
            )
        except Exception:
            raise BrokerUnavailable("Risk snapshot unavailable") from None

    def historical_bars(self, symbol, start, end):
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame
        from alpaca.data.enums import DataFeed

        try:
            return self._data.get_stock_bars(
                StockBarsRequest(
                    symbol_or_symbols=symbol,
                    start=start,
                    end=end,
                    timeframe=TimeFrame.Day,
                    feed=DataFeed.IEX,
                )
            )[symbol]
        except Exception:
            raise BrokerUnavailable("Historical data unavailable") from None

    def portfolio_history(self):
        from alpaca.trading.requests import GetPortfolioHistoryRequest

        self._assert_paper()
        try:
            return self._trade.get_portfolio_history(
                GetPortfolioHistoryRequest(period="1M", timeframe="1D")
            )
        except Exception:
            raise BrokerUnavailable("Portfolio history unavailable") from None
