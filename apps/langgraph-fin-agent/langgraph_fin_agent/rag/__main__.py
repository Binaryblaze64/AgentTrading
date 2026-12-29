"""Explicit local corpus management and read-only search CLI."""

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from .embeddings import create_embeddings
from .ingestion import extract_with_metadata
from .models import Chunking, DocumentMetadata, Page, RetrievalFilters
from .retrieval import LocalRetriever, rewrite
from .store import Corpus


async def run(args):
    embeddings = create_embeddings(args.embedding)
    if args.command in ("ingest", "demo"):
        with Corpus(args.index, embeddings, create=True) as corpus:
            if args.command == "ingest":
                if args.metadata.stat().st_size > 100000:
                    raise ValueError("Metadata exceeds limit")
                meta = DocumentMetadata.model_validate_json(
                    args.metadata.read_text(encoding="utf-8")
                )
                pages, extracted = extract_with_metadata(args.file)
                meta = DocumentMetadata.model_validate(
                    {**meta.model_dump(), "extracted_metadata": extracted}
                )
                version = await corpus.ingest(
                    meta,
                    pages,
                    Chunking(size=args.chunk_size, overlap=args.overlap),
                )
                print(
                    json.dumps({"document_id": meta.document_id, "version_id": version})
                )
            else:
                for name, text in (
                    (
                        "liquidity",
                        "Synthetic DEMO annual report. Cash reserves support operations. Liquidity remains exposed to supplier delays.",
                    ),
                    (
                        "sales",
                        "Synthetic DEMO quarterly report. Revenue rose in this fixture; demand and profit margins remain uncertain.",
                    ),
                ):
                    meta = DocumentMetadata(
                        document_id="demo-" + name,
                        title="Synthetic DEMO " + name,
                        source="fixture://documents/" + name,
                        symbols=("DEMO",),
                        document_type="annual_report"
                        if name == "liquidity"
                        else "quarterly_report",
                        published_at="2025-12-31T00:00:00Z",
                        available_at="2025-12-31T00:00:00Z",
                        synthetic=True,
                    )
                    await corpus.ingest(meta, [Page(number=1, text=text)])
                print(
                    "Synthetic document demo ingested. No external embedding/model call."
                )
    else:
        if args.filters and args.filters.stat().st_size > 100000:
            raise ValueError("Filter file exceeds limit")
        if not args.query.strip() or len(args.query) > 6000:
            raise ValueError("Query must contain 1 to 6000 characters")
        filters = (
            RetrievalFilters.model_validate_json(
                args.filters.read_text(encoding="utf-8")
            )
            if args.filters
            else RetrievalFilters()
        )
        model = None
        if args.rewrite:
            from ..graph import create_model
            from ..config import Settings

            model = create_model(Settings(llm_provider=args.model))
        queries, status = await rewrite(args.query, model, 5)
        evidence = await LocalRetriever(
            args.index, embeddings, top_k=args.top_k
        ).search(queries, filters, datetime.now(timezone.utc))
        print(
            json.dumps(
                {
                    "queries": queries,
                    "rewrite": status,
                    "evidence": [e.model_dump(mode="json") for e in evidence.values()],
                },
                indent=2,
            )
        )


def main():
    parser = argparse.ArgumentParser(
        description="Local document ingestion and hybrid retrieval; no trading capabilities"
    )
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument(
        "--embedding",
        choices=("mock", "openai"),
        default="mock",
        help="Mock requires synthetic documents; OpenAI sends text to the configured API",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("file", type=Path)
    ingest.add_argument("--metadata", type=Path, required=True)
    ingest.add_argument("--chunk-size", type=int, default=1200)
    ingest.add_argument("--overlap", type=int, default=150)
    sub.add_parser("demo")
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--filters", type=Path)
    search.add_argument("--top-k", type=int, default=5, choices=range(1, 21))
    search.add_argument("--rewrite", action="store_true")
    search.add_argument("--model", choices=("mock", "nvidia"), default="mock")
    args = parser.parse_args()
    if args.command == "demo" and args.embedding != "mock":
        parser.error("The offline demo requires mock embeddings")
    load_dotenv()
    try:
        asyncio.run(run(args))
    except Exception:
        parser.exit(
            1,
            "Document operation failed. Check local input, metadata, optional rag extra, index lock and embedding identity.\n",
        )


if __name__ == "__main__":
    main()
