"""Paths and settings. Override with environment variables."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.getenv("QAGENT_ROOT", Path(__file__).resolve().parents[2]))
DATA_DIR = ROOT / "data"
SOP_DIR = DATA_DIR / "sops"
DB_PATH = Path(os.getenv("QAGENT_DB", DATA_DIR / "defects.db"))
ONTOLOGY_PATH = DATA_DIR / "ontology.ttl"
GOLDEN_PATH = DATA_DIR / "golden_cases.jsonl"
RETRIEVAL_QUESTIONS_PATH = DATA_DIR / "retrieval_questions.jsonl"
RESULTS_DIR = ROOT / "results"

# Shared secret the MCP tool servers expect. The client wrapper attaches it automatically.
# Demo only: a production deployment would use the MCP transport's OAuth support instead.
TOOL_TOKEN = os.getenv("QAGENT_TOOL_TOKEN", "dev-token")
