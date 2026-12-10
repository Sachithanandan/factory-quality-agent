"""Compare chunking strategies and retrievers on the retrieval test set.

    python experiments/rag_compare.py
    python experiments/rag_compare.py --embedders tfidf-word tfidf-char st:all-MiniLM-L6-v2 st:BAAI/bge-small-en-v1.5

Writes results/rag_results.md and results/rag_results.json.
Metrics: recall@1, recall@5 (expected SOP in the top k) and MRR.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qagent.config import RESULTS_DIR, RETRIEVAL_QUESTIONS_PATH, SOP_DIR  # noqa: E402
from qagent.rag.chunking import chunk_corpus, load_sops  # noqa: E402
from qagent.rag.embedders import get_embedder  # noqa: E402
from qagent.rag.retriever import BM25Retriever, DenseRetriever, HybridRetriever  # noqa: E402

CHUNKINGS = [("whole", {}), ("heading", {}), ("words-40", {"size": 40, "overlap": 10}),
             ("words-80", {"size": 80, "overlap": 20}), ("words-160", {"size": 160, "overlap": 30})]


def evaluate(retriever, questions: list[dict], k: int = 5) -> dict:
    r1 = r5 = mrr = 0.0
    for q in questions:
        ids = [h.sop_id for h in retriever.search(q["question"], k)]
        if ids and ids[0] == q["expected_sop"]:
            r1 += 1
        if q["expected_sop"] in ids:
            r5 += 1
            mrr += 1 / (ids.index(q["expected_sop"]) + 1)
    n = len(questions)
    return {"recall@1": round(r1 / n, 3), "recall@5": round(r5 / n, 3), "mrr": round(mrr / n, 3)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedders", nargs="+", default=["tfidf-word", "tfidf-char"])
    args = ap.parse_args()

    docs = load_sops(SOP_DIR)
    questions = [json.loads(l) for l in RETRIEVAL_QUESTIONS_PATH.read_text().splitlines() if l.strip()]
    rows = []
    for chunk_name, opts in CHUNKINGS:
        strategy = "words" if chunk_name.startswith("words") else chunk_name
        chunks = chunk_corpus(docs, strategy=strategy, **opts)
        bm25 = BM25Retriever(chunks)
        retrievers = [bm25]
        for spec in args.embedders:
            dense = DenseRetriever(chunks, get_embedder(spec))
            retrievers += [dense, HybridRetriever([bm25, dense])]
        for r in retrievers:
            rows.append({"chunking": chunk_name, "chunks": len(chunks), "retriever": r.name,
                         **evaluate(r, questions)})
            print(f"{chunk_name:10} {r.name:40} {rows[-1]}")

    rows.sort(key=lambda r: (-r["recall@5"], -r["mrr"], -r["recall@1"]))
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "rag_results.json").write_text(json.dumps(rows, indent=2))
    lines = [f"# RAG comparison ({len(questions)} questions, {len(docs)} SOPs)", "",
             "Sorted by recall@5, then MRR.", "",
             "| Chunking | Chunks | Retriever | Recall@1 | Recall@5 | MRR |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['chunking']} | {r['chunks']} | {r['retriever']} | {r['recall@1']} | {r['recall@5']} | {r['mrr']} |"
              for r in rows]
    (RESULTS_DIR / "rag_results.md").write_text("\n".join(lines) + "\n")
    print(f"\nBest: {rows[0]}")


if __name__ == "__main__":
    main()
