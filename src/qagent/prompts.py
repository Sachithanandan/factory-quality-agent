"""Prompt templates.

Knowledge placement (see docs/knowledge_placement.md): the severity matrix is short,
stable and needed on every call, so it lives in the prompt. SOP procedures are long and
change, so they are retrieved (RAG). Defect-to-SOP links are exact facts, so they live in
the ontology and are passed in as `required_sops`.
"""

from __future__ import annotations

import json

from .domain import DEFECT_TYPES

SYSTEM = (
    "You are a manufacturing quality assistant for a remote-control assembly plant. "
    "You answer with one JSON object only, no prose, no markdown."
)

SEVERITY_MATRIX = """Severity matrix (SOP-015):
- critical: any safety risk (battery swelling, burn smell, overheating, sharp edge, exposed wire)
- high: a functional failure (does not power on, button not working, no response, short circuit, intermittent) or 50+ units affected
- medium: 10-49 units affected, cosmetic only
- low: under 10 units affected, cosmetic only"""


def classify_prompt(description: str, part: str, qty_affected: int) -> str:
    return f"""TASK: CLASSIFY
Classify this quality incident.

DESCRIPTION: {description}
PART: {part}
QTY_AFFECTED: {qty_affected}

Allowed defect_type values: {", ".join(DEFECT_TYPES)}

{SEVERITY_MATRIX}

Return JSON with keys: defect_type, severity, confidence (0 to 1), rationale (one sentence)."""


def draft_prompt(incident: dict, classification: dict, candidate_sops: list[dict],
                 required_sops: list[str]) -> str:
    ctx = {
        "incident": {k: incident[k] for k in ("incident_id", "part", "description", "qty_affected")},
        "classification": classification,
        "candidate_sops": candidate_sops,
        "required_sops": required_sops,
    }
    return f"""TASK: DRAFT
Draft a response to this quality incident using ONLY the candidate SOPs.

CONTEXT_JSON: {json.dumps(ctx)}

Rules:
- sop_refs must only contain sop_id values from candidate_sops.
- Include every required_sops entry that appears in candidate_sops.
- escalate is true when severity is high or critical (SOP-018).
- actions are 2-6 short imperative steps taken from the cited SOPs.

Return JSON with keys: defect_type, severity, summary, likely_root_cause, actions (list),
sop_refs (list), escalate (true/false)."""
