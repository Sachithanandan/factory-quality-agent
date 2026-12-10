"""Domain vocabulary shared by the data generator, tools, agent and evals.

Everything here is synthetic: a made-up remote-control assembly plant.
"""

from __future__ import annotations

DEFECT_TYPES: tuple[str, ...] = (
    "scratch",
    "dent",
    "misalignment",
    "missing_component",
    "solder_bridge",
    "crack",
    "discoloration",
    "label_error",
)

PARTS: tuple[str, ...] = (
    "remote_casing",
    "button_panel",
    "pcb_main",
    "battery_cover",
    "display_lens",
    "label_sticker",
)

SEVERITIES: tuple[str, ...] = ("low", "medium", "high", "critical")

# Words that signal a safety risk. Any of these makes an incident critical.
SAFETY_TERMS: tuple[str, ...] = (
    "battery swelling",
    "burn smell",
    "overheating",
    "sharp edge",
    "exposed wire",
)

# Words that signal the product does not work. These make an incident at least high.
FUNCTIONAL_TERMS: tuple[str, ...] = (
    "does not power on",
    "button not working",
    "no response",
    "short circuit",
    "intermittent",
)


def severity_from_rules(description: str, qty_affected: int) -> str:
    """The severity matrix from SOP-015, written as code.

    critical: any safety term
    high:     a functional failure, or 50+ units affected
    medium:   10-49 units, cosmetic only
    low:      under 10 units, cosmetic only
    """
    text = description.lower()
    if any(term in text for term in SAFETY_TERMS):
        return "critical"
    if any(term in text for term in FUNCTIONAL_TERMS) or qty_affected >= 50:
        return "high"
    if qty_affected >= 10:
        return "medium"
    return "low"


def should_escalate(severity: str) -> bool:
    return severity in ("high", "critical")
