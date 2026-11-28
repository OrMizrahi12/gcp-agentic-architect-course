#!/usr/bin/env python3
"""Vector Search 1.0 vs Agent Retrieval architectural comparison & query helper.

Demonstrates the exact Vector Search 1.0 pipeline:
  1. Generate dense + sparse (TF-IDF/BM25) embeddings externally
  2. Upload JSONL to Cloud Storage & build MatchingEngineIndex (TREE_AH / ScaNN)
  3. Provision MatchingEngineIndexEndpoint (public or VPC/PSC) & deploy VMs
  4. Query HybridQuery(dense, sparse, rrf_ranking_alpha=0.5) -> IDs ONLY
  5. Hydrate raw text from a separate database & call Ranking API separately

Supports:
  --show-flow   : Prints the 5-step pipeline, ID-only hydration demo, and
                  side-by-side responsibility/cost comparison (<= 76 chars).
  --live-query  : Queries an existing pre-warmed Vector Search 1.0 IndexEndpoint
                  (avoids stalling 20-45 min during live lab capture).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DOCS_FILE = HERE / "kestrel_catalog_docs.json"


def load_docs_map(path: Path = DOCS_FILE) -> dict[str, dict[str, Any]]:
    docs = json.loads(path.read_text(encoding="utf-8"))
    return {d["doc_id"]: d for d in docs}


def build_sparse_vector(text: str, vocab_size: int = 50000) -> dict[str, list[Any]]:
    """Build deterministic Vector Search 1.0 sparse_embedding (dimensions/values)."""
    tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
    counts = Counter(tokens)
    buckets: dict[int, float] = {}
    for tok, tf in counts.items():
        dim = int(hashlib.sha256(tok.encode("utf-8")).hexdigest()[:8], 16) % vocab_size
        idf_boost = 2.5 if (re.search(r"\d", tok) and "-" in tok) else 1.0
        weight = round((1.0 + math.log(tf)) * idf_boost, 4)
        buckets[dim] = round(buckets.get(dim, 0.0) + weight, 4)
    ordered = sorted(buckets.items())
    return {
        "dimensions": [d for d, _ in ordered],
        "values": [v for _, v in ordered],
    }


def simulate_vs1_find_neighbors(
    query: str,
    docs_map: dict[str, dict[str, Any]],
    alpha: float = 0.5,
) -> list[dict[str, Any]]:
    """Return Vector Search 1.0 MatchNeighbor shape (ID + distances, NO text)."""
    q_sparse = build_sparse_vector(query)
    q_dims = dict(zip(q_sparse["dimensions"], q_sparse["values"]))
    rows: list[dict[str, Any]] = []
    for doc_id, doc in docs_map.items():
        d_sparse = build_sparse_vector(
            f"{doc['code']} {doc['title']} {doc['summary']} {doc['body']}"
        )
        d_dims = dict(zip(d_sparse["dimensions"], d_sparse["values"]))
        sparse_dot = sum(v * d_dims.get(dim, 0.0) for dim, v in q_dims.items())
        # Simple deterministic dense proxy
        dense_sim = 0.72 if "cold" in doc["category"] or "incident" in doc["category"] else 0.41
        combined = alpha * dense_sim + (1.0 - alpha) * min(1.0, sparse_dot / 10.0)
        rows.append(
            {
                "id": doc_id,
                "distance": round(dense_sim, 4),
                "sparse_distance": round(sparse_dot, 4),
                "alpha_score": round(combined, 4),
            }
        )
    rows.sort(key=lambda r: (-r["alpha_score"], r["id"]))
    return rows[:3]


def hydrate_from_doc_store(
    neighbors: list[dict[str, Any]],
    docs_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Step 5 in Vector Search 1.0: look up text separately by neighbor.id."""
    hydrated: list[dict[str, Any]] = []
    for item in neighbors:
        doc = docs_map.get(item["id"], {})
        hydrated.append(
            {
                "id": item["id"],
                "distance": item["distance"],
                "sparse_distance": item["sparse_distance"],
                "code": doc.get("code", "UNKNOWN"),
                "title": doc.get("title", "<missing in external DB>"),
            }
        )
    return hydrated


