from __future__ import annotations
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

_EKEY_RE = re.compile(r"\bE\d+\b")

def extract_used_evidence_keys(answer_text: str) -> List[str]:
    if not answer_text:
        return []
    keys = _EKEY_RE.findall(answer_text)
    seen = set()
    out = []
    for k in keys:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out

def stable_uid(*parts: str) -> str:
    """Generate a stable, reproducible UID token.
    - Normalizes whitespace and casing
    - Uses SHA-256 truncated to 16 hex chars for compactness
    """
    norm_parts = []
    for p in parts:
        if p is None:
            continue
        s = str(p).strip().lower()
        s = re.sub('\\s+', ' ', s)
        if s:
            norm_parts.append(s)
    payload = '||'.join(norm_parts) if norm_parts else ''
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]

def normalize_uid(v: Any) -> Optional[str]:
    """Normalize evidence_map values into a UID string."""
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    if isinstance(v, dict):
        for kk in ('uid', 'UID', 'evidence_uid', 'tid', 'TID'):
            x = v.get(kk)
            if isinstance(x, str) and x.strip():
                return x.strip()
        return None
    try:
        x = getattr(v, 'uid', None)
        if isinstance(x, str) and x.strip():
            return x.strip()
    except Exception:
        pass
    s = str(v).strip()
    return s if s else None

def _safe_json_dumps(x: Any) -> str:
    try:
        return json.dumps(x, ensure_ascii=False)
    except Exception:
        return str(x)

def simple_tokenize(text: str) -> List[str]:
    return [t for t in re.findall('[a-z0-9]+', (text or '').lower()) if t]

class LexicalRetriever:
    """Incident level cohort selection via lexical BM25 search.

    API:
      add_docs(docs): each doc must have {'incident_id': ..., 'text': ...}
      search(query, top_k): returns list of docs ranked by BM25 score
    """

    def __init__(self):
        self.docs: List[Dict[str, Any]] = []
        self.postings: Dict[str, List[int]] = {}
        self.doc_tf: List[Dict[str, int]] = []
        self.doc_len: List[int] = []
        self.avg_doc_len: float = 0.0
        self.idf: Dict[str, float] = {}
        self.k1 = 1.5
        self.b = 0.75

    def _tokenize(self, text: str) -> List[str]:
        return [t for t in re.findall('[a-z0-9]+', (text or '').lower()) if t]

    def _build_index(self) -> None:
        self.postings.clear()
        self.doc_tf.clear()
        self.doc_len.clear()
        self.idf.clear()
        self.avg_doc_len = 0.0
        N = len(self.docs)
        if N == 0:
            return
        df: Dict[str, int] = {}
        for doc_id, doc in enumerate(self.docs):
            toks = self._tokenize(doc.get('text', ''))
            tf: Dict[str, int] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            self.doc_tf.append(tf)
            self.doc_len.append(len(toks))
            for t in tf.keys():
                self.postings.setdefault(t, []).append(doc_id)
                df[t] = df.get(t, 0) + 1
        self.avg_doc_len = float(np.mean(self.doc_len)) if self.doc_len else 1.0
        avg_len = self.avg_doc_len if self.avg_doc_len > 0 else 1.0
        for t, dft in df.items():
            self.idf[t] = float(np.log((N - dft + 0.5) / (dft + 0.5) + 1.0))
        self.avg_doc_len = avg_len

    def add_docs(self, docs: List[Dict[str, Any]]) -> None:
        docs = docs or []
        if not docs:
            return
        self.docs.extend(docs)
        self._build_index()

    def search(self, query: str, top_k: int=10) -> List[Dict[str, Any]]:
        if not self.docs:
            return []
        q = (query or '').strip()
        if not q:
            return []
        qtoks = self._tokenize(q)
        if not qtoks:
            return []
        qset = []
        seen = set()
        for t in qtoks:
            if t not in seen:
                seen.add(t)
                qset.append(t)
        cand: set = set()
        for t in qset:
            for doc_id in self.postings.get(t, []):
                cand.add(doc_id)
        if not cand:
            return []
        scores: Dict[int, float] = {}
        avg_len = self.avg_doc_len if self.avg_doc_len > 0 else 1.0
        for doc_id in cand:
            tf = self.doc_tf[doc_id]
            dl = self.doc_len[doc_id] if doc_id < len(self.doc_len) else 0
            dl = max(1, int(dl))
            s = 0.0
            for t in qset:
                idf = self.idf.get(t)
                if idf is None:
                    continue
                f = tf.get(t, 0)
                if f <= 0:
                    continue
                denom = f + self.k1 * (1.0 - self.b + self.b * (dl / avg_len))
                s += idf * (f * (self.k1 + 1.0) / denom)
            if s > 0:
                scores[doc_id] = s
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:max(1, int(top_k))]
        out: List[Dict[str, Any]] = []
        for doc_id, sc in ranked:
            d = dict(self.docs[doc_id])
            d['_bm25_score'] = float(sc)
            out.append(d)
        return out

