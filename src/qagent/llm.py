"""LLM backends.

- OllamaLLM: a local model served by Ollama (e.g. qwen2.5:1.5b). Default for real runs.
- OpenAICompatLLM: any OpenAI-compatible server, e.g. llama.cpp's `llama-server`.
- StubLLM: a deterministic stand-in used by tests and CI, so evals are reproducible and
  run without a GPU or network. It deliberately returns malformed JSON on some inputs so
  the repair layer is exercised. `version="v0-degraded"` simulates a worse model release,
  which the CI regression gate must catch.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
import zlib
from typing import Protocol


class LLM(Protocol):
    name: str

    def complete(self, system: str, prompt: str) -> str: ...


# ----------------------------------------------------------------- real backends
class OllamaLLM:
    def __init__(self, model: str | None = None, host: str | None = None, timeout: float = 120):
        self.model = model or os.getenv("QAGENT_OLLAMA_MODEL", "qwen2.5:1.5b")
        self.host = (host or os.getenv("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.timeout = timeout
        self.name = f"ollama:{self.model}"

    def complete(self, system: str, prompt: str) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
        }
        req = urllib.request.Request(f"{self.host}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())["message"]["content"]


class OpenAICompatLLM:
    def __init__(self, base_url: str | None = None, model: str = "local", timeout: float = 120):
        self.base_url = (base_url or os.getenv("QAGENT_OPENAI_BASE", "http://localhost:8080")).rstrip("/")
        self.model = model
        self.timeout = timeout
        self.name = f"openai-compat:{self.model}"

    def complete(self, system: str, prompt: str) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        req = urllib.request.Request(f"{self.base_url}/v1/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]


# ------------------------------------------------------------------ stub backend
_KEYWORDS_V1 = {
    "solder_bridge": ["solder", "bridged", "bridge", "joining two leads"],
    "missing_component": ["missing", "not populated", "not fitted"],
    "label_error": ["barcode", "model number", "batch code", "printed"],
    "crack": ["crack", "fracture", "split"],
    "dent": ["dent", "dimple", "pressed-in", "deformation"],
    "misalignment": ["offset", "skewed", "off-centre", "not seated"],
    "discoloration": ["yellowing", "faded", "colour", "stain"],
    "scratch": ["scratch", "scuff", "abrasion"],
}
# The "worse release": loses some vocabulary, so several defect types are misread.
_KEYWORDS_V0 = {
    k: v for k, v in _KEYWORDS_V1.items() if k not in ("misalignment", "discoloration")
}
_ROOT_CAUSES = {
    "scratch": "Contact with a conveyor guide or fixture burr, or parts stacked without separators.",
    "dent": "Impact during handling or excess force at the press-fit or packing step.",
    "misalignment": "Worn locating pins or alignment jig at the assembly station.",
    "missing_component": "Feeder empty or a skipped step in the pick-and-place program.",
    "solder_bridge": "Excess paste from the stencil aperture or a reflow profile drift.",
    "crack": "Moulding stress near the gate or ejector, or impact on a thin wall.",
    "discoloration": "Resin lot variation or moulding temperature outside the window.",
    "label_error": "Wrong print template or an unlocked template after a changeover.",
}


def _field(prompt: str, name: str) -> str:
    m = re.search(rf"^{name}:\s*(.*)$", prompt, re.MULTILINE)
    return m.group(1).strip() if m else ""


class StubLLM:
    """Deterministic rule-based stand-in for an LLM (tests and CI only)."""

    def __init__(self, version: str = "v1"):
        if version not in ("v1", "v0-degraded"):
            raise ValueError(f"unknown stub version {version!r}")
        self.version = version
        self.name = f"stub:{version}"

    def complete(self, system: str, prompt: str) -> str:
        if "TASK: CLASSIFY" in prompt:
            return self._classify(prompt)
        if "TASK: DRAFT" in prompt:
            return self._draft(prompt)
        return json.dumps({"error": "unknown task"})

    # -- classify ---------------------------------------------------------------
    def _classify(self, prompt: str) -> str:
        from .domain import severity_from_rules  # local import keeps llm.py light

        description = _field(prompt, "DESCRIPTION")
        qty = int(_field(prompt, "QTY_AFFECTED") or 0)
        text = description.lower()
        table = _KEYWORDS_V1 if self.version == "v1" else _KEYWORDS_V0
        defect, confidence = "scratch", 0.3
        for candidate, words in table.items():
            if any(w in text for w in words):
                defect, confidence = candidate, 0.9
                break
        out = {
            "defect_type": defect,
            "severity": severity_from_rules(description, qty),
            "confidence": confidence,
            "rationale": f"Description matches the vocabulary for {defect}.",
        }
        retrying = "previous answer was invalid" in prompt
        h = zlib.crc32(description.encode())
        if h % 7 == 0 and not retrying:
            out.pop("rationale")  # schema failure: forces a retry
            return json.dumps(out)
        if h % 4 == 0:
            body = json.dumps(out, indent=1)[:-1].rstrip() + ",\n}"  # trailing comma
            return f"Here is the classification:\n```json\n{body}\n```"
        return json.dumps(out)

    # -- draft ------------------------------------------------------------------
    def _draft(self, prompt: str) -> str:
        ctx = json.loads(_field(prompt, "CONTEXT_JSON"))
        cls = ctx["classification"]
        retrieved = [c["sop_id"] for c in ctx["candidate_sops"]]
        required = ctx.get("required_sops", [])
        refs: list[str] = []
        if self.version == "v1":
            refs += [s for s in required if s in retrieved]
            if cls["severity"] in ("high", "critical") and "SOP-018" in retrieved:
                refs.append("SOP-018")
        if not refs and retrieved:
            refs.append(retrieved[0])
        refs = list(dict.fromkeys(refs))[:5] or ["SOP-015"]

        actions: list[str] = []
        for cand in ctx["candidate_sops"]:
            if cand["sop_id"] in refs:
                steps = re.findall(r"^\s*\d+\.\s+(.+)$", cand["snippet"], re.MULTILINE)
                actions += [s.strip() for s in steps][:3]
        if len(actions) < 2:
            actions += ["Quarantine the affected units.", "Inspect the rest of the lot."]
        escalate = cls["severity"] in ("high", "critical")
        out = {
            "defect_type": cls["defect_type"],
            "severity": cls["severity"],
            "summary": (f"{ctx['incident']['qty_affected']} unit(s) on {ctx['incident']['part']} "
                        f"show {cls['defect_type'].replace('_', ' ')}; severity {cls['severity']}."),
            "likely_root_cause": _ROOT_CAUSES[cls["defect_type"]],
            "actions": actions[:6],
            "sop_refs": refs,
            "escalate": escalate if self.version == "v1" else False,
        }
        return json.dumps(out)


# ----------------------------------------------------------------------- factory
def get_llm(spec: str | None = None) -> LLM:
    """Build a backend from a short spec: stub, stub:v0-degraded, ollama[:model], openai[:url]."""
    spec = spec or os.getenv("QAGENT_LLM", "stub")
    kind, _, arg = spec.partition(":")
    if kind == "stub":
        return StubLLM(arg or "v1")
    if kind == "ollama":
        return OllamaLLM(model=arg or None)
    if kind == "openai":
        return OpenAICompatLLM(base_url=arg or None)
    raise ValueError(f"unknown LLM spec {spec!r}")