def print_flow_comparison(query: str) -> None:
    docs_map = load_docs_map()
    raw_neighbors = simulate_vs1_find_neighbors(query, docs_map, alpha=0.5)
    hydrated = hydrate_from_doc_store(raw_neighbors, docs_map)

    bar = "-" * 74
    print(bar)
    print("VECTOR SEARCH 1.0 (ANN Index-as-a-Service) -- 5 Pieces YOU Manage")
    print(bar)
    print("  1. External embedder : dense (text-embedding-005) + sparse (TF-IDF/BM25)")
    print("  2. MatchingEngineIndex: TREE_AH (ScaNN), GCS JSONL, SHARD_SIZE_SMALL")
    print("  3. IndexEndpoint VMs : always-on e2-standard-2 ($0.094/hr ~$68/mo/node)")
    print("     * Initial deploy takes 20-30 min; minReplicaCount >= 2 for SLA!")
    print("  4. HybridQuery(alpha): returns ID + distance + sparse_distance ONLY")
    print("  5. External hydration: second lookup in Firestore/Cloud SQL + Rank API")
    print(bar)
    print(f"Step 4 raw MatchNeighbor (IDs only, NO text) for: {query[:20]}...")
    for n in raw_neighbors:
        print(
            f"  id={n['id']:<26} dense={n['distance']:.3f} sparse={n['sparse_distance']:.3f}"
        )
    print("Step 5 after external document-DB lookup:")
    for h in hydrated:
        print(f"  {h['id']:<22} [{h['code']:<17}] {h['title'][:30]}")
    print(bar)
    print(f"{'Responsibility':<20} {'Vector Search 1.0':<26} {'Agent Retrieval':<26}")
    print(bar)
    matrix = [
        ("Primary resource", "Index + IndexEndpoint", "Collection + DataObjects"),
        ("Embeddings", "BYOE (you run embedder)", "Auto-embed OR BYOE"),
        ("Raw text payload", "Separate DB (IDs only)", "Unified in DataObject"),
        ("Keyword search", "Sparse vectors (TF-IDF)", "Built-in TextSearch"),
        ("RRF + Reranking", "alpha RRF + ext RankAPI", "Native RRF + VertexRanker"),
        ("Serving VMs", "Always-on 24/7 VMs", "KNN usage / optional ANN"),
        ("Cleanup order", "undeploy->ep->index", "delete indexes->coll"),
    ]
    for k, v1, v2 in matrix:
        print(f"{k:<20} {v1:<26} {v2:<26}")
    print(bar)


def run_live_vs1_query(
    project: str,
    location: str,
    endpoint_id: str,
    deployed_index_id: str,
    query: str,
) -> None:
    """Query a pre-deployed Vector Search 1.0 IndexEndpoint via HybridQuery."""
    from google.cloud import aiplatform  # type: ignore
    from google.cloud.aiplatform.matching_engine.matching_engine_index_endpoint import (  # type: ignore
        HybridQuery,
    )

    aiplatform.init(project=project, location=location)
    endpoint = aiplatform.MatchingEngineIndexEndpoint(index_endpoint_name=endpoint_id)
    sparse = build_sparse_vector(query)
    # Note: In production, pass the 768-d dense vector from text-embedding-005.
    hq = HybridQuery(
        sparse_embedding_dimensions=sparse["dimensions"],
        sparse_embedding_values=sparse["values"],
        rrf_ranking_alpha=0.0,
    )
    resp = endpoint.find_neighbors(
        deployed_index_id=deployed_index_id,
        queries=[hq],
        num_neighbors=3,
    )
    docs_map = load_docs_map()
    raw = [
        {
            "id": str(n.id),
            "distance": round(float(n.distance or 0.0), 4),
            "sparse_distance": round(float(n.sparse_distance or 0.0), 4),
        }
        for n in (resp[0] if resp else [])
    ]
    print("LIVE Vector Search 1.0 raw MatchNeighbor (IDs only):")
    for n in raw:
        print(f"  id={n['id']:<26} dense={n['distance']:.3f} sparse={n['sparse_distance']:.3f}")
    print("Hydrated from local Kestrel catalog:")
    for h in hydrate_from_doc_store(raw, docs_map):
        print(f"  {h['id']:<22} [{h['code']:<17}] {h['title'][:30]}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Vector Search 1.0 comparison helper")
    parser.add_argument("--show-flow", action="store_true", help="Print VS 1.0 vs AR comparison")
    parser.add_argument("--live-query", action="store_true", help="Query a pre-deployed VS 1.0 endpoint")
    parser.add_argument(
        "--query",
        default="ERR-409-COLDCHAIN parcel KC-88412 recovery",
    )
    parser.add_argument("--project", default=os.environ.get("PROJECT_ID", "kestrel-paa-lab"))
    parser.add_argument("--location", default=os.environ.get("LOCATION", "us-central1"))
    parser.add_argument("--endpoint-id", default=os.environ.get("VS1_INDEX_ENDPOINT_ID", ""))
    parser.add_argument("--deployed-index-id", default=os.environ.get("VS1_DEPLOYED_INDEX_ID", ""))
    args = parser.parse_args()

    if args.live_query:
        if not args.endpoint_id or not args.deployed_index_id:
            print("Set VS1_INDEX_ENDPOINT_ID and VS1_DEPLOYED_INDEX_ID for --live-query.")
            return 2
        run_live_vs1_query(
            args.project,
            args.location,
            args.endpoint_id,
            args.deployed_index_id,
            args.query,
        )
        return 0

    print_flow_comparison(args.query)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
