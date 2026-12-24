"""Narrow broker interface consumed only by the execution service."""

from typing import Protocol

from .models import Order, Proposal, Snapshot


class BrokerUnavailable(Exception):
    """Safe error without provider response bodies or credentials."""


class Broker(Protocol):
    def snapshot(self, symbol: str) -> Snapshot: ...
    def submit(self, proposal: Proposal, client_id: str) -> Order: ...
    def lookup(self, client_id: str) -> Order | None: ...
    def cancel(self, order_id: str) -> None: ...
