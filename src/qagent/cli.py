"""Command line entry point.

    python -m qagent.cli INC-0042                         # stub model
    python -m qagent.cli INC-0042 --llm ollama:qwen2.5:1.5b
    python -m qagent.cli INC-0042 --trace                 # show node timings and repairs
"""

from __future__ import annotations

import argparse
import json

from .agent import QualityAgent
from .llm import get_llm


def main() -> None:
    ap = argparse.ArgumentParser(description="Draft a response to a quality incident.")
    ap.add_argument("incident_id")
    ap.add_argument("--llm", default=None, help="stub | stub:v0-degraded | ollama[:model] | openai[:url]")
    ap.add_argument("--trace", action="store_true")
    args = ap.parse_args()

    agent = QualityAgent(llm=get_llm(args.llm))
    state = agent.run(args.incident_id)
    out = {"status": state.get("status"), "incident": state.get("incident"),
           "draft": state.get("draft"), "errors": state.get("errors")}
    if args.trace:
        out["trace"] = state.get("trace")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
