"""HTTP inputs and operator-owned deployment configuration."""

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field, SecretStr, model_validator

from ..config import Settings
from ..memory.models import MemoryScope
from ..rag.models import Chunking, DocumentMetadata, RetrievalFilters
from ..trading.models import Contract, Symbol


class Principal(Contract):
    model_config = ConfigDict(hide_input_in_errors=True)
    actor: str = Field(min_length=1, max_length=100, pattern=r"^[\w@. -]+$")
    role: Literal["viewer", "researcher", "operator"]
    token: SecretStr

    @model_validator(mode="after")
    def strong_token(self):
        if len(self.token.get_secret_value()) < 32:
            raise ValueError("API tokens require at least 32 characters")
        return self


class WebSettings(Contract):
    model_config = ConfigDict(hide_input_in_errors=True)
    directory: Path = Path("data/web")
    account: str = "demo"
    backend: Literal["mock", "alpaca-paper"] = "mock"
    principals: tuple[Principal, ...] = Field(min_length=1, max_length=32)
    requests_per_minute: int = Field(default=120, ge=1, le=10000)
    max_pending: int = Field(default=8, ge=1, le=100)
    research: Settings = Settings(
        llm_provider="mock", financial_provider="mock", rag_embedding="mock"
    )

    @model_validator(mode="after")
    def valid(self):
        MemoryScope(owner="server", account=self.account)
        if len({p.actor for p in self.principals}) != len(self.principals):
            raise ValueError("Use one credential per actor")
        if len({p.token.get_secret_value() for p in self.principals}) != len(
            self.principals
        ):
            raise ValueError("Credentials must be unique")
        return self

    @classmethod
    def from_env(cls):
        principals = os.getenv("AGENTTRADE_WEB_PRINCIPALS", "")
        if not principals.strip():
            raise ValueError("AGENTTRADE_WEB_PRINCIPALS is required")
        return cls(
            directory=Path(os.getenv("AGENTTRADE_WEB_DIRECTORY", "data/web")),
            account=os.getenv("AGENTTRADE_WEB_ACCOUNT", "demo"),
            backend=os.getenv("AGENTTRADE_WEB_BACKEND", "mock"),
            principals=json.loads(principals),
            research=Settings.from_env(),
        )


class ResearchRequest(Contract):
    query: str = Field(min_length=1, max_length=6000)
    symbol: Symbol | None = None
    session: str | None = Field(
        default=None, min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$"
    )
    retrieval_filters: RetrievalFilters = RetrievalFilters()
    memory_episode: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def nonblank(self):
        if not self.query.strip():
            raise ValueError("Query cannot be blank")
        return self


class Confirmation(Contract):
    confirm: Literal[True]


class StageRequest(Contract):
    run_id: str = Field(min_length=1, max_length=128)


class IngestRequest(Contract):
    metadata: DocumentMetadata
    text: str = Field(min_length=1, max_length=100000)
    chunking: Chunking = Chunking()


class KillSwitch(Confirmation):
    enabled: bool


class DocumentSearch(Contract):
    query: str = Field(min_length=1, max_length=6000)
    filters: RetrievalFilters = RetrievalFilters()
