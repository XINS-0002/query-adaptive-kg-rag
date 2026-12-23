from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
from .core import EvidenceFormatter, EvidenceFormatterConfig, ResearchGraphStore, ResearchQueryEngine, extract_used_evidence_keys

class FixtureClient:
    """Explicit test double. Never described as a real API result."""
    def __init__(self, case):
        self.case = case
        self.calls = {"embedding": 0, "generation": 0}
        self.embeddings = SimpleNamespace(create=self.embed)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
    def embed(self, *, model, input):
        self.calls["embedding"] += 1
        vectors = {d["text"]: v for d, v in zip(self.case["documents"], self.case["offline_fixture"]["document_vectors"])}
        vectors[self.case["question"]] = self.case["offline_fixture"]["query_vector"]
        if any(t not in vectors for t in input):
            raise ValueError("Offline fixture does not contain this input; use live mode for new questions")
        return SimpleNamespace(data=[SimpleNamespace(embedding=vectors[t]) for t in input])
    def complete(self, *, model, messages):
        self.calls["generation"] += 1
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.case["offline_fixture"]["answer"]))])

class FixtureSession:
    def __init__(self, triples): self.triples = triples
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def run(self, query, *, iids, global_limit):
        # This adapter filters JSON edges. It does not execute Cypher.
        return [SimpleNamespace(data=lambda e=e: dict(e)) for e in self.triples if e["incident_id"] in iids][:global_limit]

class FixtureDriver:
    def __init__(self, triples): self.triples = triples
    def session(self): return FixtureSession(self.triples)

def validate_case(case):
    required = {"incident_id", "triple_id", "source", "source_id", "source_class", "rel_type", "target", "target_id", "target_class", "provenance_chapter"}
    ids = set()
    docs = {d["incident_id"] for d in case["documents"]}
    for edge in case["triples"]:
        if not required.issubset(edge) or any(not str(edge[k]).strip() for k in required):
            raise ValueError("Triple is missing identity, schema or provenance fields")
        key = (edge["incident_id"], edge["triple_id"])
        if key in ids: raise ValueError("Duplicate triple identity")
        ids.add(key)
        if edge["incident_id"] not in docs: raise ValueError("Unknown incident identifier")
        if edge["source_class"] not in case["schema"]["entity_types"] or edge["target_class"] not in case["schema"]["entity_types"]:
            raise ValueError("Entity type is outside the demonstration schema")
        if edge["rel_type"] not in case["schema"]["relation_types"]:
            raise ValueError("Relation type is outside the demonstration schema")

def citation_checks(answer, evidence_map):
    keys = extract_used_evidence_keys(answer)
    unknown = [key for key in keys if key not in evidence_map]
    return {"cited_keys": keys, "unknown_keys": unknown,
            "all_citations_resolve": bool(keys) and not unknown,
            "all_evidence_has_source": bool(evidence_map) and all(e.get("provenance_chapter") for e in evidence_map.values()),
            "interpretation": "Structural traceability checks only; not answer faithfulness or paper benchmark metrics."}

def run_pipeline(case, *, mode="offline", graph_backend="fixture", question=None, client=None, driver=None, top_k=1):
    validate_case(case)
    if top_k < 1: raise ValueError("top_k must be positive")
    query = question or case["question"]
    if client is None:
        if mode == "offline": client = FixtureClient(case)
        else:
            if not os.getenv("OPENAI_API_KEY"): raise ValueError("OPENAI_API_KEY is required for live mode")
            from openai import OpenAI
            client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    owned_driver = None
    if driver is None:
        if graph_backend == "fixture": driver = FixtureDriver(case["triples"])
        else:
            required = ["NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"]
            if any(not os.getenv(k) for k in required): raise ValueError("Neo4j configuration is incomplete")
            from neo4j import GraphDatabase
            owned_driver = GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
            driver = owned_driver
    try:
        engine = ResearchQueryEngine(case["documents"], client, os.getenv("EMBEDDING_MODEL", "text-embedding-3-large"), os.getenv("ANSWER_MODEL", "gpt-5-mini"))
        hits = engine.search_hybrid(query, top_k=top_k)
        incident_ids = [h["incident_id"] for h in hits]
        edges = ResearchGraphStore(driver).get_batch_incident_edges(incident_ids)
        lines, evidence_map = EvidenceFormatter(EvidenceFormatterConfig()).format_edges(edges)
        engine.last_evidence_map = evidence_map
        prompt = "Answer using only the supplied evidence. Cite [E#] for supported claims. If evidence is insufficient, say so.\nQuestion: " + query + "\nEvidence:\n" + "\n".join(lines)
        raw = engine._call_llm(prompt) if lines else "Insufficient evidence."
        answer = engine._repair_ekey_citations(raw)
        result = {"mode": mode, "graph_backend": graph_backend,
                  "model_execution": "hand-authored test fixture" if mode == "offline" else "OpenAI API",
                  "query": query, "schema_validation": "passed", "input_documents": case["documents"],
                  "input_triples": case["triples"], "ranked_incidents": hits,
                  "retrieved_edges": edges, "evidence_lines": lines, "evidence_map": evidence_map,
                  "raw_answer": raw, "answer": answer,
                  "checks": citation_checks(answer, evidence_map)}
        return result
    finally:
        if owned_driver is not None: owned_driver.close()

def report(result):
    return "# Query pipeline example\n\n" + "Mode: " + result["mode"] + "; graph: " + result["graph_backend"] + "; model execution: " + result["model_execution"] + "\n\n## Question\n\n" + result["query"] + "\n\n## Answer with stable evidence IDs\n\n" + result["answer"] + "\n\n## Retrieved evidence\n\n" + "\n".join("- " + s for s in result["evidence_lines"]) + "\n\n## Checks\n\n```json\n" + json.dumps(result["checks"], indent=2) + "\n```\n"

def main():
    parser = argparse.ArgumentParser(description="Run the inspectable KG-RAG query pipeline")
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--graph-backend", choices=["fixture", "neo4j"], default="fixture")
    parser.add_argument("--case", type=Path, default=Path("examples/case.json"))
    parser.add_argument("--question")
    parser.add_argument("--top-k", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("outputs/demo"))
    args = parser.parse_args()
    if args.mode == "offline" and args.graph_backend != "fixture": parser.error("Use --mode live for an external graph")
    try:
        case = json.loads(args.case.read_text(encoding="utf-8"))
        result = run_pipeline(case, mode=args.mode, graph_backend=args.graph_backend, question=args.question, top_k=args.top_k)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "run.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        (args.output / "report.md").write_text(report(result), encoding="utf-8")
        print(report(result))
        return 0
    except Exception:
        # Avoid printing raw provider errors, request payloads, credentials or local paths.
        print("Pipeline failed. Check inputs and environment configuration; raw provider errors are not printed.")
        return 1
