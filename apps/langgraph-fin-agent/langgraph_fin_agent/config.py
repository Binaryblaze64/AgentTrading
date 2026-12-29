"""Explicit, validated configuration adapted from the Phase 1 foundation."""

import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    llm_provider: Literal["nvidia", "mock"] = "nvidia"
    model: Literal["nvidia/nemotron-3.5-super-vl-120b-a12b"] = (
        "nvidia/nemotron-3.5-super-vl-120b-a12b"
    )
    financial_provider: Literal["fmp", "mock"] = "fmp"
    run_timeout: float = Field(default=90, gt=0, le=300)
    node_timeout: float = Field(default=30, gt=0, le=120)
    request_timeout: float = Field(default=10, gt=0, le=30)
    max_routes: int = Field(default=6, ge=1, le=20)
    worker_steps: int = Field(default=8, ge=2, le=30)
    max_tool_calls: int = Field(default=8, ge=1, le=50)
    max_attempts: int = Field(default=3, ge=1, le=5)
    max_bytes: int = Field(default=1_000_000, ge=100, le=5_000_000)
    max_redirects: int = Field(default=3, ge=0, le=5)
    max_revisions: int = Field(default=2, ge=0, le=5)
    max_bar_age: int = Field(default=345600, ge=1, le=604800)
    max_news_age: int = Field(default=172800, ge=1, le=604800)
    max_research_age: int = Field(default=3600, ge=1, le=86400)
    rag_index: str | None = None
    rag_embedding: Literal["mock", "openai"] = "mock"
    rag_top_k: int = Field(default=5, ge=1, le=20)
    memory_recall_limit: int = Field(default=3, ge=1, le=5)
    reflection_attempts: int = Field(default=2, ge=1, le=3)

    @classmethod
    def from_env(cls):
        """Read only explicit application keys; no environment mutation on import."""
        return cls.model_validate(
            {
                name: os.environ[f"AGENTTRADE_{name.upper()}"]
                for name in cls.model_fields
                if f"AGENTTRADE_{name.upper()}" in os.environ
            }
        )
