# Code provenance

Research snapshot label: `KG-RAG phase3`.
Source SHA-256: `8608f5caa9f267d3ca155768d2e13d2dbfafa825de6fc9aab56f91d1e2a84269`.

| Original component | Original lines | Public component |
|---|---:|---|
| `extract_used_evidence_keys` | 252–262 | `core.py` |
| `stable_uid` | 271–285 | `core.py` |
| `normalize_uid` | 288–308 | `core.py` |
| `EvidenceFormatterConfig` | 614–622 | `core.py` |
| `EvidenceFormatter` | 625–763 | `core.py` |
| `_safe_json_dumps` | 835–839 | `core.py` |
| `simple_tokenize` | 987–988 | `core.py` |
| `GraphManager.get_batch_incident_edges` | 1219–1268 | `core.py`, class renamed where appropriate |
| `LexicalRetriever` | 2775–2889 | `core.py` |
| `VectorRetriever.search_with_scores` | 2975–3017 | `core.py`, class renamed where appropriate |
| `AdvancedGraphRAG._call_llm` | 5021–5025 | `core.py`, class renamed where appropriate |
| `AdvancedGraphRAG._repair_ekey_citations` | 5040–5052 | `core.py`, class renamed where appropriate |
| `AdvancedGraphRAG.search_hybrid` | 5083–5130 | `core.py`, class renamed where appropriate |

## Adaptations

- The methods listed above were extracted from the research source using the Python AST.
- The vector search method is retained; its surrounding adapter supplies normalized arrays through an injected client and rejects malformed/zero vectors.
- The Neo4j driver executes the original graph query. The offline driver filters the fixture edges by incident ID.
- The orchestration script, fixture clients, input validation, output packaging and tests were prepared for this release.
- The sample graph takes the form of pre-extracted synthetic triples.
- The offline fixture supplies a hand-authored answer and vectors.
