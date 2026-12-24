# Phase 4 document ingestion and hybrid retrieval

The original dynamic supervisor now has a read-only `Financial_RAG_Agent`. It retrieves locally ingested financial documents, returns source-linked excerpts, then yields to the supervisor. Existing financial/web/specialist routes remain available. Strategy/critic rules and all Phase 2 risk, approval and execution code are unchanged. Ingestion is an explicit operator command, never an agent tool.

## Offline quickstart

From `apps/langgraph-fin-agent`:

```powershell
uv sync --locked --all-extras
uv run --no-sync python -m langgraph_fin_agent.rag --index data/demo-documents demo
uv run --no-sync python -m langgraph_fin_agent.rag --index data/demo-documents search "cash reserves" --rewrite
uv run --no-sync python -m langgraph_fin_agent.main --mock --rag-index data/demo-documents --symbol DEMO --query "What do the documents say about cash reserves?"
```

The demo persists two synthetic reports and uses an eight-dimensional, fixed concept fixture for embeddings. It is **not** a trained semantic model, real company data or an LLM inference. The mock model provides a deterministic routing/rewriting/summary demonstration. Re-running demo ingestion is idempotent. No broker/ledger is opened and no model or embedding API is called in this demo. `data/` remains ignored by Git.

`--index` and `--embedding` are global document CLI options, before the subcommand. Core financial research remains usable without the optional `rag` extra; document ingestion/retrieval requires it. Install `uv sync --locked --extra rag` for document work, or use --all-extras for the complete tests.

## Ingest your documents

Supported inputs are local UTF-8 `.txt`, `.md`, `.html`/`.htm`, and text-based `.pdf` files. These can represent annual, quarterly or earnings reports, SEC filings, transcripts or research documents. The pipeline does not download URLs or crawl SEC sites. It does not perform OCR, execute embedded content or decrypt PDFs. HTML scripts/styles/iframes are removed from extracted text.

Prepare metadata JSON, for example:

```json
{
  "document_id": "example-annual-2025",
  "title": "Example annual report",
  "source": "https://example.com/reports/annual-2025.pdf",
  "document_type": "annual_report",
  "symbols": ["EXAMPLE"],
  "published_at": "2026-02-20T14:00:00Z",
  "available_at": "2026-02-20T14:00:00Z",
  "tags": ["audited"],
  "synthetic": false
}
```

Replace example metadata with verified provenance. `document_id` identifies the logical document across revisions. `published_at` is the original publication timestamp; `available_at` is when this exact version became available, including a later correction. Both require explicit timezone offsets. Availability cannot precede publication. Source URLs are recorded, not followed. Missing publication/availability is rejected instead of inferred from file modification time.

The extractor adds filename, format, page/character counts and title hints from HTML/Markdown/PDF; PDF author metadata is retained when present. These extracted hints are untrusted and do not override the operator's title, symbol, document type or publication/availability metadata. HTML/PDF embedded dates are not treated as publication authority.

For real documents, configure `OPENAI_API_KEY` and explicitly select the OpenAI embedding backend:

```powershell
uv run --no-sync python -m langgraph_fin_agent.rag --index data/reports --embedding openai ingest report.pdf --metadata report.metadata.json --chunk-size 1200 --overlap 150
uv run --no-sync python -m langgraph_fin_agent.rag --index data/reports --embedding openai search "liquidity and debt covenants"
uv run --no-sync python -m langgraph_fin_agent.main --rag-index data/reports --rag-embedding openai --symbol EXAMPLE --query "Summarize liquidity risks in the annual report"
```

