"""Pydantic schemas for everything the LLM must return.

The agent never trusts free text: every LLM answer is parsed, repaired if needed and
validated against one of these models before it moves on.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .domain import DEFECT_TYPES

DefectType = Literal[
    "scratch", "dent", "misalignment", "missing_component",
    "solder_bridge", "crack", "discoloration", "label_error",
]
Severity = Literal["low", "medium", "high", "critical"]

assert set(DefectType.__args__) == set(DEFECT_TYPES)  # keep schema and domain in sync


class Classification(BaseModel):
    defect_type: DefectType
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=3, max_length=400)


class Draft(BaseModel):
    defect_type: DefectType
    severity: Severity
    summary: str = Field(min_length=10, max_length=600)
    likely_root_cause: str = Field(min_length=5, max_length=400)
    actions: list[str] = Field(min_length=2, max_length=8)
    sop_refs: list[str] = Field(min_length=1, max_length=5)
    escalate: bool

    @field_validator("sop_refs")
    @classmethod
    def sop_ids_look_right(cls, refs: list[str]) -> list[str]:
        for ref in refs:
            if not (ref.startswith("SOP-") and len(ref) == 7 and ref[4:].isdigit()):
                raise ValueError(f"sop_refs must look like SOP-001, got {ref!r}")
        return refs
