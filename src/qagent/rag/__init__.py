"""Retrieval-augmented generation pieces: chunking, embedders, stores, retrievers."""

from __future__ import annotations

from ..config import SOP_DIR
from .chunking import chunk_corpus, load_sops
from .embedders import CharNgramEmbedder
from .retriever import DenseRetriever


def build_default_retriever() -> DenseRetriever:
    """The best configuration from experiments/rag_compare.py (see results/rag_results.md):
    heading-based chunks + character n-gram embeddings (recall@5 = 1.0, MRR = 0.967 on the
    offline embedders). Re-run the comparison with neural embedders before changing it."""
    chunks = chunk_corpus(load_sops(SOP_DIR), strategy="heading")
    return DenseRetriever(chunks, CharNgramEmbedder())
