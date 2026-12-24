"""Explicit environment configuration; no import-time clients."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGENTTRADE_", extra="ignore")
    llm_provider: Literal["mock", "openai"] = "mock"
    model: str = Field(default="gpt-4o-mini", min_length=1)
    timeout_seconds: float = Field(default=20, gt=0, le=120, allow_inf_nan=False)
