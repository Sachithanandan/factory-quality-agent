# Factory Quality Agent

A **local, offline LLM agent** that triages manufacturing quality incidents. Given an incident ID, it reads the incident from a database, classifies the defect and its severity, finds the right standard operating procedures (SOPs), and drafts a grounded response: root cause, actions, SOP citations, and whether to escalate.

Built with **LangGraph** (agent workflow), **MCP** (tool servers), **RAG** (SOP search), an **RDF ontology** (exact rules), and an **evaluation harness** that runs in CI and blocks regressions when the model changes. Runs on a small local model (Qwen via Ollama). All data is synthetic.

## Architecture

```mermaid
flowchart LR
    A[load_incident] -->|ok| B[classify]
    A -->|tool error| H[needs_human]
    B -->|confidence >= 0.5| C[retrieve]
    B -->|low confidence / invalid output| H
    C --> D[draft + grounding check]
    D --> E((END))
    H --> E

    A -. MCP .-> DB[(defect-db server<br/>SQLite)]
    C -. MCP .-> S[(sop-search server<br/>RAG over SOPs)]
    C -. SPARQL .-> O[(ontology.ttl)]
    B -. LLM .-> L[[Qwen via Ollama<br/>or stub in CI]]
    D -. LLM .-> L
```

| Node | What it does |
|---|---|
| `load_incident` | Calls the `get_incident` MCP tool. The QA label is never exposed to the agent. |
| `classify` | LLM returns defect type, severity, confidence. Output is parsed, repaired and validated with pydantic; invalid output is retried with the exact error. |
| *router* | Low confidence or failed output goes to `needs_human` instead of guessing. |
| `retrieve` | The ontology says which SOPs are mandatory (defect SOP, plus escalation for high/critical). RAG search finds the relevant ones. Mandatory SOPs the search missed are fetched directly. |
| `draft` | LLM drafts the response from the candidate SOPs only. A grounding check rejects citations to SOPs that were not retrieved and retries once. |

State is checkpointed per thread (`InMemorySaver`), so any run can be inspected afterwards.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python scripts/make_data.py           # regenerate the synthetic data (already committed)
pytest                                # 72 tests: tools, RAG, ontology, agent, golden cases
python -m qagent.cli INC-0042 --trace # run the agent on one incident (stub model)
```

### Run with a real local model

```bash
ollama pull qwen2.5:1.5b
python -m qagent.cli INC-0042 --llm ollama:qwen2.5:1.5b
python -m qagent.evaluation.run --llm ollama:qwen2.5:1.5b
```

Any OpenAI-compatible server works too, e.g. llama.cpp: `--llm openai:http://localhost:8080`.

### Run the MCP servers on their own

```bash
python -m qagent.tools.defect_db     # stdio MCP server: get_incident, search_incidents, defect_history
python -m qagent.tools.sop_search    # stdio MCP server: search_sops, get_sop
```

The agent talks to them in-process by default. `ToolClient(StdioServerParameters(...))` runs them as separate processes, exactly as an MCP host would (covered by a test).

## Tool layer (MCP)

`src/qagent/tools/client.py` wraps every MCP call with:
- **auth**: attaches the shared token; servers reject calls without it (`AUTH`). Demo only: production would use MCP's transport-level OAuth.
- **retries**: exponential backoff on `TRANSIENT` errors only; `AUTH`, `INVALID` and `NOT_FOUND` fail immediately.
- **failure handling**: every failure becomes a `ToolCallError` with a category, and every call is logged so evals can blame the tool layer when it is at fault.

## RAG: chunking and retriever comparison

`experiments/rag_compare.py` compares 5 chunking strategies × 5 retrievers on 30 retrieval questions. Full table: [`results/rag_results.md`](results/rag_results.md).

| Chunking | Retriever | Recall@1 | Recall@5 | MRR |
|---|---|---|---|---|
| **heading** | **dense, char n-gram** | **0.933** | **1.0** | **0.967** |
| whole document | dense, char n-gram | 0.9 | 1.0 | 0.95 |
| 80 words | hybrid BM25 + dense word | 0.9 | 1.0 | 0.942 |
| whole document | BM25 | 0.933 | 0.967 | 0.95 |
| heading | BM25 | 0.833 | 0.967 | 0.894 |

The default retriever uses the winner. The two offline embedders keep CI free of model downloads; on a laptop, add neural models to the same comparison:

```bash
pip install -e ".[neural]"
python experiments/rag_compare.py --embedders tfidf-char st:all-MiniLM-L6-v2 st:BAAI/bge-small-en-v1.5
```

Chroma is supported as a persistent store (`pip install -e ".[chroma]"`, `qagent.rag.store.ChromaStore`).

## Ontology

`data/ontology.ttl` holds the exact facts: defect → SOP, defect → affected parts, part → SOP, and severity → mandatory SOPs. Queried with SPARQL through rdflib (`src/qagent/ontology.py`). Why each fact lives in the ontology, the RAG index or the prompt: [`docs/knowledge_placement.md`](docs/knowledge_placement.md).

## Evaluation and the regression gate

40 golden cases (`data/golden_cases.jsonl`, 5 per defect type) are scored on:

| Metric | Meaning |
|---|---|
| `pass_rate` | everything below correct for the case |
| `defect_type_accuracy`, `severity_accuracy`, `escalation_accuracy` | decision quality |
| `required_sop_cited` | the defect's SOP is cited |
| `grounded_rate` | every cited SOP was actually retrieved |
| `first_try_valid_json` | no repair or retry needed (tracks model output quality) |

Every failed case is attributed to **agent**, **tool**, **retrieval** or **data** (e.g. a golden case that expects an SOP that does not exist).

CI (`.github/workflows/ci.yml`) runs the tests, then the eval with `--gate`: the build fails if any gated metric drops more than 2 points below `results/eval_baseline.json`. A second job proves the gate works by running a deliberately worse model release:

| Metric | Baseline (stub v1) | Degraded release (stub v0) |
|---|---|---|
| pass_rate | 1.00 | **0.33** |
| defect_type_accuracy | 1.00 | 0.75 |
| escalation_accuracy | 1.00 | 0.45 |
| required_sop_cited | 1.00 | 0.50 |
| first_try_valid_json | 0.70 | 0.70 |

Output: [`results/regression_demo.md`](results/regression_demo.md) (exit code 1, all 27 failures attributed to the agent).

> **Note on the stub model.** CI uses `StubLLM`, a deterministic rule-based stand-in, so evals are reproducible without a GPU. Its perfect baseline shows the pipeline works end to end, not model quality. It deliberately returns fenced JSON with trailing commas and missing fields on some inputs, which is why `first_try_valid_json` is 0.70: the repair and retry layer recovers every one of them. Run the eval with `--llm ollama:...` to measure a real model, then save that as the baseline.

## Project layout

```
src/qagent/
  agent.py            LangGraph workflow
  structured.py       JSON extraction, repair, validation and retry
  llm.py              Ollama, OpenAI-compatible and stub backends
  prompts.py          prompt templates (severity matrix lives here)
  ontology.py         SPARQL queries over data/ontology.ttl
  rag/                chunking, embedders, vector stores, retrievers
  tools/              MCP servers (defect_db, sop_search) and the client wrapper
  evaluation/         golden-case runner, metrics, attribution, regression gate
experiments/rag_compare.py
scripts/make_data.py  synthetic SOPs, incidents, ontology, golden and retrieval sets
tests/                72 tests
```
