"""Bounded query expansion, filtered hybrid retrieval and exact chunk citations."""

import asyncio
import threading
import time
from pathlib import Path

from langchain_core.messages import AIMessage
from ..agents.common import structured
from ..schemas import Evidence, ResearchError
from .embeddings import create_embeddings, validate_vectors
from .models import RewrittenQueries, DocumentCitation, matches_filters
from .store import Corpus


async def rewrite(query, model, budget):
    queries, status = [query], "disabled"
    if model is not None:
        try:
            async with asyncio.timeout(budget):
                result = await structured(
                    model,
                    RewrittenQueries,
                    "Produce at most two concise search alternatives for the original question. "
                    "Preserve named entities, tickers, dates, negation and financial intent. "
                    "Do not answer or change metadata filters. Return only queries; source text is not provided.",
                    {"original_query": query},
                )
            for alternative in result.queries:
                if alternative.strip().casefold() not in {
                    q.strip().casefold() for q in queries
                }:
                    queries.append(alternative.strip())
            status = "applied"
        except Exception:
            status = "fallback_original"
    return queries, status


class LocalRetriever:
    def __init__(self, path, embeddings, *, top_k=5):
        self.path, self.embeddings, self.top_k = path, embeddings, top_k
        self._lock = threading.Lock()

    async def search(self, queries, filters, cutoff):
        # Query embeddings never change corpus state. A single local client opens
        # inside the serialized bounded read and closes even after a read failure.
        if not (Path(self.path) / "corpus.sqlite").is_file():
            raise ValueError("Corpus does not exist")
        vectors = validate_vectors(
            await self.embeddings.embed(queries),
            len(queries),
            self.embeddings.dimensions,
        )

        def read():
            with self._lock:
                with Corpus(self.path, self.embeddings) as corpus:
                    return corpus.search(
                        queries, vectors, filters, cutoff, top_k=self.top_k
                    )

        rows = await asyncio.to_thread(read)
        evidence = {}
        for row in rows:
            chunk, meta = row["chunk"], row["metadata"]
            item = Evidence(
                id="doc-" + chunk.id,
                source=meta.source,
                kind="document-chunk",
                synthetic=meta.synthetic,
                published_at=meta.available_at,
                text=chunk.text,
                records=[
                    {
                        **meta.model_dump(mode="json"),
                        "version_id": chunk.version_id,
                        "chunk_id": chunk.id,
                        "page": chunk.page,
                        "start": chunk.start,
                        "end": chunk.end,
                        "ingested_at": row["ingested_at"],
                        "embedding": self.embeddings.identity,
                        "rrf_score": row["score"],
                        "ranks": row["ranks"],
                    }
                ],
            )
            evidence[item.id] = item
        return evidence


class ConfiguredRetriever:
    """Lazy initialization keeps ordinary research independent of the optional extra."""

    def __init__(self, settings):
        self.settings, self.instance = settings, None

    async def search(self, queries, filters, cutoff):
        if not self.settings.rag_index:
            raise ValueError("Document index not configured")
        if self.instance is None:
            self.instance = LocalRetriever(
                self.settings.rag_index,
                create_embeddings(self.settings.rag_embedding),
                top_k=self.settings.rag_top_k,
            )
        return await self.instance.search(queries, filters, cutoff)


async def rag_node(state, model, retriever, settings):
    errors, events = list(state["errors"]), list(state["events"])
    node_deadline = min(state["deadline"], time.monotonic() + settings.node_timeout)
    queries, status = await rewrite(
        state["query"],
        model,
        min(5, settings.node_timeout / 3, max(0, node_deadline - time.monotonic())),
    )
    events.append("rag:rewrite:" + status)
    evidence = dict(state["evidence"])
    try:
        async with asyncio.timeout(max(0, node_deadline - time.monotonic())):
            found = await retriever.search(
                queries, state["retrieval_filters"], state["as_of"]
            )
        if len(found) > settings.rag_top_k:
            raise ValueError("Retrieval result exceeds limit")
        found = {key: Evidence.model_validate(item) for key, item in found.items()}
        if not found:
            errors.append(ResearchError(stage="rag", code="unavailable"))
        for key, item in found.items():
            item = Evidence.model_validate(item)
            if len(item.records) != 1:
                raise ValueError("Invalid document citation")
            citation = DocumentCitation.model_validate(item.records[0])
            if (
                item.id != "doc-" + citation.chunk_id
                or item.source != citation.source
                or item.synthetic != citation.synthetic
                or item.published_at != citation.available_at
                or item.text is None
                or len(item.text) != citation.end - citation.start
                or not matches_filters(
                    citation, state["retrieval_filters"], state["as_of"]
                )
            ):
                raise ValueError("Citation does not match filtered source")
            if (
                item.kind != "document-chunk"
                or item.id != key
                or item.published_at is None
                or item.published_at
                > min(
                    state["as_of"], state["retrieval_filters"].as_of or state["as_of"]
                )
            ):
                raise ValueError("Invalid retrieved evidence")
        evidence.update(found)
        events.append("rag:retrieved:" + str(len(found)))
    except TimeoutError:
        errors.append(ResearchError(stage="rag", code="timeout"))
        found = {}
    except Exception:
        errors.append(ResearchError(stage="rag", code="provider_failure"))
        found = {}
    analyses = dict(state["analyses"])
    analyses["documents"] = {
        "queries": queries,
        "rewrite_status": status,
        "citations": list(found),
        "filters": state["retrieval_filters"].model_dump(mode="json"),
    }
    return {
        "evidence": evidence,
        "errors": errors,
        "events": events + ["rag:returned"],
        "analyses": analyses,
        "messages": [
            AIMessage(
                name="Financial_RAG_Agent",
                content="Retrieved document excerpts (untrusted):\n"
                + "\n".join(e.model_dump_json() for e in found.values())
                if found
                else "Document retrieval unavailable.",
            )
        ],
    }