@dataclass
class EvidenceFormatterConfig:
    max_lines: int = 300
    prefer_relation_text: bool = True
    include_phase: bool = True
    include_time: bool = True
    include_data: bool = True
    include_source: bool = True
    include_confidence: bool = True
    include_triple_id: bool = True

class EvidenceFormatter:

    def __init__(self, config: EvidenceFormatterConfig):
        self.config = config

    def _stable_uid(self, e: Dict[str, Any]) -> str:
        """Generate a stable UID for an evidence edge.
    
        Priority:
        1) If triple_id exists, use "<incident_id>#<triple_id>".
        2) Else sha1 over normalized key fields, truncated to 12 hex chars: "<incident_id>#<sha1[:12]>".
        """
        incident_id = (e.get('incident_id') or '').strip() or 'UNKNOWN'
        triple_id = e.get('triple_id')
        if triple_id is not None and str(triple_id).strip():
            return f'{incident_id}#{str(triple_id).strip()}'

        def norm(x: Any) -> str:
            if x is None:
                return ''
            s = str(x).strip().lower()
            return re.sub('\\s+', ' ', s)
        payload = '|'.join([norm(incident_id), norm(e.get('source_id') or e.get('source')), norm(e.get('rel_type') or e.get('relation_text') or e.get('relation')), norm(e.get('target_id') or e.get('target')), norm(e.get('temporal_phase')), norm(e.get('temporal_timestamp')), norm(e.get('provenance_chapter')), norm(e.get('relation_text'))])
        h = hashlib.sha1(payload.encode('utf-8')).hexdigest()[:12]
        return f'{incident_id}#{h}'
        return f'EV_{h}'

    def format_edges(self, edges: List[Dict[str, Any]], *, key_prefix: str='E', start_index: int=1) -> Tuple[List[str], Dict[str, Dict[str, Any]]]:
        out: List[str] = []
        emap: Dict[str, Dict[str, Any]] = {}
        edges = edges or []
        if not edges:
            return (out, emap)

        def _score(e: Dict[str, Any]) -> float:
            base = 0.0
            try:
                base = float(e.get('confidence_score') or 0.0)
            except Exception:
                base = 0.0
            if not base:
                try:
                    base = float(e.get('provenance_confidence') or 0.0)
                except Exception:
                    base = 0.0
            if e.get('inferred') is True:
                base -= 0.05
            return base
        edges_sorted = sorted(edges, key=lambda e: (-_score(e), str(e.get('provenance_chapter') or ''), str(e.get('temporal_phase') or '')))
        max_lines = max(1, int(self.config.max_lines or 300))
        i = 0
        for e in edges_sorted[:max_lines]:
            s = (e.get('source') or e.get('source_id') or '').strip()
            t = (e.get('target') or e.get('target_id') or '').strip()
            if not s or not t:
                continue
            rel = None
            if self.config.prefer_relation_text:
                rel = (e.get('relation_text') or '').strip() or None
            if not rel:
                rel = (e.get('final_label') or e.get('rel_type') or e.get('relation') or '').strip()
            incident_id = str(e.get('incident_id') or '').strip()
            uid = self._stable_uid(e)
            i += 1
            key = f'{key_prefix}{start_index + i - 1}'
            parts: List[str] = []
            parts.append(f'[{key}] [UID:{uid}]')
            if incident_id:
                parts.append(f'(incident_id={incident_id})')
            parts.append(f'{s} -> {rel} -> {t}')
            if self.config.include_phase and e.get('temporal_phase'):
                parts.append(f"[Phase: {e.get('temporal_phase')}]")
            if self.config.include_time and e.get('temporal_timestamp'):
                parts.append(f"[Time: {e.get('temporal_timestamp')}]")
            if self.config.include_data and e.get('quantitative'):
                parts.append(f"[Data: {_safe_json_dumps(e.get('quantitative'))}]")
            if self.config.include_source and e.get('provenance_chapter'):
                parts.append(f"(Src: {e.get('provenance_chapter')})")
            if self.config.include_confidence and e.get('provenance_confidence'):
                parts.append(f"(Conf: {e.get('provenance_confidence')})")
            if self.config.include_triple_id and e.get('triple_id'):
                parts.append(f"(TID: {e.get('triple_id')})")
            line = ' '.join([p for p in parts if p])
            out.append(line)
            emap[key] = {'uid': uid, 'incident_id': incident_id, 'triple_id': e.get('triple_id'), 'source': e.get('source'), 'source_id': e.get('source_id'), 'source_class': e.get('source_class'), 'rel_type': e.get('rel_type'), 'relation_text': e.get('relation_text'), 'final_label': e.get('final_label'), 'target': e.get('target'), 'target_id': e.get('target_id'), 'target_class': e.get('target_class'), 'temporal_phase': e.get('temporal_phase'), 'temporal_timestamp': e.get('temporal_timestamp'), 'provenance_chapter': e.get('provenance_chapter'), 'provenance_category': e.get('provenance_category'), 'provenance_confidence': e.get('provenance_confidence'), 'confidence_score': e.get('confidence_score'), 'status': e.get('status'), 'inferred': e.get('inferred'), 'causality_role': e.get('causality_role'), 'causal_category': e.get('causal_category'), 'quantitative': e.get('quantitative')}
        return (out, emap)

