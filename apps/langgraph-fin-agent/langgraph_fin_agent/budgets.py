"""Context-local worker tool-call budget; not shared across research sessions."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class ToolBudget:
    remaining: int


active_tool_budget: ContextVar[ToolBudget | None] = ContextVar(
    "tool_budget", default=None
)
