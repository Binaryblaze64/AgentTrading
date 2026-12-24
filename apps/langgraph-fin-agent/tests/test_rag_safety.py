import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableLambda

from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.graph import build_app
from langgraph_fin_agent.mock_model import MockResearchModel
from langgraph_fin_agent.providers.financial import MockFinancialProvider
from langgraph_fin_agent.rag.embeddings import MockEmbeddings
from langgraph_fin_agent.rag.models import Page, RetrievalFilters
from langgraph_fin_agent.rag.retrieval import LocalRetriever, rewrite
from langgraph_fin_agent.rag.store import Corpus
from test_rag import NOW, meta, ingest, search, graph_run, RagModel


def test_extracted_metadata_is_a_hint_not_publication_authority(db_path):
    from langgraph_fin_agent.rag.ingestion import extract_with_metadata

    path = db_path / "earnings.html"
    path.write_text(
        '<title>Company results</title><meta name="date" content="2099-01-01"><p>Cash reserves.</p>',
        encoding="utf-8",
    )
    pages, details = extract_with_metadata(path)
    assert details["title"] == "Company results" and details["format"] == "html"
    assert details["page_count"] == "1" and int(details["character_count"]) == len(
        pages[0].text
    )
    assert "published_at" not in details


async def test_embedding_failure_leaves_no_published_chunks(db_path):
    class Broken(MockEmbeddings):
        async def embed(self, texts):
            raise RuntimeError("private-provider-error")

    with Corpus(db_path, Broken(), create=True) as corpus:
        with pytest.raises(RuntimeError):
            await corpus.ingest(meta(), [Page(number=1, text="cash")])
        assert corpus.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0


async def test_future_versions_and_timezone_equivalent_cutoffs(db_path):
    await ingest(db_path, meta(available_at=NOW + timedelta(days=1)))
    assert await search(db_path) == {}
    future = NOW + timedelta(days=1)
    assert await search(
        db_path, cutoff=future.astimezone(timezone(timedelta(hours=-5)))
    )


async def test_unknown_query_does_not_force_irrelevant_dense_hit(db_path):
    await ingest(db_path)
    assert await search(db_path, query="unmatchedquasar") == {}


async def test_concurrent_sessions_share_read_lock_without_state_leakage(db_path):
    await ingest(db_path, meta("one"), "Cash reserves fund operations.")
    await ingest(db_path, meta("two", symbols=("OTHER",)), "Cash reserves are lower.")
    app = build_app(
        model=MockResearchModel(),
        retriever=LocalRetriever(db_path, MockEmbeddings()),
        provider=MockFinancialProvider(),
    )

    async def invoke(symbol):
        return await app.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content="documents cash",
                        additional_kwargs={"retrieval_filters": {"symbols": [symbol]}},
                    )
                ]
            },
            {"configurable": {"thread_id": symbol}},
        )

    first, second = await asyncio.gather(invoke("DEMO"), invoke("OTHER"))
    assert first["status"] == second["status"] == "complete"
    assert {e.records[0]["document_id"] for e in first["evidence"].values()} == {"one"}
    assert {e.records[0]["document_id"] for e in second["evidence"].values()} == {"two"}


@pytest.mark.parametrize(
    "fault", ["span", "source", "synthetic", "missing_page", "future"]
)
async def test_forged_document_citation_rejected_without_graph_crash(db_path, fault):
    await ingest(db_path)
    evidence = await search(db_path)
    item = next(iter(evidence.values()))
    data = item.model_dump()
    if fault == "span":
        data["text"] = "wrong length"
    if fault == "source":
        data["source"] = "fixture://wrong"
    if fault == "synthetic":
        data["synthetic"] = False
    if fault == "missing_page":
        data["records"][0].pop("page")
    if fault == "future":
        data["published_at"] = datetime.now(timezone.utc) + timedelta(days=1)

    class Bad:
        async def search(self, *args):
            return {item.id: data}

    result = await graph_run(db_path, retriever=Bad())
    assert result["status"] == "failed" and result["evidence"] == {}


async def test_excessive_query_rewrites_fail_closed():
    class Model:
        def with_structured_output(self, schema):
            return RunnableLambda(lambda _: {"queries": ["a", "b", "c"]})

    assert await rewrite("original", Model(), 1) == (["original"], "fallback_original")


async def test_node_timeout_is_shared_between_rewrite_and_retrieval(db_path):
    import time
    from langgraph_fin_agent.rag.retrieval import rag_node

    class SlowModel:
        def with_structured_output(self, schema):
            async def respond(_):
                await asyncio.sleep(0.025)
                return {"queries": []}

            return RunnableLambda(respond)

    class SlowRead:
        async def search(self, *args):
            await asyncio.sleep(0.07)
            return {}

    state = {
        "query": "cash",
        "errors": [],
        "events": [],
        "evidence": {},
        "analyses": {},
        "retrieval_filters": RetrievalFilters(),
        "as_of": NOW,
        "deadline": time.monotonic() + 2,
    }
    result = await rag_node(state, SlowModel(), SlowRead(), Settings(node_timeout=0.09))
    assert result["errors"][-1].code == "timeout"


async def test_document_context_does_not_replace_phase3_required_sources(db_path):
    await ingest(db_path)
    result = await graph_run(
        db_path, RagModel(routes=["Financial_RAG_Agent", "Strategy_Agent"])
    )
    assert result["proposal"] is None and result["proposal_status"] == "rejected"
    assert {"missing_symbol_fundamentals", "missing_technical", "missing_news"} <= set(
        result["reviews"][-1]["issues"]
    )
