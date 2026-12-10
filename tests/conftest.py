from __future__ import annotations

import pytest

from qagent.agent import QualityAgent
from qagent.llm import StubLLM


class ScriptedLLM:
    """Returns pre-written answers in order. Lets tests force bad output on purpose."""

    def __init__(self, answers: list[str]):
        self.answers = list(answers)
        self.calls = 0
        self.name = "scripted"

    def complete(self, system: str, prompt: str) -> str:
        self.calls += 1
        return self.answers.pop(0)


@pytest.fixture(scope="session")
def agent() -> QualityAgent:
    return QualityAgent(llm=StubLLM("v1"))
