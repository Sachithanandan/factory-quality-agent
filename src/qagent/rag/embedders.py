"""Text embedders behind one small interface.

Two offline embedders work everywhere (CI, no internet): word TF-IDF and character n-gram
TF-IDF. On your own machine you can add real neural embedding models through
sentence-transformers, e.g. `st:all-MiniLM-L6-v2` or `st:BAAI/bge-small-en-v1.5`, and the
comparison script will benchmark them side by side.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


class Embedder(Protocol):
    name: str

    def fit(self, texts: list[str]) -> "Embedder": ...

    def encode(self, texts: list[str]) -> np.ndarray: ...


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


class TfidfEmbedder:
    """Sparse word/bigram TF-IDF, densified. A strong lexical baseline."""

    def __init__(self) -> None:
        self.name = "tfidf-word"
        self._vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")

    def fit(self, texts: list[str]) -> "TfidfEmbedder":
        self._vec.fit(texts)
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        return _normalize(self._vec.transform(texts).toarray())


class CharNgramEmbedder:
    """Character 3-5 gram TF-IDF. Robust to spelling variants (colour/color, off-centre)."""

    def __init__(self) -> None:
        self.name = "tfidf-char"
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)

    def fit(self, texts: list[str]) -> "CharNgramEmbedder":
        self._vec.fit(texts)
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        return _normalize(self._vec.transform(texts).toarray())


class SentenceTransformerEmbedder:
    """Neural embeddings. Needs `pip install sentence-transformers` and a model download."""

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # optional dependency

        self.name = f"st:{model_name}"
        self._model = SentenceTransformer(model_name)

    def fit(self, texts: list[str]) -> "SentenceTransformerEmbedder":
        return self  # pretrained, nothing to fit

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self._model.encode(texts, normalize_embeddings=True))


def get_embedder(spec: str) -> Embedder:
    if spec == "tfidf-word":
        return TfidfEmbedder()
    if spec == "tfidf-char":
        return CharNgramEmbedder()
    if spec.startswith("st:"):
        return SentenceTransformerEmbedder(spec[3:])
    raise ValueError(f"unknown embedder {spec!r}")
