"""Source-linked news classification with publication/update cutoff enforcement."""

from .common import structured
from .contracts import Article, NewsInterpretation
from ..schemas import Evidence


async def analyze(state, model, provider, settings):
    raw = await provider.news(state["scope"].symbol, state["as_of"])
    articles = [Article.model_validate(row) for row in raw.records]
    if len(articles) > 20 or len({a.id for a in articles}) != len(articles):
        raise ValueError("Duplicate or excessive articles")
    evidence = {}
    for article in articles:
        if state["scope"].symbol not in article.symbols:
            raise ValueError("Unrelated article")
        if max(article.published_at, article.updated_at) > state["as_of"]:
            continue  # Never expose an after-cutoff revision to the model.
        stale = (
            state["as_of"] - article.published_at
        ).total_seconds() > settings.max_news_age
        item = Evidence(
            source=str(article.url),
            kind="news",
            retrieved_at=raw.retrieved_at,
            published_at=article.published_at,
            synthetic=raw.synthetic,
            records=[{**article.model_dump(mode="json"), "stale": stale}],
        )
        evidence[item.id] = item
    if not evidence:
        raise ValueError("No available news before cutoff")
    interpretation = await structured(
        model,
        NewsInterpretation,
        "Classify every supplied article once by its evidence ID. Extract company catalysts and risks. "
        "Keep stale news labeled; do not treat it as current. Missing information is not neutral sentiment.",
        [item.model_dump(mode="json") for item in evidence.values()],
    )
    ids = [a.evidence_id for a in interpretation.articles]
    if len(ids) != len(set(ids)) or set(ids) != set(evidence):
        raise ValueError("Unsupported or missing news classification")
    return {
        "evidence": evidence,
        "analysis": {
            **interpretation.model_dump(mode="json"),
            "stale": all(e.records[0]["stale"] for e in evidence.values()),
            "excluded_after_cutoff": len(articles) - len(evidence),
        },
    }
