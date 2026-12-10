"""A small RDF ontology of the plant: defect types, parts, SOPs and severity rules.

Exact, stable relationships live here (which SOP handles which defect, which SOPs every
high-severity incident must follow). They are looked up with SPARQL, never guessed by
the LLM. See docs/knowledge_placement.md for why.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from rdflib import Graph

from .config import ONTOLOGY_PATH

PREFIX = "PREFIX q: <http://example.org/quality#>\n"


@lru_cache(maxsize=4)
def load_graph(path: Path = ONTOLOGY_PATH) -> Graph:
    g = Graph()
    g.parse(path, format="turtle")
    return g


def _ids(g: Graph, query: str) -> list[str]:
    return sorted(str(row[0]) for row in g.query(PREFIX + query))


def sops_for_defect(defect_type: str, g: Graph | None = None) -> list[str]:
    g = g or load_graph()
    return _ids(g, f"SELECT ?id WHERE {{ q:{defect_type} q:handledBy ?s . ?s q:sopId ?id }}")


def sops_for_part(part: str, g: Graph | None = None) -> list[str]:
    g = g or load_graph()
    return _ids(g, f"SELECT ?id WHERE {{ q:{part} q:handledBy ?s . ?s q:sopId ?id }}")


def sops_for_severity(severity: str, g: Graph | None = None) -> list[str]:
    g = g or load_graph()
    return _ids(g, f"SELECT ?id WHERE {{ q:{severity} q:requires ?s . ?s q:sopId ?id }}")


def parts_affected(defect_type: str, g: Graph | None = None) -> list[str]:
    g = g or load_graph()
    rows = g.query(PREFIX + f"SELECT ?p WHERE {{ q:{defect_type} q:affects ?p }}")
    return sorted(str(r[0]).split("#")[-1] for r in rows)


def required_sops(defect_type: str, part: str, severity: str) -> list[str]:
    """Every SOP the response must cite: defect SOP, then severity SOPs. Part SOPs are
    useful context but not mandatory."""
    out = sops_for_defect(defect_type) + sops_for_severity(severity)
    return list(dict.fromkeys(out))
