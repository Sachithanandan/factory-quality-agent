"""Run the golden-case evaluation and (optionally) gate on regressions.

Examples
    python -m qagent.evaluation.run                                 # stub model, print report
    python -m qagent.evaluation.run --save-baseline                 # record results/eval_baseline.json
    python -m qagent.evaluation.run --llm stub:v0-degraded --gate   # exits 1: regression caught
    python -m qagent.evaluation.run --llm ollama:qwen2.5:1.5b       # real local model
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from ..config import GOLDEN_PATH, RESULTS_DIR, SOP_DIR
from ..llm import get_llm
from .metrics import CaseResult, aggregate, regressions, score_case


def load_cases(path: Path = GOLDEN_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run_eval(llm_spec: str = "stub", cases: list[dict] | None = None) -> tuple[list[CaseResult], dict]:
    from ..agent import QualityAgent

    agent = QualityAgent(llm=get_llm(llm_spec))
    known = {p.stem for p in SOP_DIR.glob("SOP-*.md")}
    results = []
    for case in cases or load_cases():
        before = len(agent.db.failures()) + len(agent.sops.failures())
        t = time.perf_counter()
        state = agent.run(case["incident_id"], thread_id=f"eval-{case['case_id']}")
        latency = (time.perf_counter() - t) * 1000
        tool_errors = len(agent.db.failures()) + len(agent.sops.failures()) - before
        results.append(score_case(case, state, tool_errors, latency, known))
    return results, aggregate(results)


def report(results: list[CaseResult], summary: dict, llm_name: str) -> str:
    lines = [f"## Eval report ({llm_name})", "", "| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in summary.items()]
    failed = [r for r in results if not r.passed]
    if failed:
        lines += ["", "### Failed cases", "", "| Case | Incident | Source | Note |", "|---|---|---|---|"]
        lines += [f"| {r.case_id} | {r.incident_id} | {r.failure_source} | {r.note} |" for r in failed]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--llm", default="stub")
    ap.add_argument("--baseline", default=str(RESULTS_DIR / "eval_baseline.json"))
    ap.add_argument("--out", default=str(RESULTS_DIR / "eval_latest.json"))
    ap.add_argument("--gate", action="store_true", help="exit 1 if any gated metric regresses")
    ap.add_argument("--max-drop", type=float, default=0.02)
    ap.add_argument("--save-baseline", action="store_true")
    args = ap.parse_args(argv)

    results, summary = run_eval(args.llm)
    llm_name = get_llm(args.llm).name
    payload = {"llm": llm_name, "summary": summary, "cases": [r.to_dict() for r in results]}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, indent=2))
    print(report(results, summary, llm_name))

    if args.save_baseline:
        Path(args.baseline).write_text(json.dumps(payload, indent=2))
        print(f"\nSaved baseline to {args.baseline}")
    if args.gate:
        baseline = json.loads(Path(args.baseline).read_text())["summary"]
        dropped = regressions(summary, baseline, args.max_drop)
        if dropped:
            print("\nREGRESSION against baseline:\n  " + "\n  ".join(dropped))
            return 1
        print("\nNo regression against baseline.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
