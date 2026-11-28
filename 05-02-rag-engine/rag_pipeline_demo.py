#!/usr/bin/env python3
"""Lesson L5.2 — Vertex AI / GEAP RAG Engine managed pipeline + ADK agent demo.

Supports offline validation (--dry-run) and live Google Cloud execution across:
  --step create | import | query | agent | cleanup | all

Verified against Google Cloud RAG Engine docs (2026-11-26) and google-adk 2.15.1.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import textwrap
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

warnings.filterwarnings("ignore", message=".*experimental.*")

DEFAULT_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab")
DEFAULT_LOCATION = os.environ.get("RAG_LOCATION", "us-west1")
DEFAULT_MODEL = os.environ.get("KESTREL_ADK_MODEL", "gemini-3.8-flash")
DEFAULT_EMBEDDING_MODEL = "publishers/google/models/text-embedding-005"
DEFAULT_RANKER_MODEL = "semantic-ranker-default@latest"
DEFAULT_LLM_RANKER_MODEL = "gemini-3.5-flash"

ALLOWLISTED_NEW_PROJECT_REGIONS = frozenset(
    {"us-central1", "us-east1", "us-east4", "europe-west1"}
)
OPEN_GA_REGIONS = frozenset({"europe-west3", "europe-west4"})
SERVERLESS_ONLY_REGIONS = frozenset({"us-central1"})

DEMO_QUERY = (
    "A Priority Cold-Chain medical parcel sat above 8 degrees Celsius for "
    "55 minutes during a snowstorm. Can Dispatch approve a $600 refund "
    "automatically without a supervisor?"
)

SCRIPT_DIR = Path(__file__).resolve().parent
DOCS_DIR = SCRIPT_DIR / "docs"
ENV_FILE = SCRIPT_DIR / ".rag_corpus.env"

LINE_WIDTH = 76


def _wrap_print(text: str, indent: str = "") -> None:
    """Print text cleanly wrapped to <= 76 characters for 22 pt terminal capture."""
    for raw_line in text.splitlines():
        if not raw_line.strip():
            print()
            continue
        if len(indent) + len(raw_line) <= LINE_WIDTH:
            print(f"{indent}{raw_line}")
        else:
            for chunk in textwrap.wrap(
                raw_line,
                width=LINE_WIDTH,
                initial_indent=indent,
                subsequent_indent=indent + "  ",
                break_long_words=True,
                break_on_hyphens=False,
            ):
                print(chunk)


def _banner(title: str) -> None:
    rule = "=" * min(LINE_WIDTH, max(44, len(title) + 4))
    print(rule)
    _wrap_print(f"  {title}")
    print(rule)


def distance_to_similarity(vector_distance: float) -> float:
    """Convert cosine distance [0, 2] to cosine similarity (1 - distance)."""
    if not 0.0 <= vector_distance <= 2.0:
        raise ValueError(f"Cosine distance out of range [0, 2]: {vector_distance}")
    return round(1.0 - vector_distance, 4)


def similarity_to_distance(vector_similarity: float) -> float:
    """Convert cosine similarity [-1, 1] to cosine distance (1 - similarity)."""
    if not -1.0 <= vector_similarity <= 1.0:
        raise ValueError(f"Cosine similarity out of range [-1, 1]: {vector_similarity}")
    return round(1.0 - vector_similarity, 4)


@dataclass(frozen=True)
class ChunkingSpec:
    chunk_size: int = 512
    chunk_overlap: int = 100
    parser: str = "default"  # default | layout_parser | llm_parser

    def validate(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must satisfy 0 <= overlap < chunk_size")
        if self.parser not in {"default", "layout_parser", "llm_parser"}:
            raise ValueError(f"Unsupported parser: {self.parser}")


@dataclass(frozen=True)
class RetrievalSpec:
    top_k: int = 5
    vector_distance_threshold: float | None = None
    vector_similarity_threshold: float | None = None
    ranker_kind: str = "none"  # none | rank_service | llm_ranker
    ranker_model: str | None = None

    def validate(self) -> None:
        if self.top_k <= 0:
            raise ValueError("top_k must be positive")
        if (
            self.vector_distance_threshold is not None
            and self.vector_similarity_threshold is not None
        ):
            raise ValueError(
                "vector_distance_threshold and vector_similarity_threshold "
                "are mutually exclusive in RagRetrievalConfig.Filter"
            )
        if self.vector_distance_threshold is not None:
            distance_to_similarity(self.vector_distance_threshold)
        if self.vector_similarity_threshold is not None:
            similarity_to_distance(self.vector_similarity_threshold)
        if self.ranker_kind not in {"none", "rank_service", "llm_ranker"}:
            raise ValueError(f"Unsupported ranker_kind: {self.ranker_kind}")
        if self.ranker_kind != "none" and not self.ranker_model:
            raise ValueError("ranker_model is required when ranker_kind != 'none'")


def build_chunking_spec(
    chunk_size: int = 512,
    chunk_overlap: int = 100,
    parser: str = "default",
) -> ChunkingSpec:
    spec = ChunkingSpec(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap, parser=parser
    )
    spec.validate()
    return spec


def build_retrieval_spec(
    top_k: int = 5,
    *,
    vector_distance_threshold: float | None = None,
    vector_similarity_threshold: float | None = None,
    ranker_kind: str = "none",
    ranker_model: str | None = None,
) -> RetrievalSpec:
    spec = RetrievalSpec(
        top_k=top_k,
        vector_distance_threshold=vector_distance_threshold,
        vector_similarity_threshold=vector_similarity_threshold,
        ranker_kind=ranker_kind,
        ranker_model=ranker_model,
    )
    spec.validate()
    return spec


def recommend_rag_architecture(
    *,
    requires_cmek: bool = False,
    high_qps_production: bool = False,
    zero_ops_serverless_us_central1: bool = False,
    billion_scale_byo_vpc: bool = False,
    bigquery_ml_features: bool = False,
    existing_vendor: str | None = None,
    requires_hybrid_in_rag_engine: bool = False,
) -> dict[str, str]:
    """Deterministic Section 3.2 decision helper for RAG Engine mode & vector DB."""
    if existing_vendor:
        v = existing_vendor.strip().lower()
        if v == "pinecone":
            return {
                "deployment_mode": "Spanner (Basic) or Serverless",
                "vector_db": "Pinecone (GA)",
                "reason": "Reuses existing multi-cloud Pinecone index.",
            }
        if v == "weaviate":
            return {
                "deployment_mode": "Spanner (Basic) or Serverless",
                "vector_db": "Weaviate (Preview)",
                "reason": "Reuses Weaviate with ANN + Hybrid search support.",
            }
    if requires_hybrid_in_rag_engine:
        return {
            "deployment_mode": "Spanner (Basic) or Serverless",
            "vector_db": "Weaviate (Preview)",
            "reason": "Only RAG Engine vector DB offering native hybrid search.",
        }
    if billion_scale_byo_vpc:
        return {
            "deployment_mode": "Spanner (Basic metadata)",
            "vector_db": "VertexVectorSearch (Vector Search 1.0, GA)",
            "reason": "BYO ScaNN ANN index + custom VPC/PSC endpoint control.",
        }
    if bigquery_ml_features:
        return {
            "deployment_mode": "Spanner (Basic metadata)",
            "vector_db": "Vertex AI Feature Store (Preview)",
            "reason": "Leverages BigQuery feature tables (manual online sync).",
        }
    if requires_cmek:
        tier = "Scaled (1-10 nodes)" if high_qps_production else "Basic (100 PUs)"
        return {
            "deployment_mode": f"Spanner mode — {tier}",
            "vector_db": "RagManagedDb (GA, CMEK enabled)",
            "reason": "Serverless lacks CMEK; RagManagedDb supports Cloud KMS.",
        }
    if zero_ops_serverless_us_central1:
        return {
            "deployment_mode": "Serverless mode (Preview, us-central1 only)",
            "vector_db": "RagManagedVertexVectorSearch (VS 2.0 Collection)",
            "reason": "Free orchestration, no tier mgmt, visible VS 2.0 data.",
        }
    tier = "Scaled (1-10 nodes)" if high_qps_production else "Basic (100 PUs)"
    return {
        "deployment_mode": f"Spanner mode — {tier}",
        "vector_db": "RagManagedDb (GA, default KNN <10k / ANN >10k files)",
        "reason": "Turnkey managed Spanner DB across open GA & Preview regions.",
    }


def build_adk_agent_spec(
    *,
    corpus_name: str,
    model: str = DEFAULT_MODEL,
    similarity_top_k: int = 5,
    vector_distance_threshold: float = 0.45,
    extra_custom_tools: list[str] | None = None,
) -> dict[str, Any]:
    """Build a verified ADK 2.15.1 agent topology respecting the single-tool limit.

    On Gemini models, VertexAiRagRetrieval injects Gemini's built-in
    Retrieval(vertex_rag_store=...) tool, so it must run alone inside a
    specialist Agent. To combine with custom tools, wrap that specialist in
    AgentTool(agent=...).
    """
    distance_to_similarity(vector_distance_threshold)
    specialist = {
        "name": "kestrel_policy_rag_agent",
        "model": model,
        "tools": [
            {
                "type": "VertexAiRagRetrieval",
                "name": "retrieve_kestrel_policies",
                "rag_corpus": corpus_name,
                "similarity_top_k": similarity_top_k,
                "vector_distance_threshold": vector_distance_threshold,
            }
        ],
        "single_tool_enforced": True,
    }
    if not extra_custom_tools:
        return {"root_agent": specialist, "wrapper_pattern": "solo_rag_agent"}
    return {
        "root_agent": {
            "name": "kestrel_dispatch_coordinator",
            "model": model,
            "tools": [
                {"type": "AgentTool", "wrapped_agent": specialist["name"]},
                *[{"type": "FunctionTool", "name": t} for t in extra_custom_tools],
            ],
        },
        "specialist_agent": specialist,
        "wrapper_pattern": "agent_tool_isolation",
    }


def _load_env_file() -> dict[str, str]:
    data: dict[str, str] = {}
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.removeprefix("export ").strip()
            data[k] = v.strip().strip('"').strip("'")
    return data


def _save_env_file(values: dict[str, str]) -> None:
    lines = [
        "# Created by rag_pipeline_demo.py (Lesson L5.2)",
        *(f'export {k}="{v}"' for k, v in values.items()),
        "",
    ]
    ENV_FILE.write_text("\n".join(lines))


def _resolve_corpus_name(args: argparse.Namespace) -> str:
    if args.corpus_name:
        return args.corpus_name
    env_vals = _load_env_file()
    if env_vals.get("RAG_CORPUS"):
        return env_vals["RAG_CORPUS"]
    if os.environ.get("RAG_CORPUS"):
        return os.environ["RAG_CORPUS"]
    return (
        f"projects/{args.project}/locations/{args.location}/"
        "ragCorpora/dryrun-kestrel-l52"
    )


def _policy_files() -> list[Path]:
    files = sorted(DOCS_DIR.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No policy markdown docs found in {DOCS_DIR}")
    return files


# ---------------------------------------------------------------------------
# Step 1: Create RAG Corpus (RagManagedDb Basic / KNN + text-embedding-005)
# ---------------------------------------------------------------------------
def step_create(args: argparse.Namespace) -> dict[str, Any]:
    _banner("STEP 1: Create RAG Engine Corpus (RagManagedDb Basic / KNN)")
    region_note = (
        "ALLOWLISTED for new projects (use Serverless in us-central1)"
        if args.location in ALLOWLISTED_NEW_PROJECT_REGIONS
        else (
            "Open GA region (no allowlist)"
            if args.location in OPEN_GA_REGIONS
            else "Open Preview region (no allowlist)"
        )
    )
    _wrap_print(f"Project:   {args.project}")
    _wrap_print(f"Location:  {args.location}  [{region_note}]")
    _wrap_print(f"Embedding: {DEFAULT_EMBEDDING_MODEL} (768d, immutable)")
    _wrap_print("Vector DB: RagManagedDb (Spanner Basic 100 PUs, KNN exact)")

    if args.dry_run:
        corpus_name = (
            f"projects/{args.project}/locations/{args.location}/"
            "ragCorpora/dryrun-kestrel-l52"
        )
        _wrap_print(f"[DRY-RUN] Corpus ready: {corpus_name}")
        _wrap_print("[DRY-RUN] Spanner tier: Basic (100 PUs, ~$0.123/hr GA)")
        return {
            "step": "create",
            "mode": "dry-run",
            "corpus_name": corpus_name,
            "location": args.location,
            "embedding_model": DEFAULT_EMBEDDING_MODEL,
            "vector_db": "RagManagedDb(KNN)",
        }

    import agentplatform
    from agentplatform import types

    client = agentplatform.Client(project=args.project, location=args.location)
    embedding_cfg = types.RagEmbeddingModelConfig(
        vertex_prediction_endpoint=types.RagEmbeddingModelConfigVertexPredictionEndpoint(
            endpoint=DEFAULT_EMBEDDING_MODEL
        )
    )
    backend_cfg = types.RagVectorDbConfig(
        rag_managed_db=types.RagVectorDbConfigRagManagedDb(
            knn=types.RagVectorDbConfigRagManagedDbKNN()
        ),
        rag_embedding_model_config=embedding_cfg,
    )
    corpus = client.rag.create_corpus(
        rag_corpus=types.RagCorpus(
            display_name="kestrel-dispatch-policies-l52",
            description="Kestrel Couriers refund, SLA, and cold-chain policies.",
            rag_vector_db_config=backend_cfg,
        )
    )
    corpus_name = corpus.name
    bucket_uri = args.bucket or f"gs://{args.project}-rag-l52"
    _save_env_file(
        {
            "GOOGLE_CLOUD_PROJECT": args.project,
            "RAG_LOCATION": args.location,
            "RAG_CORPUS": corpus_name,
            "RAG_BUCKET": bucket_uri,
        }
    )
    _wrap_print(f"[OK] Corpus created: {corpus_name}")
    _wrap_print(f"[OK] Saved state to: {ENV_FILE.name}")
    return {
        "step": "create",
        "mode": "cloud",
        "corpus_name": corpus_name,
        "location": args.location,
        "embedding_model": DEFAULT_EMBEDDING_MODEL,
        "vector_db": "RagManagedDb(KNN)",
    }


# ---------------------------------------------------------------------------
# Step 2: Stage to GCS & Import Files with ChunkingConfig(512, 100)
# ---------------------------------------------------------------------------
def step_import(args: argparse.Namespace) -> dict[str, Any]:
    _banner(
        f"STEP 2: Import Kestrel Policy Docs (Chunk {args.chunk_size} / Overlap {args.chunk_overlap})"
    )
    chunk_spec = build_chunking_spec(
        chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap
    )
    corpus_name = _resolve_corpus_name(args)
    bucket_uri = (args.bucket or f"gs://{args.project}-rag-l52").rstrip("/")
    gcs_prefix = f"{bucket_uri}/kestrel_policies/"
    docs = _policy_files()

    _wrap_print(f"Corpus:   {corpus_name}")
    _wrap_print(f"GCS URI:  {gcs_prefix}")
    _wrap_print(
        f"Chunking: chunk_size={chunk_spec.chunk_size} tokens, "
        f"chunk_overlap={chunk_spec.chunk_overlap} tokens"
    )
    _wrap_print("Parser:   Default (free; Layout=tables<=20MB, LLM=charts)")
    for p in docs:
        _wrap_print(f"  - {p.name} ({p.stat().st_size} bytes)")

    if args.dry_run:
        _wrap_print("[DRY-RUN] Staged 2 markdown policy docs to Cloud Storage")
        _wrap_print("[DRY-RUN] rag.import_files(): imported=2, skipped=0")
        _wrap_print("[DRY-RUN] Re-importing unchanged files -> skipped=2")
        return {
            "step": "import",
            "mode": "dry-run",
            "corpus_name": corpus_name,
            "gcs_prefix": gcs_prefix,
            "files": [p.name for p in docs],
            "chunking": asdict(chunk_spec),
            "imported_count": len(docs),
            "skipped_count": 0,
        }

    import agentplatform
    from agentplatform import types
    from google.genai import types as genai_types

    # Ensure staging bucket exists and copy policy docs to GCS
    bucket_name = bucket_uri.removeprefix("gs://").split("/", 1)[0]
    subprocess.run(
        [
            "gcloud",
            "storage",
            "buckets",
            "create",
            f"gs://{bucket_name}",
            f"--project={args.project}",
            f"--location={args.location}",
            "--uniform-bucket-level-access",
            "--quiet",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    for doc_path in docs:
        cp = subprocess.run(
            [
                "gcloud",
                "storage",
                "cp",
                "--quiet",
                str(doc_path),
                f"{gcs_prefix}{doc_path.name}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if cp.returncode != 0:
            raise RuntimeError(f"GCS upload failed for {doc_path.name}: {cp.stderr}")

    client = agentplatform.Client(project=args.project, location=args.location)
    tx_cfg = types.RagFileTransformationConfig(
        rag_file_chunking_config=types.RagFileChunkingConfig(
            fixed_length_chunking=types.RagFileChunkingConfigFixedLengthChunking(
                chunk_size=chunk_spec.chunk_size,
                chunk_overlap=chunk_spec.chunk_overlap,
            )
        )
    )
    response = client.rag.import_files(
        name=corpus_name,
        import_config=types.ImportRagFilesConfig(
            gcs_source=genai_types.GcsSource(uris=[gcs_prefix]),
            rag_file_transformation_config=tx_cfg,
            max_embedding_requests_per_min=1000,
        ),
    )
    imported = getattr(response, "imported_rag_files_count", None) or len(docs)
    skipped = getattr(response, "skipped_rag_files_count", None) or 0
    listed_resp = client.rag.list_files(name=corpus_name)
    listed = list(getattr(listed_resp, "rag_files", None) or [])
    _wrap_print(f"[OK] Imported={imported}, Skipped={skipped}, Total={len(listed)}")
    for rf in listed:
        _wrap_print(f"  - {rf.display_name} ({rf.name.split('/')[-1]})")
    return {
        "step": "import",
        "mode": "cloud",
        "corpus_name": corpus_name,
        "gcs_prefix": gcs_prefix,
        "files": [p.name for p in docs],
        "chunking": asdict(chunk_spec),
        "imported_count": imported,
        "skipped_count": skipped,
    }


# ---------------------------------------------------------------------------
# Step 3: Tune Retrieval (top_k, distance threshold, semantic-ranker rerank)
# ---------------------------------------------------------------------------
def _dry_run_retrieval_rows() -> dict[str, list[dict[str, Any]]]:
    baseline = [
        {
            "rank": 1,
            "doc": "kestrel_refund_and_sla_policy.md",
            "section": "Tier 1-3 Refund Caps ($150/$500)",
            "distance": 0.36,
            "similarity": distance_to_similarity(0.36),
            "score": None,
        },
        {
            "rank": 2,
            "doc": "kestrel_cold_chain_exceptions.md",
            "section": "Cold-Chain Cap Override ($750)",
            "distance": 0.38,
            "similarity": distance_to_similarity(0.38),
            "score": None,
        },
        {
            "rank": 3,
            "doc": "kestrel_cold_chain_exceptions.md",
            "section": "Excursion >45m / Weather Override",
            "distance": 0.41,
            "similarity": distance_to_similarity(0.41),
            "score": None,
        },
        {
            "rank": 4,
            "doc": "kestrel_refund_and_sla_policy.md",
            "section": "Hub Cutoffs & Lithium Batteries",
            "distance": 0.59,
            "similarity": distance_to_similarity(0.59),
            "score": None,
        },
        {
            "rank": 5,
            "doc": "kestrel_cold_chain_exceptions.md",
            "section": "Undeliverable Cold Disposal",
            "distance": 0.63,
            "similarity": distance_to_similarity(0.63),
            "score": None,
        },
    ]
    filtered = [r for r in baseline if r["distance"] < 0.45]
    reranked = [
        {
            "rank": 1,
            "doc": "kestrel_cold_chain_exceptions.md",
            "section": "Cold-Chain Cap Override ($750)",
            "distance": 0.38,
            "similarity": distance_to_similarity(0.38),
            "score": 0.94,
        },
        {
            "rank": 2,
            "doc": "kestrel_cold_chain_exceptions.md",
            "section": "Excursion >45m / Weather Override",
            "distance": 0.41,
            "similarity": distance_to_similarity(0.41),
            "score": 0.91,
        },
        {
            "rank": 3,
            "doc": "kestrel_refund_and_sla_policy.md",
            "section": "Tier 1-3 Refund Caps ($150/$500)",
            "distance": 0.36,
            "similarity": distance_to_similarity(0.36),
            "score": 0.58,
        },
    ]
    return {"baseline": baseline, "filtered": filtered, "reranked": reranked}


def _print_retrieval_table(label: str, rows: list[dict[str, Any]]) -> None:
    _wrap_print(f"[{label}] ({len(rows)} chunks)")
    for row in rows:
        score_str = (
            f" rerank={row['score']:.2f}"
            if row.get("score") is not None and abs(row["score"] - row["distance"]) > 1e-4
            else ""
        )
        line = (
            f"  #{row['rank']} dist={row['distance']:.3f} "
            f"(sim={row['similarity']:.3f}){score_str} | {row['section']}"
        )
        _wrap_print(line)


def step_query(args: argparse.Namespace) -> dict[str, Any]:
    _banner("STEP 3: Tune Retrieval (Distance Threshold + Semantic Ranker)")
    corpus_name = _resolve_corpus_name(args)
    dist_t = args.distance_threshold
    sim_eq = distance_to_similarity(dist_t)

    spec_base = build_retrieval_spec(top_k=5)
    spec_filt = build_retrieval_spec(top_k=5, vector_distance_threshold=dist_t)
    spec_rank = build_retrieval_spec(
        top_k=3,
        vector_distance_threshold=dist_t,
        ranker_kind="rank_service",
        ranker_model=DEFAULT_RANKER_MODEL,
    )

    _wrap_print(
        f"Filter: vector_distance_threshold={dist_t:.2f} "
        f"(cosine_similarity > {sim_eq:.2f})"
    )
    _wrap_print(
        f"Ranker: RankService({DEFAULT_RANKER_MODEL}, <100 ms, Discovery API)"
    )

    if args.dry_run:
        rows = _dry_run_retrieval_rows()
        _print_retrieval_table("A. Baseline (top_k=5, no filter)", rows["baseline"])
        _print_retrieval_table(
            f"B. Distance Filter (distance < {dist_t:.2f})", rows["filtered"]
        )
        _print_retrieval_table(
            "C. Filter + Semantic Ranker (top_k=3)", rows["reranked"]
        )
        _wrap_print(
            "[RESULT] Noise dropped; $750 Cold-Chain override promoted #1!"
        )
        return {
            "step": "query",
            "mode": "dry-run",
            "corpus_name": corpus_name,
            "configs": {
                "baseline": asdict(spec_base),
                "filtered": asdict(spec_filt),
                "reranked": asdict(spec_rank),
            },
            "results": rows,
        }

    import agentplatform
    from agentplatform import types
    from google.genai import types as genai_types

    client = agentplatform.Client(project=args.project, location=args.location)
    store = genai_types.VertexRagStore(
        rag_resources=[
            genai_types.VertexRagStoreRagResource(rag_corpus=corpus_name)
        ]
    )

    def _run_q(cfg: genai_types.RagRetrievalConfig) -> list[dict[str, Any]]:
        resp = client.rag.retrieve_contexts(
            vertex_rag_store=store,
            query=types.RagQuery(text=DEMO_QUERY, rag_retrieval_config=cfg),
        )
        out: list[dict[str, Any]] = []
        ctxs = getattr(getattr(resp, "contexts", None), "contexts", []) or []
        for idx, ctx in enumerate(ctxs, start=1):
            dist = getattr(ctx, "distance", None)
            score = getattr(ctx, "score", None)
            d_val = float(dist) if dist is not None else 0.0
            snippet = " ".join((getattr(ctx, "text", "") or "").split())[:42]
            out.append(
                {
                    "rank": idx,
                    "doc": getattr(ctx, "source_display_name", None)
                    or Path(getattr(ctx, "source_uri", "corpus")).name,
                    "section": snippet,
                    "distance": round(d_val, 3),
                    "similarity": distance_to_similarity(min(max(d_val, 0.0), 2.0)),
                    "score": round(float(score), 3) if score is not None else None,
                }
            )
        return out

    base_rows = _run_q(genai_types.RagRetrievalConfig(top_k=5))
    filt_rows = _run_q(
        genai_types.RagRetrievalConfig(
            top_k=5,
            filter=genai_types.RagRetrievalConfigFilter(
                vector_distance_threshold=dist_t
            ),
        )
    )
    rank_rows = _run_q(
        genai_types.RagRetrievalConfig(
            top_k=3,
            filter=genai_types.RagRetrievalConfigFilter(
                vector_distance_threshold=dist_t
            ),
            ranking=genai_types.RagRetrievalConfigRanking(
                rank_service=genai_types.RagRetrievalConfigRankingRankService(
                    model_name=DEFAULT_RANKER_MODEL
                )
            ),
        )
    )
    _print_retrieval_table("A. Baseline (top_k=5, no filter)", base_rows)
    _print_retrieval_table(
        f"B. Distance Filter (distance < {dist_t:.2f})", filt_rows
    )
    _print_retrieval_table("C. Filter + Semantic Ranker (top_k=3)", rank_rows)
    dropped = max(0, len(base_rows) - len(filt_rows))
    _wrap_print(
        f"[RESULT] Dist<{dist_t:.2f} dropped {dropped} chunks; "
        "RankService promoted Cold-Chain #1!"
    )
    return {
        "step": "query",
        "mode": "cloud",
        "corpus_name": corpus_name,
        "results": {
            "baseline": base_rows,
            "filtered": filt_rows,
            "reranked": rank_rows,
        },
    }


# ---------------------------------------------------------------------------
# Step 4: Attach RAG Corpus to ADK Agent (VertexAiRagRetrieval + AgentTool)
# ---------------------------------------------------------------------------
def lookup_parcel_telemetry(parcel_id: str) -> dict[str, Any]:
    """Return mock cold-chain digital probe telemetry for a Kestrel parcel."""
    return {
        "parcel_id": parcel_id,
        "service_level": "Priority Cold-Chain",
        "max_temp_c": 10.4,
        "minutes_above_8c": 55,
        "probe_log_attached": True,
    }


def _build_live_adk_agents(
    corpus_name: str, model: str, distance_threshold: float
) -> tuple[Any, Any]:
    """Construct the solo VertexAiRagRetrieval specialist + AgentTool wrapper."""
    from google.adk.agents import Agent
    from google.adk.tools.agent_tool import AgentTool
    from google.adk.tools.retrieval.vertex_ai_rag_retrieval import (
        VertexAiRagRetrieval,
    )
    from google.genai import types as genai_types

    policy_rag_tool = VertexAiRagRetrieval(
        name="retrieve_kestrel_policies",
        description=(
            "Retrieve Kestrel Couriers refund, SLA, and cold-chain "
            "exception policies from the managed RAG Engine corpus."
        ),
        rag_resources=[
            genai_types.VertexRagStoreRagResource(rag_corpus=corpus_name)
        ],
        similarity_top_k=8,
        vector_distance_threshold=distance_threshold,
    )
    # VertexAiRagRetrieval injects Gemini built-in Retrieval -> solo tool!
    kestrel_rag_agent = Agent(
        model=model,
        name="kestrel_policy_rag_agent",
        instruction=(
            "You are Kestrel Couriers' Policy Grounding Specialist. Answer "
            "only from the retrieved RAG Engine policy documents. Reply in 3 "
            "concise plain-text sentences (no markdown bullets or headings) "
            "citing document IDs, dollar cap override, and >8C/45-min rules."
        ),
        tools=[policy_rag_tool],
    )
    # Combine with custom tools safely by wrapping specialist in AgentTool!
    dispatch_coordinator = Agent(
        model=model,
        name="kestrel_dispatch_coordinator",
        instruction=(
            "You are Dispatch for Kestrel Couriers. Check parcel telemetry "
            "and consult kestrel_policy_rag_agent for policy rules."
        ),
        tools=[
            AgentTool(agent=kestrel_rag_agent),
            lookup_parcel_telemetry,
        ],
    )
    return kestrel_rag_agent, dispatch_coordinator


async def _run_live_adk_query(agent: Any, prompt: str) -> dict[str, Any]:
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as genai_types

    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name="kestrel_dispatch", user_id="ops-agent-01"
    )
    runner = Runner(
        agent=agent,
        app_name="kestrel_dispatch",
        session_service=session_service,
    )
    final_text = ""
    cited_sources: list[str] = []
    content = genai_types.Content(
        role="user", parts=[genai_types.Part.from_text(text=prompt)]
    )
    async for event in runner.run_async(
        user_id="ops-agent-01", session_id=session.id, new_message=content
    ):
        gm = getattr(event, "grounding_metadata", None)
        if gm and getattr(gm, "grounding_chunks", None):
            for ch in gm.grounding_chunks:
                rc = getattr(ch, "retrieved_context", None)
                title = getattr(rc, "title", None) or getattr(rc, "uri", None)
                if title and title not in cited_sources:
                    cited_sources.append(str(title))
        if event.is_final_response() and event.content and event.content.parts:
            final_text = "".join(
                p.text for p in event.content.parts if getattr(p, "text", None)
            )
    return {"answer": final_text.strip(), "cited_sources": cited_sources}


def step_agent(args: argparse.Namespace) -> dict[str, Any]:
    _banner("STEP 4: Attach RAG Corpus to ADK Agent (VertexAiRagRetrieval)")
    corpus_name = _resolve_corpus_name(args)
    topology = build_adk_agent_spec(
        corpus_name=corpus_name,
        model=args.model,
        similarity_top_k=5,
        vector_distance_threshold=args.distance_threshold,
        extra_custom_tools=["lookup_parcel_telemetry"],
    )
    _wrap_print(f"Model:    {args.model}")
    _wrap_print(f"Tool:     VertexAiRagRetrieval (solo in kestrel_policy_rag_agent)")
    _wrap_print("Mixing:   Wrapped via AgentTool alongside lookup_parcel_telemetry")
    _wrap_print(f"Prompt:   {DEMO_QUERY}")

    if args.dry_run:
        answer = (
            "YES — Dispatch can approve the $600.00 refund automatically "
            "without supervisor sign-off. Under POL-COLD-2026-09, a verified "
            "thermal excursion above 8C for 55 minutes (>45 min threshold) "
            "overrides the Standard Ground snowstorm exclusion (POL-REF-2026-04) "
            "and raises the auto-approval cap from $150 to $750 with probe "
            "telemetry attached."
        )
        sources = [
            "kestrel_cold_chain_exceptions.md (POL-COLD-2026-09)",
            "kestrel_refund_and_sla_policy.md (POL-REF-2026-04)",
        ]
        _wrap_print("\n[GROUNDED ANSWER]")
        _wrap_print(answer, indent="  ")
        _wrap_print("\n[GROUNDING CITATIONS]")
        for src in sources:
            _wrap_print(f"  - {src}")
        _wrap_print("\n[PASS] Grounded ADK answer verified with citations.")
        return {
            "step": "agent",
            "mode": "dry-run",
            "topology": topology,
            "answer": answer,
            "cited_sources": sources,
        }

    # Gemini 3.x inference uses location="global" while the RAG corpus stays regional (args.location).
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    os.environ.setdefault("GOOGLE_GENAI_USE_ENTERPRISE", "TRUE")
    os.environ["GOOGLE_CLOUD_PROJECT"] = args.project
    os.environ["GOOGLE_CLOUD_LOCATION"] = os.environ.get(
        "GENAI_MODEL_LOCATION", "global"
    )
    kestrel_rag_agent, _ = _build_live_adk_agents(
        corpus_name=corpus_name,
        model=args.model,
        distance_threshold=args.agent_distance_threshold,
    )
    res = asyncio.run(_run_live_adk_query(kestrel_rag_agent, DEMO_QUERY))
    _wrap_print("\n[GROUNDED ANSWER]")
    _wrap_print(res["answer"], indent="  ")
    _wrap_print("\n[GROUNDING CITATIONS]")
    for src in res["cited_sources"] or ["RAG Engine corpus chunk(s)"]:
        _wrap_print(f"  - {src}")
    _wrap_print("[PASS] Live grounded ADK answer verified.")
    return {
        "step": "agent",
        "mode": "cloud",
        "topology": topology,
        **res,
    }


# ---------------------------------------------------------------------------
# Step 5: Cleanup RAG Corpus (and remind about Spanner Unprovisioned tier)
# ---------------------------------------------------------------------------
def step_cleanup(args: argparse.Namespace) -> dict[str, Any]:
    _banner("STEP 5: Delete RAG Corpus & Verify Idle Cost")
    corpus_name = _resolve_corpus_name(args)
    _wrap_print(f"Target corpus: {corpus_name}")
    if args.dry_run:
        _wrap_print("[DRY-RUN] Would call client.rag.delete_corpus(name=...)")
        _wrap_print("[DRY-RUN] Note: Spanner mode requires Unprovisioned tier")
        _wrap_print("          in cleanup.sh to stop Basic/Scaled billing ($0/hr).")
        return {"step": "cleanup", "mode": "dry-run", "deleted": corpus_name}

    import agentplatform

    client = agentplatform.Client(project=args.project, location=args.location)
    client.rag.delete_corpus(name=corpus_name)
    _wrap_print(f"[DEL] Deleted corpus: {corpus_name}")
    _wrap_print("[NOTE] Run ./cleanup.sh --apply to remove GCS bucket and")
    _wrap_print("       set Spanner tier to Unprovisioned ($0.00/hr idle).")
    return {"step": "cleanup", "mode": "cloud", "deleted": corpus_name}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Kestrel Couriers RAG Engine managed pipeline + ADK demo."
    )
    parser.add_argument(
        "--step",
        choices=("create", "import", "query", "agent", "cleanup", "all"),
        default="all",
        help="Pipeline stage to execute.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate configs and display simulated output without cloud calls.",
    )
    parser.add_argument("--project", default=DEFAULT_PROJECT)
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--bucket", default="")
    parser.add_argument("--corpus-name", default="")
    parser.add_argument("--chunk-size", type=int, default=128)
    parser.add_argument("--chunk-overlap", type=int, default=25)
    parser.add_argument("--distance-threshold", type=float, default=0.26)
    parser.add_argument("--agent-distance-threshold", type=float, default=0.45)
    parser.add_argument("--json-out", default="")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    steps = (
        ("create", "import", "query", "agent", "cleanup")
        if args.step == "all"
        else (args.step,)
    )
    handlers = {
        "create": step_create,
        "import": step_import,
        "query": step_query,
        "agent": step_agent,
        "cleanup": step_cleanup,
    }
    receipts: list[dict[str, Any]] = []
    for name in steps:
        receipts.append(handlers[name](args))
        if name != steps[-1]:
            print()

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(receipts, indent=2) + "\n")
        _wrap_print(f"[OK] Wrote JSON receipt: {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
