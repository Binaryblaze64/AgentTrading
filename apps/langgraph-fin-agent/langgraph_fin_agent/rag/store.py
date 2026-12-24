"""SQLite is authoritative; Qdrant indexes only canonical, filter-eligible IDs."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .embeddings import validate_vectors
from .ingestion import chunk_pages
from .models import Chunk, Chunking, DocumentMetadata, RetrievalFilters, matches_filters
from .ranking import bm25, rrf


class Corpus:
    def __init__(self, path, embeddings, *, create=False):
        from qdrant_client import QdrantClient, models

        self.path, self.embeddings = Path(path), embeddings
        self.db = self.vectors = None
        if not create and not (self.path / "corpus.sqlite").is_file():
            raise ValueError("Corpus does not exist; ingest documents explicitly")
        self.path.mkdir(parents=True, exist_ok=True)
        try:
            self.db = sqlite3.connect(self.path / "corpus.sqlite", timeout=10)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA synchronous=FULL")
            if create:
                self.db.executescript("""
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY, document_id TEXT NOT NULL,
                  available REAL NOT NULL, metadata TEXT NOT NULL, pages TEXT NOT NULL, chunking TEXT NOT NULL,
                  ingested_at TEXT NOT NULL, UNIQUE(document_id, available));
                CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, version_id TEXT NOT NULL REFERENCES versions(id), payload TEXT NOT NULL);
                """)
                with self.db:
                    self.db.execute(
                        "INSERT OR IGNORE INTO settings VALUES('schema','1')"
                    )
                    self.db.execute(
                        "INSERT OR IGNORE INTO settings VALUES('embedding',?)",
                        (embeddings.identity,),
                    )
                    self.db.execute(
                        "INSERT OR IGNORE INTO settings VALUES('dimensions',?)",
                        (str(embeddings.dimensions),),
                    )
            settings = dict(
                self.db.execute("SELECT key,value FROM settings").fetchall()
            )
            if settings != {
                "schema": "1",
                "embedding": embeddings.identity,
                "dimensions": str(embeddings.dimensions),
            }:
                raise ValueError(
                    "Schema/embedding mismatch; use a separate index and reingest"
                )
            self.vectors = QdrantClient(path=str(self.path / "vectors"))
            if not self.vectors.collection_exists("chunks"):
                if (
                    not create
                    or self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
                ):
                    raise ValueError("Vector index missing; reingest in a new corpus")
                self.vectors.create_collection(
                    "chunks",
                    vectors_config=models.VectorParams(
                        size=embeddings.dimensions, distance=models.Distance.COSINE
                    ),
                )
            config = self.vectors.get_collection("chunks").config.params.vectors
            if (
                config.size != embeddings.dimensions
                or config.distance != models.Distance.COSINE
            ):
                raise ValueError("Vector collection configuration mismatch")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.vectors is not None:
            self.vectors.close()
            self.vectors = None
        if self.db is not None:
            self.db.close()
            self.db = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    async def ingest(self, metadata, pages, chunking=None):
        from qdrant_client import models

        metadata = DocumentMetadata.model_validate(metadata)
        chunking = Chunking.model_validate(chunking or Chunking())
        if self.embeddings.identity.startswith("synthetic-") and not metadata.synthetic:
            raise ValueError("Mock embeddings require explicitly synthetic documents")
        if (
            len(pages) > 100
            or sum(len(p.text) for p in pages) > 1_000_000
            or len({p.number for p in pages}) != len(pages)
        ):
            raise ValueError("Invalid page count or size")
        pages_json = json.dumps([p.model_dump() for p in pages], sort_keys=True)
        meta_json, chunk_json = metadata.model_dump_json(), chunking.model_dump_json()
        existing = self.db.execute(
            "SELECT * FROM versions WHERE document_id=? AND available=?",
            (metadata.document_id, metadata.available_at.timestamp()),
        ).fetchone()
        if existing:
            if (existing["metadata"], existing["pages"], existing["chunking"]) != (
                meta_json,
                pages_json,
                chunk_json,
            ):
                raise ValueError(
                    "Conflicting immutable version; supply its actual later availability timestamp"
                )
            return existing["id"]
        version_id = str(uuid4())
        chunks = chunk_pages(pages, metadata.document_id, version_id, chunking)
        vectors = []
        for start in range(0, len(chunks), 32):
            batch = chunks[start : start + 32]
            vectors.extend(
                validate_vectors(
                    await self.embeddings.embed([c.text for c in batch]),
                    len(batch),
                    self.embeddings.dimensions,
                )
            )
        try:
            self.db.execute("BEGIN IMMEDIATE")
            if (
                self.db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] >= 1000
                or self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
                + len(chunks)
                > 10000
            ):
                raise ValueError("Local corpus capacity exceeded")
            self.db.execute(
                "INSERT INTO versions VALUES(?,?,?,?,?,?,?)",
                (
                    version_id,
                    metadata.document_id,
                    metadata.available_at.timestamp(),
                    meta_json,
                    pages_json,
                    chunk_json,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            self.db.executemany(
                "INSERT INTO chunks VALUES(?,?,?)",
                [(c.id, version_id, c.model_dump_json()) for c in chunks],
            )
            # Publish vectors before the canonical transaction commits. Interrupted
            # upserts may leave orphans, but every query filters by committed IDs.
            self.vectors.upsert(
                "chunks",
                points=[
                    models.PointStruct(id=c.id, vector=v)
                    for c, v in zip(chunks, vectors)
                ],
                wait=True,
            )
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        return version_id

    def eligible(self, filters, cutoff):
        filters = RetrievalFilters.model_validate(filters)
        cutoff = min(cutoff, filters.as_of) if filters.as_of else cutoff
        latest = {}
        for row in self.db.execute("SELECT * FROM versions ORDER BY available,id"):
            meta = DocumentMetadata.model_validate_json(row["metadata"])
            if meta.available_at <= cutoff and meta.published_at <= cutoff:
                latest[meta.document_id] = (row, meta)
        # Choose the visible version FIRST, then filter it: never resurrect an old
        # version just because it matches a tag that its visible replacement lacks.
        eligible = {}
        for row, meta in latest.values():
            if not matches_filters(meta, filters, cutoff):
                continue
            for chunk_row in self.db.execute(
                "SELECT payload FROM chunks WHERE version_id=?", (row["id"],)
            ):
                chunk = Chunk.model_validate_json(chunk_row[0])
                eligible[chunk.id] = (chunk, meta, row["ingested_at"])
        if len(eligible) > 5000:
            raise ValueError(
                "Narrow filters: local search supports at most 5000 eligible chunks"
            )
        return eligible

    def search(
        self,
        queries,
        query_vectors,
        filters,
        cutoff,
        *,
        top_k=5,
        candidates=20,
        rrf_k=60,
        min_dense_score=0.25,
    ):
        from qdrant_client import models

        if (
            not 1 <= len(queries) <= 3
            or not 1 <= top_k <= 20
            or not top_k <= candidates <= 100
            or rrf_k < 1
            or any(not q.strip() or len(q) > 6000 for q in queries)
            or not 0 <= min_dense_score <= 1
        ):
            raise ValueError("Invalid retrieval bounds")
        validate_vectors(query_vectors, len(queries), self.embeddings.dimensions)
        eligible = self.eligible(filters, cutoff)
        if not eligible:
            return []
        stored = self.vectors.retrieve(
            "chunks", ids=list(eligible), with_payload=False, with_vectors=False
        )
        if {str(point.id) for point in stored} != set(eligible):
            raise ValueError("Incomplete vector index; reingest in a new corpus")
        rankings = {}
        for i, (query, vector) in enumerate(zip(queries, query_vectors)):
            rankings[f"{i}:sparse"] = bm25(
                query, [row[0] for row in eligible.values()], candidates
            )
            dense = self.vectors.query_points(
                "chunks",
                query=vector,
                query_filter=models.Filter(
                    must=[models.HasIdCondition(has_id=list(eligible))]
                ),
                limit=candidates,
                score_threshold=min_dense_score,
                with_payload=False,
            ).points
            rankings[f"{i}:dense"] = [
                (str(point.id), point.score)
                for point in dense
                if str(point.id) in eligible and point.score > 0
            ]
        return [
            {
                "chunk": eligible[key][0],
                "metadata": eligible[key][1],
                "ingested_at": eligible[key][2],
                "score": score,
                "ranks": ranks,
            }
            for key, score, ranks in rrf(rankings, rrf_k)[:top_k]
        ]
