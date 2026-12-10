"""Split SOP documents into chunks for retrieval."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    sop_id: str
    title: str
    text: str
    index: int  # position of the chunk inside its document


def load_sops(folder: Path) -> dict[str, str]:
    """Return {sop_id: markdown text} for every SOP-*.md file in the folder."""
    return {p.stem: p.read_text() for p in sorted(folder.glob("SOP-*.md"))}


def _title(markdown: str) -> str:
    first = markdown.strip().splitlines()[0]
    return first.lstrip("# ").strip()


def chunk_by_words(sop_id: str, markdown: str, size: int, overlap: int = 20) -> list[Chunk]:
    """Fixed-size word windows with overlap. Every chunk is prefixed with the title so a
    short chunk still says which SOP it came from."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    title = _title(markdown)
    words = markdown.split()
    chunks, start, i = [], 0, 0
    while start < len(words):
        piece = " ".join(words[start:start + size])
        chunks.append(Chunk(sop_id, title, f"{title}\n{piece}", i))
        if start + size >= len(words):
            break
        start += size - overlap
        i += 1
    return chunks


def chunk_by_heading(sop_id: str, markdown: str) -> list[Chunk]:
    """One chunk per '## ' section, each prefixed with the document title."""
    title = _title(markdown)
    sections = re.split(r"\n(?=## )", markdown)
    return [Chunk(sop_id, title, f"{title}\n{s.strip()}", i)
            for i, s in enumerate(sections) if s.strip()]


def chunk_corpus(docs: dict[str, str], strategy: str = "heading", size: int = 120,
                 overlap: int = 20) -> list[Chunk]:
    """strategy: 'heading', 'words' or 'whole' (one chunk per document)."""
    out: list[Chunk] = []
    for sop_id, text in docs.items():
        if strategy == "heading":
            out += chunk_by_heading(sop_id, text)
        elif strategy == "words":
            out += chunk_by_words(sop_id, text, size, overlap)
        elif strategy == "whole":
            out.append(Chunk(sop_id, _title(text), text, 0))
        else:
            raise ValueError(f"unknown chunking strategy {strategy!r}")
    return out
