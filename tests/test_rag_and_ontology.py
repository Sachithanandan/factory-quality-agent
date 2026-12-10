import json

import pytest

from qagent import ontology
from qagent.config import RETRIEVAL_QUESTIONS_PATH, SOP_DIR
from qagent.rag import build_default_retriever
from qagent.rag.chunking import chunk_by_heading, chunk_by_words, load_sops


def test_word_chunks_overlap_and_carry_the_title():
    text = "# SOP-999: Test\n" + " ".join(f"w{i}" for i in range(100))
    chunks = chunk_by_words("SOP-999", text, size=40, overlap=10)
    assert len(chunks) == 4
    assert all(c.text.startswith("SOP-999: Test") for c in chunks)


def test_heading_chunks_split_on_sections():
    doc = load_sops(SOP_DIR)["SOP-005"]
    names = [c.text.splitlines()[1] for c in chunk_by_heading("SOP-005", doc)[1:]]
    assert names == ["## Scope", "## Procedure", "## Records"]


def test_default_retriever_recall_at_5_stays_high():
    """Guards the retrieval layer: a change that hurts recall fails CI."""
    retriever = build_default_retriever()
    qs = [json.loads(l) for l in RETRIEVAL_QUESTIONS_PATH.read_text().splitlines() if l.strip()]
    hits = sum(q["expected_sop"] in [h.sop_id for h in retriever.search(q["question"], 5)] for q in qs)
    assert hits / len(qs) >= 0.95


@pytest.mark.parametrize("defect,sop", [("solder_bridge", "SOP-005"), ("label_error", "SOP-008")])
def test_ontology_maps_defects_to_sops(defect, sop):
    assert ontology.sops_for_defect(defect) == [sop]


def test_severity_rules_add_escalation_and_containment():
    assert ontology.sops_for_severity("low") == []
    assert ontology.sops_for_severity("high") == ["SOP-018"]
    assert ontology.sops_for_severity("critical") == ["SOP-016", "SOP-018"]


def test_required_sops_combines_defect_and_severity():
    assert ontology.required_sops("crack", "battery_cover", "critical") == ["SOP-006", "SOP-016", "SOP-018"]
    assert "battery_cover" in ontology.parts_affected("crack")
