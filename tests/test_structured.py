import pytest

from qagent.schemas import Classification
from qagent.structured import (StructuredOutputError, extract_json_object, generate_structured,
                               parse_model)

from .conftest import ScriptedLLM

GOOD = '{"defect_type": "crack", "severity": "low", "confidence": 0.9, "rationale": "Crack on the edge."}'


def test_extracts_object_from_markdown_fence():
    text = f"Sure! Here it is:\n```json\n{GOOD}\n```\nAnything else?"
    assert extract_json_object(text) == GOOD


def test_ignores_braces_inside_strings():
    text = '{"rationale": "uses {curly} braces", "x": 1} trailing'
    assert extract_json_object(text) == '{"rationale": "uses {curly} braces", "x": 1}'


@pytest.mark.parametrize("broken", [
    GOOD[:-1] + ",}",                                    # trailing comma
    GOOD.replace('"', "'"),                              # single quotes
])
def test_repairs_common_almost_json(broken):
    value, repaired = parse_model(broken, Classification)
    assert repaired is True
    assert value.defect_type == "crack"


def test_valid_json_needs_no_repair():
    value, repaired = parse_model(GOOD, Classification)
    assert repaired is False and value.confidence == 0.9


def test_retries_with_the_validation_error():
    llm = ScriptedLLM(['{"defect_type": "crack"}', GOOD])  # first answer misses fields
    res = generate_structured(llm, "sys", "prompt", Classification)
    assert res.attempts == 2 and llm.calls == 2


def test_rejects_values_outside_the_schema():
    bad = GOOD.replace('"crack"', '"warped"')
    llm = ScriptedLLM([bad, bad, bad])
    with pytest.raises(StructuredOutputError):
        generate_structured(llm, "sys", "prompt", Classification, max_attempts=3)