class VectorRetriever:
    """Lightweight adapter; ranking method below is retained from the research code."""
    def __init__(self, docs, client, model):
        self.docs = docs
        self.client = client
        self.model = model
        self.use_reranker = False
        self.reranker = None
        self._X = self._embed([d["text"] for d in docs])

    def _embed(self, texts):
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        response = self.client.embeddings.create(model=self.model, input=texts)
        raw = np.array([item.embedding for item in response.data], dtype=np.float32)
        if raw.ndim != 2 or raw.shape[0] != len(texts) or not np.isfinite(raw).all():
            raise ValueError("Invalid embedding response")
        norms = np.linalg.norm(raw, axis=1, keepdims=True)
        if (norms <= 0).any():
            raise ValueError("Zero embedding vector")
        return raw / norms

    def search_with_scores(self, query: str, top_k: int=10, use_rerank: Optional[bool]=None) -> List[Dict[str, Any]]:
        """
            Search with vector similarity scores.
            
            Args:
                query: Search query
                top_k: Number of results to return
                use_rerank: Override reranker usage (None = use self.use_reranker)
            
            Returns:
                List of documents with '_score' (and optionally 'rerank_score')
            """
        if not self.docs or self._X is None or self._X.size == 0:
            return []
        q = (query or '').strip()
        if not q:
            return []
        should_rerank = use_rerank if use_rerank is not None else self.use_reranker
        should_rerank = should_rerank and self.reranker and self.reranker.enabled
        candidate_pool_size = top_k * 5 if should_rerank else top_k * 3
        qv = self._embed([q])[0]
        sims = self._X @ qv
        idx = np.argsort(-sims)
        candidates: List[Dict[str, Any]] = []
        for j in idx[:max(1, candidate_pool_size)]:
            d = self.docs[int(j)]
            candidates.append({'_score': float(sims[int(j)]), **d})
        candidates.sort(key=lambda x: (-x.get('_score', 0.0), str(x.get('incident_id') or '')))
        if should_rerank:
            candidates = self.reranker.rerank(query, candidates, top_k=None, text_key='text')
            candidates.sort(key=lambda x: x.get('rerank_score', x.get('_score', 0.0)), reverse=True)
        return candidates[:top_k]

