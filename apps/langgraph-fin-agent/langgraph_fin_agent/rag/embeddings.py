"""Explicit embedding identities; mock vectors are for synthetic fixtures only."""

import math
import re
from typing import Protocol


def tokens(text):
    return re.findall(r"\b\w+\b", text.lower())


def validate_vectors(vectors, count, dimensions):
    if len(vectors) != count:
        raise ValueError("Embedding count mismatch")
    for vector in vectors:
        if len(vector) != dimensions or any(
            isinstance(x, bool)
            or not isinstance(x, (int, float))
            or not math.isfinite(x)
            for x in vector
        ):
            raise ValueError("Invalid embedding vector")
    return vectors


class Embeddings(Protocol):
    identity: str
    dimensions: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class MockEmbeddings:
    """Tiny fixed concept fixture, not a trained general-purpose embedding model."""

    identity = "synthetic-finance-concepts-v1"
    dimensions = 8
    groups = (
        {"cash", "liquidity", "treasury", "reserves"},
        {"revenue", "sales", "turnover"},
        {"debt", "borrowing", "loans", "leverage"},
        {"profit", "margin", "earnings"},
        {"supply", "supplier", "inventory"},
        {"growth", "expansion", "increase"},
        {"dividend", "distribution", "payout"},
        {"litigation", "lawsuit", "legal"},
    )

    async def embed(self, texts):
        return [
            [
                float(sum(word in group for word in tokens(text)))
                for group in self.groups
            ]
            for text in texts
        ]


class OpenAIEmbeddingsProvider:
    identity = "openai:text-embedding-3-small:1536:v1"
    dimensions = 1536

    def __init__(self, timeout=20):
        from langchain_openai import OpenAIEmbeddings

        self.client = OpenAIEmbeddings(
            model="text-embedding-3-small",
            dimensions=self.dimensions,
            max_retries=0,
            request_timeout=timeout,
        )

    async def embed(self, texts):
        return validate_vectors(
            await self.client.aembed_documents(texts), len(texts), self.dimensions
        )


def create_embeddings(name):
    if name == "mock":
        return MockEmbeddings()
    if name == "openai":
        return OpenAIEmbeddingsProvider()
    raise ValueError("Unsupported embedding provider")
