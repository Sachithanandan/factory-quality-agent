import json

from qagent.agent import QualityAgent

from .conftest import ScriptedLLM

CLS = {"defect_type": "solder_bridge", "severity": "high", "confidence": 0.95,
       "rationale": "Solder joins two pins."}


def _draft(refs):
    return json.dumps({"defect_type": "solder_bridge", "severity": "high",
                       "summary": "Solder bridge on the main PCB, functional failure.",
                       "likely_root_cause": "Excess paste.", "actions": ["Rework", "Re-test"],
                       "sop_refs": refs, "escalate": True})


def _solder_incident(agent) -> str:
    return next(r["incident_id"] for r in
                agent.db.call("search_incidents", {"part": "pcb_main", "limit": 20})["incidents"]
                if "solder" in r["description"].lower())


def test_happy_path(agent):
    state = agent.run("INC-0042")
    assert state["status"] == "ok"
    assert state["draft"]["sop_refs"] == ["SOP-003"]
    assert [t["node"] for t in state["trace"]] == ["load_incident", "classify", "retrieve", "draft"]


def test_unknown_incident_ends_in_error_without_calling_the_llm():
    llm = ScriptedLLM([])
    state = QualityAgent(llm=llm).run("INC-9999")
    assert state["status"] == "error" and llm.calls == 0
    assert "NOT_FOUND" in state["errors"][0]


def test_low_confidence_goes_to_human_review():
    low = dict(CLS, confidence=0.2)
    state = QualityAgent(llm=ScriptedLLM([json.dumps(low)])).run("INC-0042")
    assert state["status"] == "needs_human" and "draft" not in state


def test_ungrounded_citation_is_retried_then_accepted(agent):
    incident = _solder_incident(agent)
    llm = ScriptedLLM([json.dumps(CLS), _draft(["SOP-999"]), _draft(["SOP-005", "SOP-018"])])
    state = QualityAgent(llm=llm).run(incident)
    assert state["status"] == "ok"
    assert state["draft"]["sop_refs"] == ["SOP-005", "SOP-018"]
    assert llm.calls == 3


def test_ontology_adds_mandatory_sops_the_search_missed(agent):
    incident = _solder_incident(agent)
    llm = ScriptedLLM([json.dumps(CLS), _draft(["SOP-005", "SOP-018"])])
    state = QualityAgent(llm=llm).run(incident)
    candidates = {c["sop_id"] for c in state["candidate_sops"]}
    assert {"SOP-005", "SOP-018"} <= candidates  # high severity requires escalation SOP


def test_state_is_checkpointed_per_thread(agent):
    agent.run("INC-0042", thread_id="t-1")
    saved = agent.graph.get_state({"configurable": {"thread_id": "t-1"}})
    assert saved.values["status"] == "ok"
