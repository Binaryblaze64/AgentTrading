"""Reference BM25 and reciprocal rank fusion over bounded eligible candidates."""

import math
from collections import Counter
from .embeddings import tokens


def bm25(query, chunks, limit=20):
    query_terms = set(tokens(query))
    documents = {chunk.id: Counter(tokens(chunk.text)) for chunk in chunks}
    if not documents or not query_terms:
        return []
    lengths = {key: sum(counts.values()) for key, counts in documents.items()}
    average = sum(lengths.values()) / len(lengths) or 1
    scores = {}
    for word in query_terms:
        frequency = sum(word in counts for counts in documents.values())
        idf = math.log(1 + (len(documents) - frequency + 0.5) / (frequency + 0.5))
        for key, counts in documents.items():
            tf = counts[word]
            if tf:
                scores[key] = scores.get(key, 0) + idf * tf * 2.2 / (
                    tf + 1.2 * (0.25 + 0.75 * lengths[key] / average)
                )
    return sorted(scores.items(), key=lambda row: (-row[1], row[0]))[:limit]


def rrf(rankings, k=60):
    if k < 1:
        raise ValueError("RRF k must be positive")
    scores, ranks = {}, {}
    for name, ranking in rankings.items():
        seen = set()
        for rank, (key, _) in enumerate(ranking, 1):
            if key in seen:
                continue
            seen.add(key)
            scores[key] = scores.get(key, 0) + 1 / (k + rank)
            ranks.setdefault(key, {})[name] = rank
    return [
        (key, scores[key], ranks[key])
        for key in sorted(scores, key=lambda key: (-scores[key], key))
    ]