class ResearchGraphStore:
    """The research Cypher retrieval method, with an injected driver."""
    def __init__(self, driver):
        self.driver = driver

    def get_batch_incident_edges(self, incident_ids: List[str], limit_per_incident_guard: int=500) -> List[Dict[str, Any]]:
        if not incident_ids:
            return []
        global_limit = len(incident_ids) * limit_per_incident_guard
        cypher = '\n        MATCH (s:Entity)-[r]->(t:Entity)\n        WHERE r.incident_id IN $iids\n        RETURN\n            s.id AS source_id,\n            s.name AS source,\n            s.class AS source_class,\n\n            type(r) AS rel_type,\n            coalesce(r.original_text, r.relation_text) AS relation_text,\n            r.final_label AS final_label,\n\n            t.id AS target_id,\n            t.name AS target,\n            t.class AS target_class,\n\n            r.incident_id AS incident_id,  // 必须返回 ID 以便分组\n            r.triple_id AS triple_id,\n            r.provenance_chapter AS provenance_chapter,\n            r.provenance_category AS provenance_category,\n            r.provenance_confidence AS provenance_confidence,\n            r.temporal_phase AS temporal_phase,\n            r.temporal_timestamp AS temporal_timestamp,\n\n            r.quantitative_json AS quantitative_json,\n            r.causality_explanation AS causality_explanation,\n            r.causality_role AS causality_role,\n            r.status AS status,\n            r.inferred AS inferred,\n            r.confidence_score AS confidence_score,\n            id(r) AS neo4j_rel_id\n        ORDER BY\n            r.incident_id, \n            coalesce(r.confidence_score, 0.0) DESC\n        LIMIT $global_limit\n        '
        with self.driver.session() as session:
            clean_ids = list(set([str(i).strip() for i in incident_ids if str(i).strip()]))
            result = session.run(cypher, iids=clean_ids, global_limit=global_limit)
            return [r.data() for r in result]

class ResearchQueryEngine:
    """Research hybrid ranking, generation and deterministic citation expansion."""
    def __init__(self, documents, client, embedding_model, answer_model):
        self.retriever = VectorRetriever(documents, client, embedding_model)
        self.lexical_retriever = LexicalRetriever()
        self.lexical_retriever.add_docs(documents)
        self.reranker = None
        self._openai = client
        self.model_name = answer_model
        self.last_evidence_map = {}

    def search_hybrid(self, query: str, top_k: int=10) -> List[Dict[str, Any]]:
        """
            Hybrid search using both vector and lexical retrievers, followed by optional reranking.
            
            Process:
              1. Vector search (semantic)
              2. Lexical search (keyword)
              3. RRF (Reciprocal Rank Fusion)
              4. Reranking (Cross-Encoder, if enabled)
            """
        use_rerank = self.reranker and self.reranker.enabled
        pool_multiplier = 5 if use_rerank else 2
        vec_hits = self.retriever.search_with_scores(query, top_k=top_k * pool_multiplier, use_rerank=False)
        lex_hits = self.lexical_retriever.search(query, top_k=top_k * pool_multiplier)
        k_const = 60
        scores: Dict[str, float] = {}
        meta_map: Dict[str, Dict[str, Any]] = {}

        def process(hits):
            for rank, item in enumerate(hits):
                iid = item.get('incident_id')
                if not iid:
                    continue
                if iid not in meta_map:
                    meta_map[iid] = item
                scores[iid] = scores.get(iid, 0.0) + 1.0 / (k_const + rank + 1)
        process(vec_hits)
        process(lex_hits)
        sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        candidate_size = top_k * 3 if use_rerank else top_k
        candidates = []
        for iid in sorted_ids[:candidate_size]:
            hit = meta_map[iid]
            hit['_score'] = scores[iid]
            candidates.append(hit)
        if use_rerank:
            candidates = self.reranker.rerank(query, candidates, top_k=None, text_key='text')
            candidates.sort(key=lambda x: x.get('rerank_score', x.get('_score', 0.0)), reverse=True)
        return candidates[:top_k]

    def _call_llm(self, prompt: str) -> str:
        rsp = self._openai.chat.completions.create(model=self.model_name, messages=[{'role': 'user', 'content': prompt}])
        return (rsp.choices[0].message.content or '').strip()

    def _repair_ekey_citations(self, answer: str) -> str:
        evidence_map = getattr(self, 'last_evidence_map', {}) or {}
        if not answer or not evidence_map:
            return answer

        def repl(m: re.Match) -> str:
            key = m.group(1)
            uid = normalize_uid(evidence_map.get(key))
            if not uid:
                return m.group(0)
            return f'[{key}] [UID:{uid}]'
        return re.sub('\\[(E\\d+)\\](?!\\s*\\[UID:[^\\]]+\\])', repl, answer)

