"""Validated provenance, filter, chunking and query contracts."""

from typing import Literal
from pydantic import AwareDatetime, Field, model_validator
from ..trading.models import Contract, Symbol

DocumentType = Literal[
    "annual_report",
    "quarterly_report",
    "earnings_report",
    "sec_filing",
    "transcript",
    "research",
]


class DocumentMetadata(Contract):
    document_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    title: str = Field(min_length=1, max_length=500)
    source: str = Field(min_length=1, max_length=2000)
    document_type: DocumentType
    symbols: tuple[Symbol, ...] = Field(min_length=1, max_length=20)
    published_at: AwareDatetime
    available_at: AwareDatetime
    tags: tuple[str, ...] = Field(default=(), max_length=20)
    synthetic: bool = False
    extracted_metadata: dict[str, str] = Field(default_factory=dict, max_length=10)

    @model_validator(mode="after")
    def valid(self):
        if self.available_at < self.published_at:
            raise ValueError("Version cannot be available before publication")
        if any(
            len(key) > 100 or len(value) > 500
            for key, value in self.extracted_metadata.items()
        ):
            raise ValueError("Extracted metadata exceeds bounds")
        if len(set(self.symbols)) != len(self.symbols) or any(
            not t or len(t) > 100 for t in self.tags
        ):
            raise ValueError("Invalid symbols or tags")
        return self


class Chunking(Contract):
    size: int = Field(default=1200, ge=100, le=6000)
    overlap: int = Field(default=150, ge=0, le=1500)

    @model_validator(mode="after")
    def valid(self):
        if self.overlap >= self.size:
            raise ValueError("Overlap must be smaller than chunk size")
        return self


class Page(Contract):
    number: int = Field(ge=1)
    text: str = Field(max_length=1_000_000)


class Chunk(Contract):
    id: str
    document_id: str
    version_id: str
    page: int = Field(ge=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=6000)

    @model_validator(mode="after")
    def exact_span(self):
        if self.end - self.start != len(self.text):
            raise ValueError("Invalid chunk span")
        return self


class RetrievalFilters(Contract):
    symbols: tuple[Symbol, ...] = Field(default=(), max_length=20)
    document_types: tuple[DocumentType, ...] = ()
    sources: tuple[str, ...] = Field(default=(), max_length=20)
    tags: tuple[str, ...] = Field(default=(), max_length=20)
    published_after: AwareDatetime | None = None
    published_before: AwareDatetime | None = None
    as_of: AwareDatetime | None = None

    @model_validator(mode="after")
    def dates(self):
        if (
            self.published_after
            and self.published_before
            and self.published_after > self.published_before
        ):
            raise ValueError("Invalid publication range")
        if any(len(v) > 2000 or not v for v in self.sources + self.tags):
            raise ValueError("Invalid filter")
        return self


class RewrittenQueries(Contract):
    queries: tuple[str, ...] = Field(default=(), max_length=2)

    @model_validator(mode="after")
    def bounded(self):
        if any(not q.strip() or len(q) > 500 for q in self.queries):
            raise ValueError("Invalid rewritten query")
        return self


class DocumentCitation(DocumentMetadata):
    version_id: str
    chunk_id: str
    page: int = Field(ge=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    ingested_at: AwareDatetime
    embedding: str
    rrf_score: float = Field(gt=0)
    ranks: dict[str, int]


def matches_filters(meta, filters, cutoff):
    cutoff = min(cutoff, filters.as_of) if filters.as_of else cutoff
    return not (
        meta.available_at > cutoff
        or meta.published_at > cutoff
        or filters.symbols
        and not set(filters.symbols) & set(meta.symbols)
        or filters.document_types
        and meta.document_type not in filters.document_types
        or filters.sources
        and meta.source not in filters.sources
        or filters.tags
        and not set(filters.tags) <= set(meta.tags)
        or filters.published_after
        and meta.published_at < filters.published_after
        or filters.published_before
        and meta.published_at > filters.published_before
    )
