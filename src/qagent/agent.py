"""The LangGraph agent.

    load_incident -> classify --(confident)--> retrieve -> draft -> END
                             \\--(not confident or failed)--> needs_human -> END

- load_incident: MCP call to the defect-db server
- classify:      LLM -> validated Classification (with JSON repair and retries)
- retrieve:      ontology says which SOPs are mandatory; RAG (MCP sop-search) finds the
                 relevant ones; mandatory SOPs the search missed are fetched directly
- draft:         LLM -> validated Draft, then a grounding check: every cited SOP must be
                 one the agent actually retrieved. One retry with the error if not.

State is checkpointed in memory per thread, so a run can be inspected or resumed.
"""

from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from . import ontology, prompts
from .llm import LLM, get_llm
from .schemas import Classification, Draft
from .structured import StructuredOutputError, generate_structured
from .tools.client import ToolClient
from .tools.errors import ToolCallError

CONFIDENCE_THRESHOLD = 0.5


class AgentState(TypedDict, total=False):
    incident_id: str
    incident: dict
    classification: dict
    candidate_sops: list[dict]
    required_sops: list[str]
    draft: dict
    status: str  # "ok" | "needs_human" | "error"
    errors: list[str]
    trace: list[dict]  # one entry per node: timing, repairs, attempts


def _trace(state: AgentState, node: str, start: float, **info: Any) -> list[dict]:
    return state.get("trace", []) + [{"node": node, "ms": round((time.perf_counter() - start) * 1000, 1), **info}]


class QualityAgent:
    def __init__(self, llm: LLM | None = None, db_client: ToolClient | None = None,
                 sop_client: ToolClient | None = None, k: int = 5):
        from .tools import defect_db, sop_search

        self.llm = llm or get_llm()
        self.db = db_client or ToolClient(defect_db.server)
        self.sops = sop_client or ToolClient(sop_search.server)
        self.k = k
        self.graph = self._build()

    # ------------------------------------------------------------------ nodes
    def load_incident(self, state: AgentState) -> AgentState:
        t = time.perf_counter()
        try:
            incident = self.db.call("get_incident", {"incident_id": state["incident_id"]})
        except ToolCallError as err:
            return {"status": "error", "errors": state.get("errors", []) + [str(err)],
                    "trace": _trace(state, "load_incident", t, tool_error=err.category)}
        return {"incident": incident, "trace": _trace(state, "load_incident", t)}

    def classify(self, state: AgentState) -> AgentState:
        t = time.perf_counter()
        inc = state["incident"]
        try:
            res = generate_structured(self.llm, prompts.SYSTEM,
                                      prompts.classify_prompt(inc["description"], inc["part"], inc["qty_affected"]),
                                      Classification)
        except StructuredOutputError as err:
            return {"status": "needs_human", "errors": state.get("errors", []) + [str(err)],
                    "trace": _trace(state, "classify", t, failed=True)}
        return {"classification": res.value.model_dump(),
                "trace": _trace(state, "classify", t, repaired=res.repaired, attempts=res.attempts)}

    def route_after_classify(self, state: AgentState) -> str:
        if state.get("status") in ("error", "needs_human"):
            return "needs_human"
        if state["classification"]["confidence"] < CONFIDENCE_THRESHOLD:
            return "needs_human"
        return "retrieve"

    def retrieve(self, state: AgentState) -> AgentState:
        t = time.perf_counter()
        inc, cls = state["incident"], state["classification"]
        required = ontology.required_sops(cls["defect_type"], inc["part"], cls["severity"])
        query = f"{cls['defect_type'].replace('_', ' ')} on {inc['part'].replace('_', ' ')}: {inc['description']}"
        errors = list(state.get("errors", []))
        candidates: list[dict] = []
        hit_ids: list[str] = []
        try:
            hits = self.sops.call("search_sops", {"query": query, "k": self.k})["hits"]
            hit_ids = [h["sop_id"] for h in hits]
        except ToolCallError as err:
            errors.append(str(err))
        # Search finds the right documents; the draft needs their full procedure text.
        # Mandatory SOPs from the ontology are added even if search missed them.
        fetched_by_ontology = [s for s in required if s not in hit_ids]
        for sop_id in hit_ids + fetched_by_ontology:
            try:
                doc = self.sops.call("get_sop", {"sop_id": sop_id})
                candidates.append({"sop_id": sop_id, "title": doc["title"], "snippet": doc["text"]})
            except ToolCallError as err:
                errors.append(str(err))
        return {"candidate_sops": candidates, "required_sops": required, "errors": errors,
                "trace": _trace(state, "retrieve", t, retrieved=hit_ids,
                                fetched_by_ontology=fetched_by_ontology)}

    def draft(self, state: AgentState) -> AgentState:
        t = time.perf_counter()
        allowed = {c["sop_id"] for c in state["candidate_sops"]}
        prompt = prompts.draft_prompt(state["incident"], state["classification"],
                                      state["candidate_sops"], state["required_sops"])
        attempts, repaired = 0, False
        for _ in range(2):  # second pass only if the grounding check fails
            try:
                res = generate_structured(self.llm, prompts.SYSTEM, prompt, Draft)
            except StructuredOutputError as err:
                return {"status": "needs_human", "errors": state.get("errors", []) + [str(err)],
                        "trace": _trace(state, "draft", t, failed=True)}
            attempts += res.attempts
            repaired = repaired or res.repaired
            ungrounded = [r for r in res.value.sop_refs if r not in allowed]
            if not ungrounded:
                return {"draft": res.value.model_dump(), "status": "ok",
                        "trace": _trace(state, "draft", t, repaired=repaired, attempts=attempts)}
            prompt += f"\n\nYou cited SOPs that are not in candidate_sops: {ungrounded}. Cite only candidates."
        return {"status": "needs_human",
                "errors": state.get("errors", []) + [f"ungrounded citations: {ungrounded}"],
                "trace": _trace(state, "draft", t, ungrounded=ungrounded, attempts=attempts)}

    def needs_human(self, state: AgentState) -> AgentState:
        return {"status": state.get("status") if state.get("status") == "error" else "needs_human"}

    # ------------------------------------------------------------------ graph
    def _build(self):
        g = StateGraph(AgentState)
        g.add_node("load_incident", self.load_incident)
        g.add_node("classify", self.classify)
        g.add_node("retrieve", self.retrieve)
        g.add_node("draft", self.draft)
        g.add_node("needs_human", self.needs_human)
        g.add_edge(START, "load_incident")
        g.add_conditional_edges("load_incident",
                                lambda s: "needs_human" if s.get("status") == "error" else "classify",
                                {"needs_human": "needs_human", "classify": "classify"})
        g.add_conditional_edges("classify", self.route_after_classify,
                                {"retrieve": "retrieve", "needs_human": "needs_human"})
        g.add_edge("retrieve", "draft")
        g.add_edge("draft", END)
        g.add_edge("needs_human", END)
        return g.compile(checkpointer=InMemorySaver())

    def run(self, incident_id: str, thread_id: str | None = None) -> AgentState:
        config = {"configurable": {"thread_id": thread_id or incident_id}}
        return self.graph.invoke({"incident_id": incident_id, "errors": [], "trace": []}, config)
