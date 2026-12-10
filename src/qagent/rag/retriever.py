"""Retrievers: dense (embeddings), sparse (BM25) and hybrid (reciprocal rank fusion).

All return document-level hits: several chunks from the same SOP collapse into one hit
with the best chunk kept as the snippet.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from .chunking import Chunk
from .embedders import Embedder
from .store import InMemoryStore, VectorStore


@dataclass(frozen=True)
class Hit:
    sop_id: str
    title: str
    snippet: str
    score: float


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _collapse(scored: list[tuple[Chunk, float]], k: int) -> list[Hit]:
    best: dict[str, Hit] = {}
    for chunk, score in scored:
        if chunk.sop_id not in best or score > best[chunk.sop_id].score:
            best[chunk.sop_id] = Hit(chunk.sop_id, chunk.title, chunk.text, score)
    return sorted(best.values(), key=lambda h: -h.score)[:k]


class DenseRetriever:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, store: VectorStore | None = None):
        self.name = f"dense[{embedder.name}]"
        self.embedder = embedder.fit([c.text for c in chunks])
        self.store = store or InMemoryStore()
        self.store.add(chunks, self.embedder.encode([c.text for c in chunks]))

    def search(self, query: str, k: int = 5) -> list[Hit]:
        vec = self.embedder.encode([query])[0]
        return _collapse(self.store.query(vec, k * 4), k)


class BM25Retriever:
    def __init__(self, chunks: list[Chunk]):
        self.name = "bm25"
        self.chunks = chunks
        self.bm25 = BM25Okapi([_tokens(c.text) for c in chunks])

    def search(self, query: str, k: int = 5) -> list[Hit]:
        scores = self.bm25.get_scores(_tokens(query))
        ranked = sorted(zip(self.chunks, scores), key=lambda x: -x[1])[: k * 4]
        return _collapse([(c, float(s)) for c, s in ranked], k)


class HybridRetriever:
    """Reciprocal rank fusion of several retrievers: score = sum(1 / (60 + rank))."""

    def __init__(self, retrievers: list, rrf_k: int = 60):
        self.retrievers = retrievers
        self.rrf_k = rrf_k
        self.name = "hybrid[" + "+".join(r.name for r in retrievers) + "]"

    def search(self, query: str, k: int = 5) -> list[Hit]:
        fused: dict[str, float] = {}
        keep: dict[str, Hit] = {}
        for r in self.retrievers:
            for rank, hit in enumerate(r.search(query, k * 2), 1):
                fused[hit.sop_id] = fused.get(hit.sop_id, 0.0) + 1.0 / (self.rrf_k + rank)
                keep.setdefault(hit.sop_id, hit)
        ranked = sorted(fused.items(), key=lambda x: -x[1])[:k]
        return [Hit(sid, keep[sid].title, keep[sid].snippet, score) for sid, score in ranked]
