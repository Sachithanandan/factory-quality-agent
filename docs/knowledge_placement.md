# Where each piece of knowledge lives: ontology, RAG index or prompt

Every fact the agent needs goes in exactly one place. The rule of thumb:

| Put it in | When the fact is | Because |
|---|---|---|
| **Ontology** (`data/ontology.ttl`) | an exact relationship that must never be guessed | SPARQL returns it with certainty, and it is cheap to audit and update |
| **RAG index** (`data/sops/`) | long, wordy, changes over time, only some of it is relevant per question | retrieval sends only the relevant text, and documents can be edited without touching code |
| **Prompt** (`src/qagent/prompts.py`) | short, stable and needed on every single call | it costs a few tokens and removes a retrieval step that could miss |

## Decision log

| Fact | Placement | Reasoning |
|---|---|---|
| Which SOP handles each defect type (scratch → SOP-001, ...) | Ontology | A wrong SOP is a compliance error. It is a 1-to-1 mapping, so it should be looked up, not inferred. |
| High and critical incidents must follow SOP-018 (escalation); critical also SOP-016 (line stop) | Ontology | A hard rule. The agent fetches these SOPs even when search misses them. |
| Which parts a defect type usually affects | Ontology | Structured, small, useful for filtering and analytics. |
| SOP procedures, steps, tolerances, tools to use | RAG | Long text, edited by the quality team, and only 1-3 SOPs matter per incident. |
| Symptoms that describe each defect | RAG (SOP "Scope" sections) | Fuzzy language: exactly what similarity search is good at. |
| Severity matrix (critical / high / medium / low rules) | Prompt | Four lines, needed for every classification, rarely changes. Also mirrored in `domain.py` for tests. |
| Allowed defect types and output schema | Prompt + pydantic schema | The model needs them every call, and the schema validates them. |
| Past incident history for a part | Database (MCP tool) | Live, changing data: query it, never copy it into prompts or the index. |

## Open questions to review

- Should part-handling SOPs (SOP-009 to SOP-014) become mandatory citations when a defect is on that part? Currently they are optional context.
- If the severity matrix grows past a few lines (customer-specific rules), move it to the ontology as rules instead of prompt text.
