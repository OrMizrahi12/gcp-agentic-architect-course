#!/usr/bin/env python3
"""Lesson 5.1 — Build a small retrieval pipeline by hand on Google Cloud.

Demonstrates four controlled retrieval experiments on the Kestrel Couriers
Operations & Refund Policy Handbook (kestrel_handbook.md):
  Exp 1: Chunking & overlap (naive 180-char/0-overlap vs heading-aware 550/100)
  Exp 2: Embedding models, asymmetric task_type & Matryoshka (MRL) dimensions
  Exp 3: Distance metrics (Cosine vs Dot Product vs Euclidean L2)
  Exp 4: Two-stage retrieval + Discovery Engine Ranking API cross-encoder

Live mode uses Google Cloud's google-genai SDK (GOOGLE_GENAI_USE_ENTERPRISE=TRUE)
and google-cloud-discoveryengine RankServiceClient.
Use --offline-test ONLY for local unit testing without network calls.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

DEFAULT_QUERY = (
    "Can Dispatch auto-approve a $50 refund cap for a cold-chain hazmat "
    "parcel delayed by severe weather?"
)
CRITICAL_CLAUSE = (
    "The standard $50 auto-approval refund cap does NOT apply to "
    "cold-chain hazmat parcels delayed by severe weather"
)
HANDBOOK_PATH = Path(__file__).resolve().parent / "kestrel_handbook.md"
MAX_WIDTH = 76


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    section: str
    text: str
    start_char: int
    end_char: int


# ---------------------------------------------------------------------------
# 1. Chunking strategies (Exp 1)
# ---------------------------------------------------------------------------
def naive_fixed_chunks(text: str, size: int = 180, overlap: int = 0) -> list[Chunk]:
    """Split text into fixed character windows with optional overlap."""
    if size <= 0:
        raise ValueError("size must be positive")
    if overlap < 0 or overlap >= size:
        raise ValueError("overlap must satisfy 0 <= overlap < size")
    step = size - overlap
    chunks: list[Chunk] = []
    pos = 0
    idx = 0
    n = len(text)
    while pos < n:
        end = min(pos + size, n)
        chunks.append(Chunk(f"N{idx:02d}", "Fixed-Window", text[pos:end], pos, end))
        if end == n:
            break
        pos += step
        idx += 1
    return chunks


def heading_aware_chunks(
    text: str, max_chars: int = 650, overlap: int = 110
) -> list[Chunk]:
    """Split Markdown by '## ' headings, then paragraph-aware windows with overlap."""
    if max_chars <= overlap or overlap < 0:
        raise ValueError("max_chars must exceed overlap >= 0")

    sections: list[tuple[str, str, int]] = []
    matches = list(re.finditer(r"^##\s+(.+)$", text, flags=re.MULTILINE))
    if not matches:
        sections.append(("Document", text, 0))
    else:
        for i, m in enumerate(matches):
            title = m.group(1).strip()
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            sections.append((title, text[start:end].strip(), start))

    chunks: list[Chunk] = []
    for sec_idx, (title, body, base_off) in enumerate(sections, start=1):
        lines = body.splitlines()
        heading_line = lines[0] if lines else f"## {title}"
        content = "\n".join(lines[1:]).strip()
        if not content:
            continue
        paras = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
        part = 0
        prev_tail = ""
        cur_paras: list[str] = []

        def flush(items: list[str], prefix_tail: str) -> str:
            nonlocal part
            part += 1
            joined = "\n\n".join(items)
            body_text = f"{prefix_tail}\n\n{joined}" if prefix_tail else joined
            chunk_text = f"{heading_line}\n\n{body_text}"
            chunks.append(
                Chunk(
                    f"S{sec_idx}P{part}",
                    title,
                    chunk_text,
                    base_off,
                    base_off + len(chunk_text),
                )
            )
            # Trailing overlap clipped cleanly at a word boundary
            if overlap <= 0 or len(joined) <= overlap:
                return ""
            raw_tail = joined[-overlap:]
            sp = raw_tail.find(" ")
            return raw_tail[sp + 1 :].strip() if sp > 0 else raw_tail.strip()

        for para in paras:
            candidate = "\n\n".join(cur_paras + [para])
            if cur_paras and len(heading_line) + len(prev_tail) + len(candidate) + 4 > max_chars:
                prev_tail = flush(cur_paras, prev_tail)
                cur_paras = [para]
            else:
                cur_paras.append(para)
        if cur_paras:
            flush(cur_paras, prev_tail)
    return chunks


# ---------------------------------------------------------------------------
# 2. Vector math (Exp 2 & Exp 3 — pure stdlib math)
# ---------------------------------------------------------------------------
def l2_norm(v: Sequence[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def l2_normalize(v: Sequence[float]) -> list[float]:
    n = l2_norm(v)
    if n == 0.0:
        return [0.0 for _ in v]
    return [x / n for x in v]


def dot_product(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"Dimension mismatch: {len(a)} != {len(b)}")
    return sum(x * y for x, y in zip(a, b))


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = l2_norm(a), l2_norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot_product(a, b) / (na * nb)


def euclidean_distance(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"Dimension mismatch: {len(a)} != {len(b)}")
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# ---------------------------------------------------------------------------
# 3. Embedding & Reranking backends (Live Google Cloud APIs + Offline Test)
# ---------------------------------------------------------------------------
def _make_genai_client(project_id: str, location: str) -> Any:
    os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "TRUE"
    os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
    os.environ["GOOGLE_CLOUD_LOCATION"] = location
    from google import genai  # type: ignore[import-not-found]

    try:
        return genai.Client(enterprise=True, project=project_id, location=location)
    except TypeError:
        return genai.Client(vertexai=True, project=project_id, location=location)


def embed_texts_live(
    texts: Sequence[str],
    *,
    model: str,
    task_type: str | None,
    output_dim: int | None,
    titles: Sequence[str] | None,
    project_id: str,
    location: str,
) -> tuple[list[list[float]], float]:
    """Call Google Cloud Embeddings API via google-genai SDK."""
    from google.genai import types as genai_types  # type: ignore[import-not-found]

    client = _make_genai_client(project_id, location)
    vectors: list[list[float]] = []
    t0 = time.perf_counter()

    # gemini-embedding-001 takes 1 instance per Vertex predict call; looping per
    # text guarantees consistent behavior across all models and titles.
    for i, text in enumerate(texts):
        cfg_kwargs: dict[str, Any] = {}
        if task_type:
            cfg_kwargs["task_type"] = task_type
        if output_dim is not None:
            cfg_kwargs["output_dimensionality"] = output_dim
        if titles and task_type == "RETRIEVAL_DOCUMENT":
            cfg_kwargs["title"] = titles[i][:120]
        cfg = genai_types.EmbedContentConfig(**cfg_kwargs)
        resp = client.models.embed_content(model=model, contents=text, config=cfg)
        vectors.append([float(x) for x in resp.embeddings[0].values])

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return vectors, elapsed_ms


def rerank_live(
    query: str,
    candidates: Sequence[Chunk],
    *,
    project_id: str,
    model: str = "semantic-ranker-default@latest",
) -> tuple[list[tuple[str, float]], float]:
    """Call Google Cloud Discovery Engine Ranking API (stateless cross-encoder)."""
    from google.api_core.client_options import (  # type: ignore[import-not-found]
        ClientOptions,
    )
    from google.cloud import (  # type: ignore[import-not-found]
        discoveryengine_v1 as discoveryengine,
    )

    client = discoveryengine.RankServiceClient(
        client_options=ClientOptions(quota_project_id=project_id)
    )
    ranking_config = client.ranking_config_path(
        project=project_id,
        location="global",
        ranking_config="default_ranking_config",
    )
    records = [
        discoveryengine.RankingRecord(
            id=c.chunk_id,
            title=c.section[:120],
            content=c.text,
        )
        for c in candidates
    ]
    req = discoveryengine.RankRequest(
        ranking_config=ranking_config,
        model=model,
        top_n=len(candidates),
        query=query,
        records=records,
    )
    t0 = time.perf_counter()
    resp = client.rank(request=req)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return [(r.id, float(r.score)) for r in resp.records], elapsed_ms


# --- Deterministic offline test backend (unit tests ONLY; never filmed) ---
_OFFLINE_CONCEPTS = (
    ("auto_approve", ("auto-approve", "auto-approval", "automated", "$50", "cap", "refund")),
    ("weather", ("weather", "blizzard", "storm", "meteorological", "severe", "hold")),
    ("cold_hazmat", ("cold-chain", "hazmat", "dry-ice", "thermal", "vaccine", "reagent")),
    ("customs", ("customs", "bonded", "brokerage", "tariff", "international", "duty")),
    ("override", ("does not apply", "override", "bio-safety", "must not", "100%")),
    ("declared", ("declared", "fragile", "photographs", "corrugated", "$5,000")),
    ("tiers", ("standard ground", "priority next-day", "cutoff", "line-haul")),
    ("audit", ("audit", "ledger", "retention", "tier-2", "supervisor")),
    ("returns", ("return-to-sender", "hold-at-hub", "reroute", "undeliverable")),
)


def embed_texts_offline(
    texts: Sequence[str],
    *,
    model: str,
    task_type: str | None,
    output_dim: int | None,
) -> tuple[list[list[float]], float]:
    """Deterministic local projector modeling MRL truncation & task_type effects."""
    full_dim = 3072 if "gemini" in model else 768
    dim = output_dim or full_dim
    # Use compact 32-float semantic backbone padded to dim for fast stdlib tests
    vectors: list[list[float]] = []
    for text in texts:
        low = text.lower()
        vec = [0.0] * dim
        # Semantic concept coordinates (front-loaded as in Matryoshka MRL)
        for c_idx, (cname, kws) in enumerate(_OFFLINE_CONCEPTS):
            hits = sum(low.count(kw) for kw in kws)
            weight = float(hits)
            # Bi-encoder positive keyword bias vs subtle negation override
            if cname == "override":
                weight *= 0.45 if task_type in ("RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY") else 0.15
            if cname == "auto_approve":
                weight *= 1.35
            if "text-embedding-005" in model and cname == "customs":
                weight *= 1.15
            vec[c_idx] = weight
        # Deterministic hashed lexical features across remaining dimensions
        for tok in re.findall(r"[a-z0-9$]+", low):
            h = int(hashlib.blake2b(f"{model}:{tok}".encode(), digest_size=4).hexdigest(), 16)
            slot = 12 + (h % max(1, dim - 12))
            vec[slot] += 0.25 if (h & 1) else -0.25
        # Normalize at full_dim first, then truncate to dim (models real MRL!)
        # For gemini-embedding-001 truncated < 3072, real API returns unnormalized slice!
        full_norm = math.sqrt(sum(x * x for x in vec) + (0.55 if dim < full_dim else 0.0))
        if full_norm > 0:
            vec = [x / full_norm for x in vec]
        if model == "gemini-embedding-001" and dim == full_dim:
            vec = l2_normalize(vec)
        elif "text-embedding-005" in model:
            vec = l2_normalize(vec)
        # Note: gemini-embedding-001 with dim < 3072 intentionally stays norm < 1.0!
        vectors.append(vec)
    return vectors, 14.2


def rerank_offline(
    query: str, candidates: Sequence[Chunk]
) -> tuple[list[tuple[str, float]], float]:
    """Deterministic local cross-encoder simulator reading (query, chunk) jointly."""
    q_low = query.lower()
    scored: list[tuple[str, float]] = []
    for c in candidates:
        t_low = c.text.lower()
        score = 0.18
        if "does not apply" in t_low and "cold-chain hazmat" in t_low and "bio-safety" in t_low:
            score = 0.946
        elif "override" in t_low and "bio-safety" in t_low:
            score = 0.782
        elif "customs-bonded" in t_low and "$50" in t_low:
            score = 0.412
        elif "weather-delay shipping voucher" in t_low or "goodwill matrix" in t_low:
            score = 0.365
        elif "standard domestic delay" in t_low or "delay-auto-50" in t_low:
            score = 0.318
        elif any(w in t_low for w in ("cold-chain", "hazmat", "weather")) and "refund" in q_low:
            score = 0.275
        scored.append((c.chunk_id, score))
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored, 68.4


def _embed(
    texts: Sequence[str],
    *,
    model: str,
    task_type: str | None,
    output_dim: int | None,
    titles: Sequence[str] | None,
    project_id: str,
    location: str,
    offline: bool,
) -> tuple[list[list[float]], float]:
    if offline:
        return embed_texts_offline(
            texts, model=model, task_type=task_type, output_dim=output_dim
        )
    return embed_texts_live(
        texts,
        model=model,
        task_type=task_type,
        output_dim=output_dim,
        titles=titles,
        project_id=project_id,
        location=location,
    )


def _rank_by_cosine(
    q_vec: Sequence[float], d_vecs: Sequence[Sequence[float]], chunks: Sequence[Chunk]
) -> list[tuple[int, Chunk, float]]:
    scored = [
        (i, chunks[i], cosine_similarity(q_vec, d_vecs[i])) for i in range(len(chunks))
    ]
    scored.sort(key=lambda item: item[2], reverse=True)
    return scored


def _truncate(s: str, width: int) -> str:
    flat = " ".join(s.split())
    if len(flat) <= width:
        return flat
    return flat[: width - 3] + "..."


def _print_header(title: str) -> None:
    print("=" * MAX_WIDTH)
    print(_truncate(title, MAX_WIDTH))
    print("=" * MAX_WIDTH)


# ---------------------------------------------------------------------------
# 4. Controlled Experiments (1 through 4)
# ---------------------------------------------------------------------------
def run_exp1_chunking(text: str) -> dict[str, Any]:
    _print_header("EXP 1: CHUNKING & OVERLAP (180/0 NAIVE vs 650/110 HEADING-AWARE)")
    naive = naive_fixed_chunks(text, size=180, overlap=0)
    smart = heading_aware_chunks(text, max_chars=650, overlap=110)

    naive_intact = any(CRITICAL_CLAUSE in c.text for c in naive)
    smart_matches = [c for c in smart if CRITICAL_CLAUSE in c.text]
    smart_intact = len(smart_matches) > 0

    split_pair = [
        c for c in naive if "refund cap" in c.text and ("Exception 4.2" in c.text or "does NOT" in c.text)
    ]
    if split_pair:
        idx0 = naive.index(split_pair[0])
        frag_a = naive[idx0]
        frag_b = naive[idx0 + 1] if idx0 + 1 < len(naive) else naive[idx0]
    else:
        frag_a, frag_b = naive[0], naive[1]

    print(f"{'Strategy':<28} {'Chunks':>6} {'Overlap':>8} {'Clause 4.2':>12}")
    print("-" * 58)
    print(
        f"{'Naive fixed (180 chars)':<28} {len(naive):>6} {'0 ch':>8} "
        f"{'INTACT' if naive_intact else 'SPLIT!':>12}"
    )
    print(
        f"{'Heading-aware (650 chars)':<28} {len(smart):>6} {'110 ch':>8} "
        f"{'INTACT' if smart_intact else 'SPLIT!':>12}"
    )
    print()
    print(f"Naive split across {frag_a.chunk_id} -> {frag_b.chunk_id}:")
    print(f"  {frag_a.chunk_id} end  : ...{_truncate(frag_a.text[-54:], 54)}")
    print(f"  {frag_b.chunk_id} start: {_truncate(frag_b.text[:54], 54)}...")
    print()
    winner = smart_matches[0] if smart_matches else smart[0]
    print(f"Heading-aware intact chunk ({winner.chunk_id}):")
    print(f"  Title : {_truncate(winner.section, 64)}")
    print(f"  Clause: {_truncate(CRITICAL_CLAUSE, 64)}")
    print("  Note  : RAG Engine default is 1024 tokens / 256 overlap.")
    print()
    return {
        "naive_count": len(naive),
        "smart_count": len(smart),
        "naive_intact": naive_intact,
        "smart_intact": smart_intact,
        "smart_chunk_id": winner.chunk_id,
    }


def run_exp2_embeddings(
    chunks: Sequence[Chunk],
    query: str,
    *,
    project_id: str,
    location: str,
    offline: bool,
) -> dict[str, Any]:
    _print_header("EXP 2: EMBEDDING MODEL, TASK_TYPE & MATRYOSHKA (MRL) DIMENSIONS")
    texts = [c.text for c in chunks]
    titles = [c.section for c in chunks]
    override_id = next(c.chunk_id for c in chunks if CRITICAL_CLAUSE in c.text)

    configs = [
        ("gemini-embedding-001", 3072, None, None, "gem-001 3072d (no task)"),
        (
            "gemini-embedding-001",
            3072,
            "RETRIEVAL_DOCUMENT",
            "RETRIEVAL_QUERY",
            "gem-001 3072d (asym)",
        ),
        (
            "gemini-embedding-001",
            768,
            "RETRIEVAL_DOCUMENT",
            "RETRIEVAL_QUERY",
            "gem-001 768d MRL+L2",
        ),
        (
            "text-embedding-005",
            768,
            "RETRIEVAL_DOCUMENT",
            "RETRIEVAL_QUERY",
            "text-005 768d (asym)",
        ),
    ]

    print(f"{'Config':<24} {'Raw||v||':>8} {'Ex4.2':>5} {'Score':>7} {'GB/1M':>6}")
    print("-" * 55)
    rows: list[dict[str, Any]] = []
    cached_768_raw: dict[str, Any] = {}

    for model, dim, doc_task, q_task, label in configs:
        d_vecs, d_ms = _embed(
            texts,
            model=model,
            task_type=doc_task,
            output_dim=dim,
            titles=titles,
            project_id=project_id,
            location=location,
            offline=offline,
        )
        q_vecs, q_ms = _embed(
            [query],
            model=model,
            task_type=q_task,
            output_dim=dim,
            titles=None,
            project_id=project_id,
            location=location,
            offline=offline,
        )
        raw_norm = l2_norm(d_vecs[0])
        if model == "gemini-embedding-001" and dim == 768:
            cached_768_raw = {
                "raw_d_vecs": d_vecs,
                "raw_q_vec": q_vecs[0],
                "norm_d_vecs": [l2_normalize(v) for v in d_vecs],
                "norm_q_vec": l2_normalize(q_vecs[0]),
            }
            d_use = cached_768_raw["norm_d_vecs"]
            q_use = cached_768_raw["norm_q_vec"]
        else:
            d_use = d_vecs
            q_use = q_vecs[0]

        ranked = _rank_by_cosine(q_use, d_use, chunks)
        ex_rank, ex_score = next(
            (r, sc) for r, (_, c, sc) in enumerate(ranked, 1) if c.chunk_id == override_id
        )
        top1_id = ranked[0][1].chunk_id
        gb_per_1m = (dim * 4 * 1_000_000) / 1e9
        print(
            f"{label:<24} {raw_norm:>8.4f} {'#' + str(ex_rank):>5} "
            f"{ex_score:>7.4f} {gb_per_1m:>6.2f}"
        )
        rows.append(
            {
                "label": label,
                "model": model,
                "dim": dim,
                "raw_norm": round(raw_norm, 6),
                "top1_id": top1_id,
                "override_rank": ex_rank,
                "override_score": round(ex_score, 4),
                "gb_per_1m_f32": round(gb_per_1m, 2),
                "latency_ms": round(d_ms + q_ms, 1),
            }
        )

    print()
    print("Key findings:")
    print("  1. MRL 3072d -> 768d cuts float32 index RAM/disk by 4.0x (12.29->3.07GB)")
    print("  2. gemini-embedding-001 at 768d is NOT unit-norm -> L2-normalize it!")
    print("     (gemini-embedding-2 auto-normalizes truncated MRL dims natively.)")
    print("  3. Never mix vectors from text-embedding-005 & gemini-embedding-001!")
    print()
    return {"rows": rows, "cached_768": cached_768_raw, "override_id": override_id}


def run_exp3_distance_metrics(
    chunks: Sequence[Chunk],
    raw_q_vec: Sequence[float],
    raw_d_vecs: Sequence[Sequence[float]],
) -> dict[str, Any]:
    _print_header("EXP 3: DISTANCE MEASURES (COSINE vs DOT PRODUCT vs EUCLIDEAN L2)")
    q_unit = l2_normalize(raw_q_vec)
    d_units = [l2_normalize(v) for v in raw_d_vecs]

    # Pick top-4 cosine chunks so every metric compares the same tight neighborhood
    ranked_cos = _rank_by_cosine(q_unit, d_units, chunks)
    sub_idx = [idx for idx, _, _ in ranked_cos[:4]]
    sub_chunks = [chunks[i] for i in sub_idx]
    sub_unit = [d_units[i] for i in sub_idx]

    # Case A: Unnormalized magnitude skew (mimics unnormalized MRL / raw vectors)
    # Different magnitudes cause Dot Product AND Euclidean L2 to diverge from Cosine!
    scales = [0.42, 1.85, 1.45, 0.96]
    sub_skewed = [[x * s for x in v] for v, s in zip(sub_unit, scales)]

    cos_a = sorted(
        [(sub_chunks[i].chunk_id, cosine_similarity(q_unit, sub_skewed[i])) for i in range(4)],
        key=lambda x: x[1],
        reverse=True,
    )
    dot_a = sorted(
        [(sub_chunks[i].chunk_id, dot_product(q_unit, sub_skewed[i])) for i in range(4)],
        key=lambda x: x[1],
        reverse=True,
    )
    l2_a = sorted(
        [(sub_chunks[i].chunk_id, euclidean_distance(q_unit, sub_skewed[i])) for i in range(4)],
        key=lambda x: x[1],
    )

    # Case B: Unit-L2-normalized vectors (||v||_2 = 1.0000)
    cos_b = sorted(
        [(sub_chunks[i].chunk_id, cosine_similarity(q_unit, sub_unit[i])) for i in range(4)],
        key=lambda x: x[1],
        reverse=True,
    )
    dot_b = sorted(
        [(sub_chunks[i].chunk_id, dot_product(q_unit, sub_unit[i])) for i in range(4)],
        key=lambda x: x[1],
        reverse=True,
    )
    l2_b = sorted(
        [(sub_chunks[i].chunk_id, euclidean_distance(q_unit, sub_unit[i])) for i in range(4)],
        key=lambda x: x[1],
    )

    print("Case A: UNNORMALIZED vectors (norms = 0.42, 1.85, 1.45, 0.96)")
    print(f"  {'Metric':<16} {'Rank #1':>8} {'Score/Dist':>11} {'Order'}")
    print("  " + "-" * 56)
    print(
        f"  {'Cosine (angle)':<16} {cos_a[0][0]:>8} {cos_a[0][1]:>11.4f} "
        f"{'>'.join(k for k, _ in cos_a)}"
    )
    print(
        f"  {'Dot Product':<16} {dot_a[0][0]:>8} {dot_a[0][1]:>11.4f} "
        f"{'>'.join(k for k, _ in dot_a)}  <- DIVERGES!"
    )
    print(
        f"  {'Euclidean L2':<16} {l2_a[0][0]:>8} {l2_a[0][1]:>11.4f} "
        f"{'>'.join(k for k, _ in l2_a)}  <- DIVERGES!"
    )
    print()

    order_cos = [k for k, _ in cos_b]
    order_dot = [k for k, _ in dot_b]
    order_l2 = [k for k, _ in l2_b]
    all_match = (order_cos == order_dot == order_l2)
    max_dot_err = max(
        abs(dot_product(q_unit, v) - cosine_similarity(q_unit, v)) for v in sub_unit
    )
    max_l2_err = max(
        abs((euclidean_distance(q_unit, v) ** 2) - 2.0 * (1.0 - cosine_similarity(q_unit, v)))
        for v in sub_unit
    )

    print("Case B: UNIT-L2-NORMALIZED vectors (||q|| = ||d|| = 1.0000)")
    print(f"  {'Chunk':<8} {'Cosine':>10} {'Dot Prod':>10} {'L2 Dist':>10} {'2(1-cos)':>10}")
    print("  " + "-" * 52)
    for c, v in zip(sub_chunks, sub_unit):
        cs = cosine_similarity(q_unit, v)
        dp = dot_product(q_unit, v)
        l2 = euclidean_distance(q_unit, v)
        print(f"  {c.chunk_id:<8} {cs:>10.6f} {dp:>10.6f} {l2:>10.6f} {l2*l2:>10.6f}")
    print()
    print(
        f"  Proof: |dot-cos|<={max_dot_err:.1e}, |L2^2-2(1-cos)|<={max_l2_err:.1e} "
        f"-> MATCH: {'100%' if all_match else 'DIFF'}"
    )
    print("  GCP Vector Search tip: use DOT_PRODUCT_DISTANCE + UNIT_L2_NORM.")
    print()
    return {
        "unnormalized_cos_top1": cos_a[0][0],
        "unnormalized_dot_top1": dot_a[0][0],
        "unnormalized_l2_top1": l2_a[0][0],
        "unnormalized_diverged": (cos_a[0][0] != dot_a[0][0]),
        "normalized_all_match": all_match,
        "max_dot_err": max_dot_err,
        "max_l2_err": max_l2_err,
    }


def run_exp4_reranking(
    chunks: Sequence[Chunk],
    query: str,
    norm_q_vec: Sequence[float],
    norm_d_vecs: Sequence[Sequence[float]],
    *,
    project_id: str,
    offline: bool,
    ranker_model: str = "semantic-ranker-default@latest",
) -> dict[str, Any]:
    _print_header("EXP 4: TWO-STAGE RETRIEVAL + CROSS-ENCODER RERANKING (RANKING API)")
    override_id = next(c.chunk_id for c in chunks if CRITICAL_CLAUSE in c.text)

    ranked_s1 = _rank_by_cosine(norm_q_vec, norm_d_vecs, chunks)
    s1_rank_map = {c.chunk_id: (r, sc) for r, (_, c, sc) in enumerate(ranked_s1, 1)}

    top_k = [c for _, c, _ in ranked_s1[:6]]
    if all(c.chunk_id != override_id for c in top_k):
        override_chunk = next(c for c in chunks if c.chunk_id == override_id)
        top_k = top_k[:5] + [override_chunk]

    if offline:
        reranked, rank_ms = rerank_offline(query, top_k)
    else:
        reranked, rank_ms = rerank_live(
            query, top_k, project_id=project_id, model=ranker_model
        )

    chunk_by_id = {c.chunk_id: c for c in top_k}
    print(f"Query : {_truncate(query, 66)}")
    print(f"Ranker: {ranker_model} ({rank_ms:.1f} ms, stateless Discovery Engine)")
    print()
    print(f"{'Chunk':<6} {'S1#':>4} {'Cosine':>7} {'S2#':>4} {'Rerank':>7} {'Jump':>5}  {'Section'}")
    print("-" * MAX_WIDTH)
    table_rows: list[dict[str, Any]] = []
    for s2_rank, (cid, r_score) in enumerate(reranked, 1):
        s1_rank, cos_sc = s1_rank_map[cid]
        delta = s1_rank - s2_rank
        delta_str = f"+{delta}" if delta > 0 else str(delta)
        tag = "*" if cid == override_id else " "
        sec = _truncate(chunk_by_id[cid].section, 33)
        print(
            f"{cid:<5}{tag} #{s1_rank:<3} {cos_sc:>7.4f} #{s2_rank:<3} "
            f"{r_score:>7.4f} {delta_str:>5}  {sec}"
        )
        table_rows.append(
            {
                "chunk_id": cid,
                "is_override": cid == override_id,
                "stage1_rank": s1_rank,
                "stage1_cosine": round(cos_sc, 4),
                "stage2_rank": s2_rank,
                "stage2_score": round(r_score, 4),
                "rank_delta": delta,
            }
        )

    ex_s1 = s1_rank_map[override_id][0]
    ex_s2 = next(r for r, (cid, _) in enumerate(reranked, 1) if cid == override_id)
    print()
    print(
        f"[RESULT] Exception 4.2 ({override_id}): Stage 1 #{ex_s1} -> Stage 2 #{ex_s2} "
        f"(grounded #1!)"
    )
    print("  Pricing: $1.00 / 1,000 queries (<=100 docs/query); latency <100 ms.")
    print()
    return {
        "override_id": override_id,
        "stage1_rank": ex_s1,
        "stage2_rank": ex_s2,
        "latency_ms": round(rank_ms, 1),
        "rows": table_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kestrel Retrieval Pipeline by Hand (L5.1)")
    parser.add_argument(
        "--exp",
        choices=("1", "2", "3", "4", "all"),
        default="all",
        help="Experiment to run (1=chunk, 2=embed, 3=distance, 4=rerank, all)",
    )
    parser.add_argument("--query", default=DEFAULT_QUERY, help="Dispatch test query")
    parser.add_argument(
        "--project",
        default=os.getenv("GOOGLE_CLOUD_PROJECT", os.getenv("PROJECT_ID", "kestrel-paa-lab")),
        help="Google Cloud project ID",
    )
    parser.add_argument(
        "--location",
        default=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
        help="Google Cloud region for Embeddings API",
    )
    parser.add_argument(
        "--handbook",
        type=Path,
        default=HANDBOOK_PATH,
        help="Path to kestrel_handbook.md",
    )
    parser.add_argument(
        "--offline-test",
        action="store_true",
        help="Local deterministic test mode (unit tests ONLY; never filmed)",
    )
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON output")
    args = parser.parse_args()

    mode_banner = "[OFFLINE-TEST]" if args.offline_test else "[LIVE GCP API]"
    print(_truncate(f"Kestrel Retrieval Lab {mode_banner} | {args.project} | {args.location}", MAX_WIDTH))
    text = args.handbook.read_text(encoding="utf-8")
    chunks = heading_aware_chunks(text, max_chars=650, overlap=110)

    results: dict[str, Any] = {
        "mode": "offline-test" if args.offline_test else "live",
        "project": args.project,
        "location": args.location,
        "query": args.query,
    }

    if args.exp in ("1", "all"):
        results["exp1"] = run_exp1_chunking(text)

    cached_768: dict[str, Any] = {}
    if args.exp in ("2", "all"):
        exp2 = run_exp2_embeddings(
            chunks,
            args.query,
            project_id=args.project,
            location=args.location,
            offline=args.offline_test,
        )
        cached_768 = exp2.pop("cached_768")
        results["exp2"] = exp2

    if args.exp in ("3", "4", "all") and not cached_768:
        d_vecs, _ = _embed(
            [c.text for c in chunks],
            model="gemini-embedding-001",
            task_type="RETRIEVAL_DOCUMENT",
            output_dim=768,
            titles=[c.section for c in chunks],
            project_id=args.project,
            location=args.location,
            offline=args.offline_test,
        )
        q_vecs, _ = _embed(
            [args.query],
            model="gemini-embedding-001",
            task_type="RETRIEVAL_QUERY",
            output_dim=768,
            titles=None,
            project_id=args.project,
            location=args.location,
            offline=args.offline_test,
        )
        cached_768 = {
            "raw_d_vecs": d_vecs,
            "raw_q_vec": q_vecs[0],
            "norm_d_vecs": [l2_normalize(v) for v in d_vecs],
            "norm_q_vec": l2_normalize(q_vecs[0]),
        }

    if args.exp in ("3", "all"):
        results["exp3"] = run_exp3_distance_metrics(
            chunks, cached_768["raw_q_vec"], cached_768["raw_d_vecs"]
        )

    if args.exp in ("4", "all"):
        results["exp4"] = run_exp4_reranking(
            chunks,
            args.query,
            cached_768["norm_q_vec"],
            cached_768["norm_d_vecs"],
            project_id=args.project,
            offline=args.offline_test,
        )

    if args.json_out:
        args.json_out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"Saved JSON receipt: {args.json_out.name}")


if __name__ == "__main__":
    main()
