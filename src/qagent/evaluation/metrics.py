"""Per-case scoring, failure attribution and the regression gate."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class CaseResult:
    case_id: str
    incident_id: str
    status: str
    defect_type_ok: bool
    severity_ok: bool
    escalate_ok: bool
    cites_required: bool
    grounded: bool
    first_try_valid: bool  # no repair and no retry in any LLM call
    tool_errors: int
    latency_ms: float
    failure_source: str  # "", "agent", "tool", "retrieval", "data"
    note: str = ""

    @property
    def passed(self) -> bool:
        return (self.status == "ok" and self.defect_type_ok and self.severity_ok
                and self.escalate_ok and self.cites_required and self.grounded)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["passed"] = self.passed
        return d


def score_case(case: dict, state: dict, tool_errors: int, latency_ms: float,
               known_sops: set[str]) -> CaseResult:
    draft = state.get("draft") or {}
    cls = state.get("classification") or {}
    candidates = {c["sop_id"] for c in state.get("candidate_sops", [])}
    refs = set(draft.get("sop_refs", []))
    must = set(case["must_cite_any"])
    trace = state.get("trace", [])
    first_try = all(not t.get("repaired") and t.get("attempts", 1) == 1
                    for t in trace if t["node"] in ("classify", "draft"))

    res = CaseResult(
        case_id=case["case_id"],
        incident_id=case["incident_id"],
        status=state.get("status", "error"),
        defect_type_ok=draft.get("defect_type", cls.get("defect_type")) == case["expected_defect_type"],
        severity_ok=draft.get("severity", cls.get("severity")) == case["expected_severity"],
        escalate_ok=draft.get("escalate") == case["expected_escalate"],
        cites_required=bool(refs & must),
        grounded=bool(refs) and refs <= candidates,
        first_try_valid=first_try,
        tool_errors=tool_errors,
        latency_ms=round(latency_ms, 1),
        failure_source="",
    )
    if not res.passed:
        res.failure_source, res.note = attribute(case, res, candidates, known_sops)
    return res


def attribute(case: dict, res: CaseResult, candidates: set[str], known_sops: set[str]) -> tuple[str, str]:
    """Was the failure caused by the data, a tool, retrieval, or the agent/LLM itself?"""
    must = set(case["must_cite_any"])
    if not must <= known_sops:
        return "data", f"golden case expects {sorted(must - known_sops)}, which is not in the SOP library"
    if res.tool_errors:
        return "tool", f"{res.tool_errors} tool call(s) failed"
    if res.status == "needs_human":
        return "agent", "routed to human review (low confidence or no valid output)"
    if not (must & candidates) and res.status == "ok":
        return "retrieval", f"none of {sorted(must)} was retrieved"
    if not res.defect_type_ok:
        return "agent", "defect type misclassified"
    if not res.severity_ok or not res.escalate_ok:
        return "agent", "severity or escalation wrong"
    if not res.cites_required:
        return "agent", f"required SOP was retrieved but not cited ({sorted(must)})"
    return "agent", f"status {res.status}"


def aggregate(results: list[CaseResult]) -> dict[str, float]:
    n = len(results) or 1

    def rate(attr: str) -> float:
        return round(sum(bool(getattr(r, attr)) for r in results) / n, 4)

    lat = sorted(r.latency_ms for r in results) or [0.0]
    return {
        "cases": len(results),
        "pass_rate": round(sum(r.passed for r in results) / n, 4),
        "defect_type_accuracy": rate("defect_type_ok"),
        "severity_accuracy": rate("severity_ok"),
        "escalation_accuracy": rate("escalate_ok"),
        "required_sop_cited": rate("cites_required"),
        "grounded_rate": rate("grounded"),
        "first_try_valid_json": rate("first_try_valid"),
        "p50_latency_ms": lat[len(lat) // 2],
    }


GATED = ("pass_rate", "defect_type_accuracy", "severity_accuracy", "escalation_accuracy",
         "required_sop_cited", "grounded_rate")


def regressions(current: dict, baseline: dict, max_drop: float) -> list[str]:
    """Metrics that dropped more than max_drop (absolute) against the baseline."""
    out = []
    for key in GATED:
        if key in baseline and current.get(key, 0.0) < baseline[key] - max_drop:
            out.append(f"{key}: {baseline[key]:.3f} -> {current.get(key, 0.0):.3f}")
    return out
