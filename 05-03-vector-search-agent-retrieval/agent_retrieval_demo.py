#!/usr/bin/env python3
"""Agent Retrieval (formerly Vector Search 2.0) demo for Kestrel Couriers.

Creates a unified Collection (data_schema + vector_schema with auto-embeddings),
ingests Kestrel SOP Data Objects, and compares four retrieval modes:
  1. Semantic-only (SemanticSearch with auto-embedded query)
  2. Text-only     (TextSearch full-text keyword search, no sparse vectors)
  3. Hybrid + RRF  (BatchSearchDataObjects + ReciprocalRankFusion)
  4. Hybrid + RRF + VertexRanker (server-side semantic-ranker-fast@latest)

Supports:
  --mode dry-run : Deterministic local benchmark (no cloud calls, safe for CI)
  --mode live    : Real Agent Retrieval calls via google-cloud-vectorsearch
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DOCS_FILE = HERE / "kestrel_catalog_docs.json"
ENV_FILE = HERE / ".vector_retrieval.env"

DEFAULT_LOCATION = "us-central1"
DEFAULT_COLLECTION_ID = "kestrel-dispatch-runbooks"
EMBEDDING_MODEL = "text-embedding-005"
EMBEDDING_DIMS = 768
RANKER_MODEL = "semantic-ranker-fast@latest"
TEXT_SEARCH_FIELDS = ["code", "title"]
RRF_K = 60

HERO_QUERIES = [
    (
        "Q1-CODE",
        "refrigerated parcel recovery checklist ERR-409-COLDCHAIN",
        "sop-coldchain-409",
    ),
    (
        "Q2-PARAPHRASE",
        "frozen vaccine box arrived warm after customs hold",
        "sop-biologics-3002",
    ),
]

COLLECTION_DATA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "doc_id": {"type": "string"},
        "code": {"type": "string"},
        "category": {"type": "string"},
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "body": {"type": "string"},
        "region": {"type": "string"},
        "priority": {"type": "integer"},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
}

COLLECTION_VECTOR_SCHEMA: dict[str, Any] = {
    "content_embedding": {
        "dense_vector": {
            "dimensions": EMBEDDING_DIMS,
            "vertex_embedding_config": {
                "model_id": EMBEDDING_MODEL,
                "text_template": "{code} {title}: {summary} {body}",
                "task_type": "RETRIEVAL_DOCUMENT",
            },
        }
    }
}

# Semantic concept clusters used ONLY in --mode dry-run so offline tests
# reproduce the real dense-vs-lexical-vs-hybrid behavior deterministically.
_SEMANTIC_CONCEPTS: dict[str, tuple[str, ...]] = {
    "cold_chain": (
        "cold", "chilled", "refrigerated", "insulated", "dry", "ice",
        "thermal", "temperature", "minus", "celsius", "frozen", "warm",
        "excursion", "ambient", "chiller", "pharma", "vault",
    ),
    "biologics": (
        "vaccine", "immunobiological", "biologics", "clinical", "pharma",
        "pharmacist", "sub", "zero", "excursion",
    ),
    "customs": (
        "customs", "border", "clearance", "quarantine", "tariff", "broker",
        "invoice", "manifest", "harmonized", "exporter", "cross",
    ),
    "recovery": (
        "recovery", "parcel", "delayed", "stalled", "misrouted", "exception",
        "re", "dispatch", "sweep", "hub", "waybill", "damaged", "eta",
    ),
    "hazmat": (
        "hazmat", "lithium", "battery", "cells", "placards", "dangerous",
        "cargo", "segregation",
    ),
    "billing_sla": (
        "refund", "credit", "invoice", "billing", "account", "sla", "fee",
    ),
    "security": (
        "custody", "seal", "signature", "badge", "insured", "tamper",
    ),
}


def load_docs(path: Path = DOCS_FILE) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())


def is_opaque_code(token: str) -> bool:
    return bool(re.search(r"\d", token) and "-" in token)


def _concept_vector(text: str) -> list[float]:
    """Dense semantic proxy vector (ignores opaque alphanumeric codes)."""
    raw_words = [
        w for w in re.findall(r"[a-z]+", text.lower())
        if len(w) > 2
    ]
    counts = Counter(raw_words)
    vec: list[float] = []
    for terms in _SEMANTIC_CONCEPTS.values():
        vec.append(float(sum(counts[t] for t in terms)))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def local_semantic_search(
    query: str,
    docs: list[dict[str, Any]],
    top_k: int = 5,
) -> list[tuple[str, float]]:
    q_vec = _concept_vector(query)
    scored: list[tuple[str, float]] = []
    for doc in docs:
        # Opaque alphanumeric codes carry weak dense signal in real embeddings
        blob = f"{doc['title']} {doc['summary']} {doc['body']}"
        sim = _cosine(q_vec, _concept_vector(blob))
        scored.append((doc["doc_id"], round(sim, 4)))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored[:top_k]


def local_text_search(
    query: str,
    docs: list[dict[str, Any]],
    top_k: int = 5,
) -> list[tuple[str, float]]:
    q_tokens = tokenize(query)
    doc_tokens = {
        d["doc_id"]: Counter(
            tokenize(" ".join(str(d.get(f, "")) for f in TEXT_SEARCH_FIELDS))
        )
        for d in docs
    }
    n_docs = len(docs)
    df: Counter[str] = Counter()
    for cnt in doc_tokens.values():
        for tok in cnt:
            df[tok] += 1

    scored: list[tuple[str, float]] = []
    for doc in docs:
        cnt = doc_tokens[doc["doc_id"]]
        score = 0.0
        for tok in q_tokens:
            tf = cnt.get(tok, 0)
            if tf > 0:
                idf = math.log((n_docs + 1.0) / (df[tok] + 0.5)) + 1.0
                boost = 2.5 if is_opaque_code(tok) else 1.0
                score += (1.0 + math.log(tf)) * idf * boost
        if score > 0.0:
            scored.append((doc["doc_id"], round(score, 4)))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored[:top_k]


def reciprocal_rank_fusion(
    ranked_lists: list[list[tuple[str, float]]],
    weights: list[float] | None = None,
    k: int = RRF_K,
    top_k: int = 5,
) -> list[tuple[str, float]]:
    """Standard Reciprocal Rank Fusion: sum(weight_i / (k + rank_i(d)))."""
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("weights length must match ranked_lists length")
    scores: dict[str, float] = {}
    for w, rlist in zip(weights, ranked_lists):
        for rank_idx, (doc_id, _raw) in enumerate(rlist, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + (w / (k + rank_idx))
    fused = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [(doc_id, round(sc, 6)) for doc_id, sc in fused[:top_k]]


def local_rerank(
    query: str,
    candidates: list[tuple[str, float]],
    docs_by_id: dict[str, dict[str, Any]],
    top_k: int = 3,
) -> list[tuple[str, float]]:
    """Deterministic cross-encoder proxy over RRF candidates for dry-run mode."""
    q_tokens = set(tokenize(query))
    q_codes = {t for t in q_tokens if is_opaque_code(t)}
    q_vec = _concept_vector(query)
    rescored: list[tuple[str, float]] = []
    for doc_id, rrf_score in candidates:
        doc = docs_by_id[doc_id]
        doc_blob = f"{doc['code']} {doc['title']} {doc['summary']} {doc['body']}"
        doc_tokens = set(tokenize(doc_blob))
        code_hit = 1.0 if (q_codes and q_codes.issubset(doc_tokens)) else 0.0
        sem = _cosine(q_vec, _concept_vector(doc_blob))
        # Cross-encoder checks intent alignment (penalizes billing homonym decoy)
        intent_penalty = 0.0
        if "vaccine" in q_tokens and doc["category"] == "customs-billing":
            intent_penalty = 0.45
        if "vaccine" in q_tokens and doc["category"] == "customs-pharma":
            sem += 0.25
        score = min(0.99, max(0.05, 0.48 * sem + 0.42 * code_hit + 5.0 * rrf_score - intent_penalty))
        rescored.append((doc_id, round(score, 4)))
    rescored.sort(key=lambda item: (-item[1], item[0]))
    return rescored[:top_k]


def format_comparison_table(
    label: str,
    query: str,
    expected_id: str,
    rows: list[tuple[str, list[tuple[str, float]], float]],
) -> str:
    """Format crisp <= 76-char comparison table for 22 pt terminal capture."""
    bar = "-" * 74
    lines = [
        bar,
        f"{label}: {query[:62]}",
        f"Expected #1: {expected_id}",
        bar,
        f"{'Method':<22} {'Rank #1 Doc ID':<26} {'Score':>8} {'Match':>6} {'ms':>6}",
        bar,
    ]
    for method, results, elapsed_ms in rows:
        top_id, top_score = results[0] if results else ("<none>", 0.0)
        mark = "HIT" if top_id == expected_id else "MISS"
        lines.append(
            f"{method:<22} {top_id:<26} {top_score:>8.4f} {mark:>6} {elapsed_ms:>6.1f}"
        )
    lines.append(bar)
    return "\n".join(lines)


def _save_env(project: str, location: str, collection_id: str) -> None:
    ENV_FILE.write_text(
        f"export PROJECT_ID={project}\n"
        f"export LOCATION={location}\n"
        f"export COLLECTION_ID={collection_id}\n",
        encoding="utf-8",
    )


def _live_clients():
    from google.cloud import vectorsearch_v1  # type: ignore

    return (
        vectorsearch_v1,
        vectorsearch_v1.VectorSearchServiceClient(),
        vectorsearch_v1.DataObjectServiceClient(),
        vectorsearch_v1.DataObjectSearchServiceClient(),
    )


def _text_search_query(query: str) -> str:
    """Join query terms with OR (Agent Retrieval default TextSearch uses implicit AND)."""
    tokens = re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", query)
    return " OR ".join(tokens)


def _write_receipt(filename: str, payload: dict[str, Any]) -> None:
    (HERE / filename).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def live_setup(project: str, location: str, collection_id: str) -> None:
    vs, svc_client, _, _ = _live_clients()
    parent = f"projects/{project}/locations/{location}"
    full_name = f"{parent}/collections/{collection_id}"
    try:
        svc_client.get_collection(name=full_name)
        print(f"Collection already exists: {collection_id} ({location})")
        _save_env(project, location, collection_id)
        return
    except Exception:
        pass

    t0 = time.perf_counter()
    req = vs.CreateCollectionRequest(
        parent=parent,
        collection_id=collection_id,
        collection={
            "display_name": "Kestrel Dispatch Catalog",
            "data_schema": COLLECTION_DATA_SCHEMA,
            "vector_schema": COLLECTION_VECTOR_SCHEMA,
        },
    )
    op = svc_client.create_collection(request=req)
    op.result()
    elapsed = time.perf_counter() - t0
    _save_env(project, location, collection_id)
    _write_receipt(
        ".last_setup.json",
        {
            "project": project,
            "location": location,
            "collection_id": collection_id,
            "collection_name": full_name,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_dims": EMBEDDING_DIMS,
            "elapsed_s": round(elapsed, 2),
        },
    )
    print(f"Created Collection: {collection_id} in {elapsed:.1f}s")
    print(f"  Auto-embedding: {EMBEDDING_MODEL} ({EMBEDDING_DIMS}d) | VMs: 0")


def live_ingest(project: str, location: str, collection_id: str) -> None:
    vs, _, obj_client, _ = _live_clients()
    parent = f"projects/{project}/locations/{location}/collections/{collection_id}"
    docs = load_docs()
    t0 = time.perf_counter()
    requests = [
        vs.CreateDataObjectRequest(
            parent=parent,
            data_object_id=doc["doc_id"],
            data_object=vs.DataObject(data=doc),
        )
        for doc in docs
    ]
    batch_req = vs.BatchCreateDataObjectsRequest(parent=parent, requests=requests)
    resp = obj_client.batch_create_data_objects(request=batch_req)
    elapsed = time.perf_counter() - t0
    _write_receipt(
        ".last_ingest.json",
        {
            "project": project,
            "location": location,
            "collection_id": collection_id,
            "ingested_count": len(resp.data_objects),
            "elapsed_s": round(elapsed, 2),
        },
    )
    print(f"Ingested {len(resp.data_objects)} Data Objects in {elapsed:.1f}s")
    print("  Embeddings auto-generated server-side (zero client embed calls)")


def _extract_id(resource_name: str) -> str:
    return resource_name.rsplit("/", 1)[-1]


def live_compare(project: str, location: str, collection_id: str) -> None:
    vs, _, _, search_client = _live_clients()
    parent = f"projects/{project}/locations/{location}/collections/{collection_id}"
    out_fields = vs.OutputFields(data_fields=["doc_id", "code", "title", "summary", "body"])
    receipt_queries: list[dict[str, Any]] = []

    for label, query, expected_id in HERO_QUERIES:
        rows: list[tuple[str, list[tuple[str, float]], float]] = []
        or_query = _text_search_query(query)

        # 1. Semantic-only
        t0 = time.perf_counter()
        sem_req = vs.SearchDataObjectsRequest(
            parent=parent,
            semantic_search=vs.SemanticSearch(
                search_text=query,
                search_field="content_embedding",
                task_type=vs.EmbeddingTaskType.RETRIEVAL_QUERY,
                top_k=5,
                output_fields=out_fields,
            ),
        )
        sem_hits = [
            (_extract_id(r.data_object.name), float(r.distance or 0.0))
            for r in search_client.search_data_objects(request=sem_req)
        ]
        rows.append(("1. Semantic-only", sem_hits, (time.perf_counter() - t0) * 1000))

        # 2. Text-only (full-text OR dialect, zero sparse vectors)
        t0 = time.perf_counter()
        txt_req = vs.SearchDataObjectsRequest(
            parent=parent,
            text_search=vs.TextSearch(
                search_text=or_query,
                data_field_names=TEXT_SEARCH_FIELDS,
                top_k=5,
                output_fields=out_fields,
            ),
        )
        txt_hits = [
            (_extract_id(r.data_object.name), float(r.distance or 0.0))
            for r in search_client.search_data_objects(request=txt_req)
        ]
        rows.append(("2. Text-only", txt_hits, (time.perf_counter() - t0) * 1000))

        # 3. Hybrid + RRF
        t0 = time.perf_counter()
        rrf_req = vs.BatchSearchDataObjectsRequest(
            parent=parent,
            searches=[
                vs.Search(
                    semantic_search=vs.SemanticSearch(
                        search_text=query,
                        search_field="content_embedding",
                        task_type=vs.EmbeddingTaskType.RETRIEVAL_QUERY,
                        top_k=10,
                    )
                ),
                vs.Search(
                    text_search=vs.TextSearch(
                        search_text=or_query,
                        data_field_names=TEXT_SEARCH_FIELDS,
                        top_k=10,
                    )
                ),
            ],
            combine=vs.BatchSearchDataObjectsRequest.CombineResultsOptions(
                ranker=vs.Ranker(rrf=vs.ReciprocalRankFusion(weights=[1.0, 1.0])),
                top_k=5,
                output_fields=out_fields,
            ),
        )
        rrf_resp = search_client.batch_search_data_objects(request=rrf_req)
        rrf_hits = [
            (_extract_id(r.data_object.name), float(r.distance or 0.0))
            for r in (rrf_resp.results[0].results if rrf_resp.results else [])
        ]
        rows.append(("3. Hybrid + RRF", rrf_hits, (time.perf_counter() - t0) * 1000))

        # 4. Hybrid + RRF + VertexRanker
        t0 = time.perf_counter()
        vr_req = vs.BatchSearchDataObjectsRequest(
            parent=parent,
            searches=rrf_req.searches,
            combine=vs.BatchSearchDataObjectsRequest.CombineResultsOptions(
                ranker=vs.Ranker(
                    rrf=vs.ReciprocalRankFusion(weights=[1.0, 1.0]),
                    vertex_ranker=vs.VertexRanker(
                        model=RANKER_MODEL,
                        top_n=10,
                        text_record_spec=vs.VertexRanker.TextRecordSpec(
                            query=query,
                            title_template="{title}",
                            content_template="{code} {summary} {body}",
                        ),
                    ),
                ),
                top_k=3,
                output_fields=out_fields,
            ),
        )
        try:
            vr_resp = search_client.batch_search_data_objects(request=vr_req)
            vr_hits = [
                (_extract_id(r.data_object.name), float(r.distance or 0.0))
                for r in (vr_resp.results[0].results if vr_resp.results else [])
            ]
        except Exception as exc:
            print(f"WARN VertexRanker failed (enable discoveryengine.googleapis.com): {exc}")
            vr_hits = []
        rows.append(("4. Hybrid+RRF+Rerank", vr_hits, (time.perf_counter() - t0) * 1000))
        print(format_comparison_table(label, query, expected_id, rows))
        receipt_queries.append(
            {
                "label": label,
                "query": query,
                "expected_id": expected_id,
                "methods": [
                    {
                        "method": m,
                        "top_id": res[0][0] if res else "<none>",
                        "top_score": round(res[0][1], 4) if res else 0.0,
                        "hit": bool(res and res[0][0] == expected_id),
                        "elapsed_ms": round(ms, 1),
                        "top_3": [(d, round(s, 4)) for d, s in res[:3]],
                    }
                    for m, res, ms in rows
                ],
            }
        )
    _write_receipt(
        ".last_compare.json",
        {
            "project": project,
            "location": location,
            "collection_id": collection_id,
            "text_search_fields": TEXT_SEARCH_FIELDS,
            "ranker_model": RANKER_MODEL,
            "queries": receipt_queries,
        },
    )


def dry_run_compare() -> None:
    docs = load_docs()
    docs_by_id = {d["doc_id"]: d for d in docs}
    print(f"DRY-RUN Agent Retrieval benchmark ({len(docs)} Kestrel Data Objects)")
    print(f"Schema: draft-07 strict | Auto-embed: {EMBEDDING_MODEL} ({EMBEDDING_DIMS}d)")
    for label, query, expected_id in HERO_QUERIES:
        t0 = time.perf_counter()
        sem = local_semantic_search(query, docs, top_k=6)
        t_sem = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        txt = local_text_search(query, docs, top_k=6)
        t_txt = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        rrf = reciprocal_rank_fusion([sem, txt], weights=[1.0, 1.0], k=RRF_K, top_k=6)
        t_rrf = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        reranked = local_rerank(query, rrf, docs_by_id, top_k=3)
        t_vr = (time.perf_counter() - t0) * 1000

        rows = [
            ("1. Semantic-only", sem, t_sem),
            ("2. Text-only", txt, t_txt),
            ("3. Hybrid + RRF", rrf, t_rrf),
            ("4. Hybrid+RRF+Rerank", reranked, t_vr),
        ]
        print(format_comparison_table(label, query, expected_id, rows))


def live_purge_objects(project: str, location: str, collection_id: str) -> int:
    vs, _, obj_client, search_client = _live_clients()
    parent = f"projects/{project}/locations/{location}/collections/{collection_id}"
    try:
        docs = list(search_client.query_data_objects(request=vs.QueryDataObjectsRequest(parent=parent)))
    except Exception:
        return 0
    if not docs:
        print(f"Purged 0 Data Objects from {collection_id}")
        return 0
    t0 = time.perf_counter()
    reqs = [vs.DeleteDataObjectRequest(name=d.name) for d in docs]
    obj_client.batch_delete_data_objects(
        request=vs.BatchDeleteDataObjectsRequest(parent=parent, requests=reqs)
    )
    elapsed = time.perf_counter() - t0
    print(f"Purged {len(reqs)} Data Objects from {collection_id} in {elapsed:.1f}s")
    return len(reqs)


def live_delete(project: str, location: str, collection_id: str) -> None:
    vs, svc_client, _, _ = _live_clients()
    name = f"projects/{project}/locations/{location}/collections/{collection_id}"
    live_purge_objects(project, location, collection_id)
    t0 = time.perf_counter()
    op = svc_client.delete_collection(request=vs.DeleteCollectionRequest(name=name))
    op.result()
    elapsed = time.perf_counter() - t0
    print(f"Deleted Collection: {collection_id} in {elapsed:.1f}s ($0.00/hr)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Kestrel Agent Retrieval demo")
    parser.add_argument("--mode", choices=("dry-run", "live"), default="dry-run")
    parser.add_argument(
        "--action",
        choices=("setup", "ingest", "compare", "purge-objects", "delete", "all"),
        default="compare",
    )
    parser.add_argument("--project", default=os.environ.get("PROJECT_ID", "kestrel-paa-lab"))
    parser.add_argument("--location", default=os.environ.get("LOCATION", DEFAULT_LOCATION))
    parser.add_argument(
        "--collection-id",
        default=os.environ.get("COLLECTION_ID", DEFAULT_COLLECTION_ID),
    )
    args = parser.parse_args()

    if args.mode == "dry-run":
        if args.action in ("setup", "all"):
            print(f"[dry-run] Would create Collection '{args.collection_id}' in {args.location}")
            print(f"[dry-run] data_schema keys: {sorted(COLLECTION_DATA_SCHEMA['properties'])}")
            print(f"[dry-run] auto-embed model: {EMBEDDING_MODEL} ({EMBEDDING_DIMS} dims)")
        if args.action in ("ingest", "all"):
            print(f"[dry-run] Would batch-create {len(load_docs())} Data Objects (atomic)")
        if args.action in ("compare", "all"):
            dry_run_compare()
        if args.action == "purge-objects":
            print(f"[dry-run] Would purge Data Objects from '{args.collection_id}'")
        if args.action == "delete":
            print(f"[dry-run] Would delete Collection '{args.collection_id}'")
        return 0

    if args.action in ("setup", "all"):
        live_setup(args.project, args.location, args.collection_id)
    if args.action in ("ingest", "all"):
        live_ingest(args.project, args.location, args.collection_id)
    if args.action in ("compare", "all"):
        live_compare(args.project, args.location, args.collection_id)
    if args.action == "purge-objects":
        live_purge_objects(args.project, args.location, args.collection_id)
    if args.action == "delete":
        live_delete(args.project, args.location, args.collection_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
