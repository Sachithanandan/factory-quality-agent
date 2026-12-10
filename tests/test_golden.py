"""Golden cases as individual tests, so a regression shows exactly which case broke."""

import pytest

from qagent.config import SOP_DIR
from qagent.evaluation.metrics import aggregate, regressions, score_case
from qagent.evaluation.run import load_cases, run_eval

CASES = load_cases()
KNOWN = {p.stem for p in SOP_DIR.glob("SOP-*.md")}


@pytest.mark.parametrize("case", CASES, ids=[c["case_id"] for c in CASES])
def test_golden_case(agent, case):
    state = agent.run(case["incident_id"], thread_id=f"golden-{case['case_id']}")
    result = score_case(case, state, tool_errors=0, latency_ms=0.0, known_sops=KNOWN)
    assert result.passed, f"{case['case_id']} failed [{result.failure_source}]: {result.note}"


def test_regression_gate_catches_a_worse_model():
    _, good = run_eval("stub:v1")
    _, worse = run_eval("stub:v0-degraded")
    assert regressions(good, good, max_drop=0.02) == []
    dropped = regressions(worse, good, max_drop=0.02)
    assert any(d.startswith("defect_type_accuracy") for d in dropped)
    assert any(d.startswith("escalation_accuracy") for d in dropped)


def test_failures_are_attributed_to_data_when_the_golden_case_is_wrong(agent):
    case = dict(CASES[0], must_cite_any=["SOP-404"])
    state = agent.run(case["incident_id"], thread_id="attribution")
    result = score_case(case, state, 0, 0.0, KNOWN)
    assert result.failure_source == "data"
    assert aggregate([result])["pass_rate"] == 0.0
