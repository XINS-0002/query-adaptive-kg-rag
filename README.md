# Query-Adaptive KG-RAG for Aviation Incident Analysis

**English** · [简体中文](README.zh-CN.md)

### From a question to an answer you can trace back to graph evidence

A research query pipeline for aviation incident analysis, built from my original KG-RAG code. It combines **hybrid retrieval, incident-linked graph evidence and source-linked answers** in one inspectable workflow.

**Start here:** [Example answer and evidence](examples/expected_report.md) · [Complete run output](examples/expected_run.json) · [Code provenance](docs/provenance.md)

## See the result first

**Question**

> What contributed to the wrong turn, and how did the crew respond?

**Answer**

> An ambiguous taxi route instruction contributed to the wrong turn **[E1]**. The crew then stopped and requested clarification **[E2]**.

Every citation can be followed to a graph edge and a source location:

| Citation | Graph evidence | Stable evidence ID | Source |
|---|---|---|---|
| E1 | Ambiguous instruction → contributed to → wrong turn | `DEMO-001#T001` | Synthetic note 01, sentence 1 |
| E2 | Wrong turn → was followed by → stopping and requesting clarification | `DEMO-001#T002` | Synthetic note 01, sentence 2 |

The [full output](examples/expected_run.json) retains the ranked incidents, retrieved edges, evidence map, raw answer, expanded citation IDs and check results.

> **About this example:** the incidents, small vectors and model response are hand-authored test fixtures. The original ranking, graph-query interface, evidence-formatting and citation-repair code executes around them.

![DEMO-001 offline example showing the question, answer, and how E1 and E2 link to knowledge graph triples and source sentences](docs/demo-001-evidence.png)

## How the pieces connect

```mermaid
flowchart TB
    Q[Question] --> V[Vector similarity]
    Q --> B[BM25 keyword search]
    D[Incident documents] --> V
    D --> B
    V --> R[Reciprocal rank fusion]
    B --> R
    R --> G[Retrieve graph edges for selected incidents]
    S[Pre-extracted graph snapshot] --> G
    G --> E[Build evidence pack with source locations]
    E --> A[Answer with E-key citations]
    A --> C[Expand citations to stable evidence IDs]
    C --> O[Answer, evidence map and traceability checks]
```

The pipeline takes incident documents and a pre-extracted graph snapshot as inputs.

| Stage | What runs | What you can inspect |
|---|---|---|
| Validate input | Check entity/relation types, unique triple IDs and provenance fields | Fictional schema and graph in `examples/case.json` |
| Retrieve incidents | Combine vector similarity and BM25 using reciprocal rank fusion | Ranked incident IDs and scores |
| Retrieve graph evidence | Request edges belonging to the selected incidents | Source/target entities, relations, incident and triple IDs |
| Build an evidence pack | Assign E-keys while retaining stable IDs and source locations | Evidence lines and the complete evidence map |
| Generate and trace | Obtain an answer and expand E-keys into evidence IDs | Raw answer, repaired answer and cited keys |
| Check the result | Check whether citations resolve and evidence has provenance | Citation resolution and source coverage |

## Run it with one command

Use Python 3.10 or newer. From the repository root:

```sh
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```sh
# macOS / Linux
source .venv/bin/activate
```

Install and run:

```sh
python -m pip install -e .
python run_demo.py
```

The default run needs **no API key, model download or database**. It writes two files:

| File | Purpose |
|---|---|
| `outputs/demo/report.md` | Readable question → answer → evidence walkthrough |
| `outputs/demo/run.json` | Complete intermediate data and check results |

The committed [example report](examples/expected_report.md) and [example JSON](examples/expected_run.json) let you review the same result without installing anything.

## What comes from the research implementation

The repository retains these components from my research source:

- **Retrieval:** BM25 ranking, vector ranking and reciprocal rank fusion.
- **Graph access:** the parameterized incident-edge Cypher query, with an injected driver.
- **Evidence representation:** `EvidenceFormatter`, stable evidence identity and source fields.
- **Answer handling:** the LLM-call method and deterministic citation-ID expansion.

The single-entry orchestration, explicit fixture clients, input validation and output packaging were added to make this public subset reproducible. See [provenance and adaptations](docs/provenance.md).

## Offline and live execution

| Mode | Embeddings and answer | Graph backend |
|---|---|---|
| **Offline (default)** | Hand-authored fixtures for the example question | JSON graph snapshot |
| **Live** | OpenAI API | JSON graph snapshot |
| **Live + Neo4j** | OpenAI API | Existing Neo4j graph via the research query |

Use the supplied question in offline mode. For a custom question, use live mode with `--question`.

<details>
<summary><strong>Configure optional live execution</strong></summary>

Install the optional clients:

```sh
python -m pip install -e ".[live]"
```

Export `OPENAI_API_KEY` in your shell, then run:

```sh
python run_demo.py --mode live
```

API calls may incur charges. The default models are `text-embedding-3-large` and `gpt-5-mini`; override them with `EMBEDDING_MODEL` and `ANSWER_MODEL`.

For an existing Neo4j graph with the expected schema, also export `NEO4J_URI`, `NEO4J_USER` and `NEO4J_PASSWORD`:

```sh
python run_demo.py --mode live --graph-backend neo4j
```

This entry point does not ingest data into Neo4j or automatically load `.env` files. Keep credentials outside the repository. `.env.example` contains variable names and empty credential fields only.

</details>

## Repository structure

```text
run_demo.py                    Single entry point
src/evidencekg/
  core.py                      Extracted research components
  pipeline.py                  Orchestration and backend adapters
examples/
  case.json                    Fictional input and offline fixtures
  expected_run.json            Complete expected intermediate output
  expected_report.md           Readable example result
tests/                         Core and pipeline checks
docs/provenance.md             Source mapping and adaptation notes
```

## Verification

```sh
python -m unittest discover -s tests -v
```

The test suite covers retrieval, citation resolution, schema validation and graph access. The GitHub Actions workflow is configured to run the test suite and offline demo.

[License](LICENSE)
