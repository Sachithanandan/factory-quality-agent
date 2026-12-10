"""Structured-output layer: turn an LLM's text into a validated pydantic object.

Small local models often return almost-JSON: wrapped in markdown fences, with trailing
commas, single quotes, or Python-style True/None. This module

1. extracts the first JSON object from the text,
2. applies cheap, safe repairs,
3. validates it against a schema, and
4. if validation still fails, re-asks the model with the exact error (up to N times).

It reports whether a repair or a retry was needed, so evals can track first-try validity.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError

from .llm import LLM

T = TypeVar("T", bound=BaseModel)


class StructuredOutputError(RuntimeError):
    """Raised when the model never produced valid output within the retry budget."""


@dataclass
class StructuredResult(Generic[T]):
    value: T
    raw: str
    repaired: bool  # text needed a repair before it parsed
    attempts: int  # 1 = valid on the first call


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_json_object(text: str) -> str:
    """Return the first balanced {...} block, ignoring braces inside strings."""
    fenced = _FENCE.search(text)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    if start == -1:
        raise ValueError("no JSON object found")
    depth, in_str, escape, quote = 0, False, False, ""
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote:
                in_str = False
        elif ch in ('"', "'"):
            in_str, quote = True, ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError("unbalanced braces in JSON object")


def repair_json_text(text: str) -> str:
    """Apply safe, mechanical fixes. Content is never invented."""
    fixed = re.sub(r",\s*([}\]])", r"\1", text)  # trailing commas
    fixed = re.sub(r"\bTrue\b", "true", fixed)
    fixed = re.sub(r"\bFalse\b", "false", fixed)
    fixed = re.sub(r"\bNone\b", "null", fixed)
    if '"' not in fixed and "'" in fixed:  # whole object written with single quotes
        fixed = fixed.replace("'", '"')
    return fixed


def parse_model(text: str, schema: type[T]) -> tuple[T, bool]:
    """Parse text into the schema. Returns (value, repaired)."""
    block = extract_json_object(text)
    try:
        return schema.model_validate(json.loads(block)), False
    except (json.JSONDecodeError, ValidationError):
        pass
    repaired = repair_json_text(block)
    return schema.model_validate(json.loads(repaired)), True


def generate_structured(
    llm: LLM, system: str, prompt: str, schema: type[T], max_attempts: int = 3
) -> StructuredResult[T]:
    """Call the LLM until it returns something that validates against the schema."""
    current_prompt = prompt
    last_error = ""
    raw = ""
    for attempt in range(1, max_attempts + 1):
        raw = llm.complete(system, current_prompt)
        try:
            value, repaired = parse_model(raw, schema)
            return StructuredResult(value=value, raw=raw, repaired=repaired, attempts=attempt)
        except (ValueError, json.JSONDecodeError, ValidationError) as exc:
            last_error = str(exc).splitlines()[0][:300]
            current_prompt = (
                f"{prompt}\n\nYour previous answer was invalid: {last_error}\n"
                "Return ONLY one JSON object that matches the schema."
            )
    raise StructuredOutputError(
        f"no valid {schema.__name__} after {max_attempts} attempts: {last_error}; last output: {raw[:200]!r}"
    )