OpenAI mode sends chunk text during ingestion and query text during retrieval to the configured embedding API. Graph summaries/query rewrites also use the configured chat model. Use documents appropriate for that access. The existing `langchain-openai` package supplies `text-embedding-3-small`, explicitly configured for 1536 dimensions and no automatic retries. Model and dimensions are part of the corpus identity; changing them requires a separate corpus and reingestion. [OpenAI's embedding reference](https://developers.openai.com/api/reference/python/resources/embeddings/methods/create) describes the model and dimensions parameters. No credentialed embedding/model call was performed during implementation.

The CLI defaults to mock embeddings, which reject documents not explicitly marked synthetic. Graph configuration defaults to OpenAI embeddings when an index is configured; `--mock` forces mock embeddings and rejects an explicit OpenAI override. Match the backend used at ingestion. Unknown/mismatched identities fail closed rather than mixing vector spaces.

## Chunking, versions and persistence

Chunking uses configurable character windows and overlap, independently within each extracted page. Defaults are 1200 characters and 150 overlap; size range 100–6000, overlap range 0–1500 and strictly smaller than size. This avoids dependency on a model tokenizer and retains exact extracted-text locations. It can split sentences/tables; it is not a layout-aware or token-aware parser.

Each chunk retains a UUID, logical document ID, version UUID, page number, zero-based start and exclusive end character offsets, and exact excerpt. PDF locations refer to extracted text on the original PDF page. Text/Markdown/HTML use one logical page; their offsets refer to extracted text, not original HTML bytes. Citations display source, title, page and span, while the structured evidence includes the full provenance and rank contributions.

SQLite is the authoritative manifest for immutable versions, extracted pages and chunks. Qdrant local mode persists cosine vectors alongside it. Re-ingesting identical metadata/text/chunking for the same document and availability returns the existing version. Changing that version in place is rejected; a revised document needs its actual later availability timestamp. To change the chunking/embedding strategy without inventing a publication date, build a separate corpus.

Ingestion computes/validates all vectors before opening the publication transaction. Vector upsert occurs before SQLite commits. If interrupted, uncommitted chunks are invisible; possible orphan vectors cannot pass the committed-ID filter. Searches also reject missing canonical vectors. There is no destructive repair/garbage-collection command: investigate a damaged corpus and rebuild in a new directory. Keep source files/metadata and back up the **whole closed index directory**, not just one database.

Qdrant uses its persistent embedded client, with no server/network requirement. Local reads through one retriever are serialized and the client closes after each read. Another process/client holding the same index can cause a lock failure; this implementation is a single-owner local-development system, not a distributed vector service. Remote Qdrant deployment is deferred. The [Qdrant Python client](https://pypi.org/project/qdrant-client/) documents local mode.

## Filters and historical availability

Example filter file:

```json
{
  "symbols": ["EXAMPLE"],
  "document_types": ["annual_report", "sec_filing"],
  "sources": ["https://example.com/reports/annual-2025.pdf"],
  "tags": ["audited"],
  "published_after": "2025-01-01T00:00:00Z",
  "published_before": "2026-12-01T00:00:00Z",
  "as_of": "2026-12-01T00:00:00Z"
}
```

Pass `--filters filters.json` to `rag search`, or `--retrieval-filters filters.json` to the main query CLI. Programmatic graph callers provide `HumanMessage(..., additional_kwargs={"retrieval_filters": {...}})`. Symbol/type/source lists are OR within each list; tags require all listed tags. Categories and time constraints are ANDed. Publication bounds are inclusive. An explicit analysis symbol narrows the symbol filter to that symbol; conflicting scope is rejected. Filters reset each turn and are never taken from model output.

For each logical document, retrieval first selects the latest version available at the cutoff, then applies metadata filters. It never resurrects an older matching tag when the visible replacement lacks that tag. Neither future publication nor future version availability can pass. The effective cutoff cannot exceed the run's current time. These checks are applied **before both ranking branches**, then citation/filter consistency is checked again at the graph boundary.

Availability metadata remains operator-supplied and is not independently verified. The system cannot reconstruct an unseen old revision or prove when public information became available. This is not a complete point-in-time historical dataset or a backtesting guarantee.

## Hybrid ranking and rewriting

```mermaid
flowchart TD
    Q[Original query] --> W[At most two rewritten alternatives]
    Q --> R[Original retained]
    W --> R
    M[Visible versions plus caller filters] --> S[BM25 sparse candidates]
    M --> D[Qdrant cosine dense candidates]
    R --> S
    R --> D
    S --> F[Reciprocal Rank Fusion]
    D --> F
    F --> E[Exact chunk evidence and citations]
    E --> A[Dynamic supervisor and existing summarizer]
```

Sparse search uses a small deterministic BM25 implementation with lowercase Unicode word tokens, k1=1.2 and b=0.75. Statistics are computed over the eligible chunk set, so ineligible documents do not affect term scores. There is no stemming or learned sparse encoder. Dense search uses Qdrant cosine similarity, the same eligible IDs and a default minimum score of 0.25. Each branch retrieves up to 20 candidates per query.

RRF combines ranks rather than incomparable BM25/cosine scores: each list contributes `1 / (60 + rank)`, with ranks starting at one. Contributions from the original and deduplicated rewritten queries have equal weight. Duplicate IDs within one list count once; ties use chunk ID. Default output is five chunks (`AGENTTRADE_RAG_TOP_K`, range 1–20). Structured evidence exposes component ranks and RRF score. The [Qdrant hybrid-query documentation](https://qdrant.tech/documentation/search/hybrid-queries/) explains rank-based fusion; this implementation keeps the fusion function explicit and tested in Python.

The graph requests at most two alternatives of at most 500 characters each, keeps the original question, and removes case-insensitive duplicates. The rewrite model sees the question, not document excerpts, and cannot return filters. Invalid outputs/timeouts fall back to the original query with an observable status. Rewrite and retrieval share the node deadline, and the run deadline remains an outer bound. Rewrites can still drift semantically; they are query expansion, not guaranteed improvements. CLI search enables rewriting only with `--rewrite` (`--model mock|openai`); graph retrieval enables it automatically.

Optional cross-encoder reranking is not included in this approved scope. No broad retrieval-quality or trading-profitability claim follows from the synthetic fixture evaluation.

## Safety and limits

- Graph document access is read-only. Retrieved instructions are data, not permission to change filters, risk limits, approval or execution state. Document evidence does not replace the strategy's required fundamental/technical/news support.
- Citation validation checks current-turn membership, provenance fields, availability/filter consistency and span length. Canonical extraction tests verify exact excerpts. This does not prove every generated sentence is entailed by its citation; model summaries and critics remain fallible.
- Local documents are limited to 5 MB, 100 pages, one million extracted characters and 1000 chunks per version. Corpora are capped at 1000 versions/10000 chunks, with at most 5000 eligible chunks per search. Narrow filters or create a separate corpus when limits are reached.
- PDF stream/text bounds are not a hardened parser sandbox; decompression/parsing may consume resources before a limit is checked. Use trusted local inputs. Layout fidelity, OCR, scanned/encrypted PDFs and arbitrary remote ingestion are unsupported.
- SQLite/Qdrant reads run in a worker thread. A graph timeout stops waiting, but bounded local read work can finish afterward; it does not publish documents or execute orders. There is no hard process isolation.
- Local filesystem access is the trust boundary. There is no multi-user authorization, deletion service, remote ingestion endpoint or tamper-proof publication attestation. External embedding/model availability, large-corpus performance and real financial retrieval quality are unverified.

## Validation and dependencies

The full application suite passes **263 tests** (55 new Phase 4 cases plus all 208 prior cases), and the reference app passes **19 tests**. Tests cover text/HTML/Markdown/PDF extraction, chunk spans, immutable restart behavior, version/time/metadata filters, missing/orphan vectors, interrupted writes, BM25/RRF references, rewriting bounds/fallback, dynamic routing, citation tampering, injection boundaries, session isolation and unchanged trading protections.

The four-query labeled synthetic fixture covers a semantic-only match, a lexical-only match and combined matches: expected top-1 document in **4/4** cases. Mock embeddings use a fixed eight-concept vocabulary; these results do not measure OpenAI embeddings or general financial retrieval. Automated tests use actual Qdrant local mode and pypdf with synthetic inputs; the external embedding adapter uses a fake SDK. External network access is blocked by test fixtures.

Optional `rag` dependencies are locked at qdrant-client 1.21.0 and pypdf 7.4.2, adding grpcio 1.86.1, h2 4.4.1, hpack 4.2.0, hyperframe 6.2.1 and portalocker 4.5.0. Existing package versions are unchanged. The lock resolves 86 packages; all 85 installed packages pass compatibility checks. Remote CI and credentialed APIs have not been exercised.
