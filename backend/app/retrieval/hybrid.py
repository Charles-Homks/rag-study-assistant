"""Hybrid retrieval: dense (FAISS) + keyword (SQLite FTS5 BM25), fused with
Reciprocal Rank Fusion, then optionally reranked by a cross-encoder.

Why hybrid: dense embeddings capture meaning ("asymmetric encryption" ~ "public-key
cryptography") but miss exact tokens such as course codes, formulas and acronyms
("CPT 515", "AES-256"). BM25 catches those. RRF combines the two ranked lists without
having to calibrate their very different score scales.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.index.embedder import Embedder, Reranker
from app.index.vector_store import VectorStore
from app.store.db import Database
from app.store.models import Chunk

Mode = Literal["dense", "keyword", "hybrid", "hybrid_rerank"]

STOPWORDS = frozenset(
    (
        "a an and are as at be by can could did do does for from had has have how i if in "
        "into is it its me my of on or our so than that the their them then there these they "
        "this to was we were what when where which who whom why will with would you your "
        "explain describe define discuss list state give tell about please "
    ).split()
)

RRF_K = 60  # standard constant from Cormack et al. (2009)


@dataclass
class Hit:
    chunk: Chunk
    score: float
    dense_rank: int | None = None
    keyword_rank: int | None = None
    signals: dict[str, float] = field(default_factory=dict)


def fts_query(text: str) -> str:
    """Build a forgiving FTS5 OR-query from free text. Course codes like 'CPT 515'
    are kept as a phrase so they match exactly."""
    terms: list[str] = []
    for code in re.findall(r"\b([A-Za-z]{2,5})\s?-?(\d{3,4})\b", text):
        terms.append(f'"{code[0]} {code[1]}"')
    for tok in re.findall(r"[A-Za-z0-9]+", text.lower()):
        if tok not in STOPWORDS and len(tok) > 1:
            terms.append(f'"{tok}"')
    seen: dict[str, None] = dict.fromkeys(terms)
    return " OR ".join(seen)


def rrf(rankings: list[list[int]], k: int = RRF_K) -> dict[int, float]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return scores


class Retriever:
    def __init__(
        self,
        db: Database,
        vectors: VectorStore,
        embedder: Embedder,
        reranker: Reranker | None = None,
        candidates: int = 30,
        rerank_candidates: int = 12,
    ) -> None:
        self.db = db
        self.vectors = vectors
        self.embedder = embedder
        self.reranker = reranker
        self.candidates = candidates
        self.rerank_candidates = rerank_candidates

    def search(
        self,
        ws_id: str,
        query: str,
        k: int = 6,
        document_ids: list[str] | None = None,
        mode: Mode | None = None,
    ) -> list[Hit]:
        mode = mode or ("hybrid_rerank" if self.reranker else "hybrid")
        allowed: set[int] | None = None
        if document_ids:
            allowed = set()
            for doc_id in document_ids:
                allowed.update(c.rowid for c in self.db.document_chunks(doc_id) if c.rowid)

        dense: list[tuple[int, float]] = []
        keyword: list[tuple[int, float]] = []
        if mode != "keyword":
            qv = self.embedder.embed_query(query)
            dense = self.vectors.search(ws_id, qv, self.candidates, allowed)
        if mode != "dense":
            keyword = self.db.keyword_search(ws_id, fts_query(query), self.candidates, document_ids)

        dense_rank = {rid: i for i, (rid, _) in enumerate(dense, start=1)}
        kw_rank = {rid: i for i, (rid, _) in enumerate(keyword, start=1)}

        if mode == "dense":
            fused = {rid: s for rid, s in dense}
        elif mode == "keyword":
            fused = {rid: s for rid, s in keyword}
        else:
            fused = rrf([[r for r, _ in dense], [r for r, _ in keyword]])

        ranked = sorted(fused, key=lambda r: fused[r], reverse=True)[: self.candidates]
        chunks = self.db.chunks_by_rowids(ranked)
        hits = [
            Hit(
                chunk=chunks[r],
                score=fused[r],
                dense_rank=dense_rank.get(r),
                keyword_rank=kw_rank.get(r),
            )
            for r in ranked
            if r in chunks
        ]

        if mode == "hybrid_rerank" and self.reranker and hits:
            # Rerank only the head of the fused list: RRF already puts the right passage
            # near the top, and the cross-encoder is the slowest step on a CPU.
            hits = hits[: self.rerank_candidates]
            scores = self.reranker.score(query, [h.chunk.text for h in hits])
            for h, s in zip(hits, scores, strict=True):
                h.signals["fusion"] = h.score
                h.score = s
            hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]
