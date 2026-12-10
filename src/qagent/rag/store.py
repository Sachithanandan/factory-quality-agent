"""Vector stores.

InMemoryStore is the default (numpy cosine similarity, fine for a few thousand chunks).
ChromaStore uses Chroma when it is installed (`pip install chromadb`) and gives you a
persistent store with the same interface.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from .chunking import Chunk


class VectorStore(Protocol):
    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None: ...

    def query(self, vector: np.ndarray, k: int) -> list[tuple[Chunk, float]]: ...


class InMemoryStore:
    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._matrix: np.ndarray | None = None

    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        self._chunks += chunks
        self._matrix = vectors if self._matrix is None else np.vstack([self._matrix, vectors])

    def query(self, vector: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        if self._matrix is None:
            return []
        scores = self._matrix @ vector
        top = np.argsort(-scores)[:k]
        return [(self._chunks[i], float(scores[i])) for i in top]


class ChromaStore:
    def __init__(self, path: str = ".chroma", collection: str = "sops") -> None:
        import chromadb  # optional dependency

        self._client = chromadb.PersistentClient(path=path)
        self._col = self._client.get_or_create_collection(collection, metadata={"hnsw:space": "cosine"})
        self._by_id: dict[str, Chunk] = {}

    def add(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        ids = [f"{c.sop_id}#{c.index}" for c in chunks]
        self._by_id.update(dict(zip(ids, chunks)))
        self._col.upsert(ids=ids, embeddings=vectors.tolist(), documents=[c.text for c in chunks])

    def query(self, vector: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        res = self._col.query(query_embeddings=[vector.tolist()], n_results=k)
        return [(self._by_id[i], 1.0 - d) for i, d in zip(res["ids"][0], res["distances"][0])]
