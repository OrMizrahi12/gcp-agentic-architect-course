#!/usr/bin/env python3
"""Kestrel Couriers RAG evaluation & 2x2 failure localization CLI.

Grades retrieval quality (Recall@K, Precision@K, MRR, NDCG@K), generation
groundedness (offline entailment proxy or live Agent Search CheckGrounding /
Gen AI Evaluation Service GROUNDING & HALLUCINATION), and final-answer
correctness (offline semantic-fact check or live FINAL_RESPONSE_MATCH).

All printed diagnostic tables fit within 76 columns for clean 22pt display.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DATASET = Path(__file__).resolve().parent / "kestrel_rag_golden.jsonl"
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "based", "be", "before", "both",
    "by", "can", "do", "does", "for", "from", "have", "in", "inside", "is",
    "it", "may", "must", "of", "on", "or", "per", "the", "their", "to",
    "up", "upon", "use", "when", "with", "your",
}
ABSTENTION_PATTERNS = (
    r"\bdo(?:es)?\s+not\s+mention\b",
    r"\bnot\s+found\s+in\s+the\s+retrieved\b",
    r"\bno\s+retrieved\s+(?:policy|excerpts?|context)\b",
    r"\bcannot\s+confirm\s+from\s+the\s+retrieved\b",
)
NEGATION_RE = re.compile(
    r"\b(?:no|not|cannot|can't|prohibits?|prohibited|unavailable|never|"
    r"exempt|without)\b",
    re.I,
)
FACT_RE = re.compile(
    r"\$\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:hours?|days?|kg|wh|minutes?)\b"
    r"|\bun\d{4}\b|\bnet-\d+\b",
    re.I,
)
WORD_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class RetrievalScores:
    recall_at_k: float
    precision_at_k: float
    mrr_at_k: float
    ndcg_at_k: float
    first_hit_rank: int | None


@dataclass(frozen=True)
class ClaimVerdict:
    sentence: str
    label: str
    score: float
    cited_chunk_ids: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class CaseDiagnosis:
    case_id: str
    topic: str
    retrieval: RetrievalScores
    groundedness: float
    correctness: float
    quadrant: str
    action_hint: str
    claims: tuple[ClaimVerdict, ...]


def load_golden_dataset(path: Path) -> list[dict[str, Any]]:
    """Load Kestrel JSONL golden evaluation cases."""
    cases: list[dict[str, Any]] = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        item = json.loads(line)
        for key in (
            "case_id",
            "query",
            "golden_chunk_ids",
            "golden_answer",
            "retrieved_chunks",
            "model_answer",
        ):
            if key not in item:
                raise ValueError(f"Line {lineno} missing required key: {key}")
        cases.append(item)
    return cases


def compute_retrieval_metrics(
    retrieved_ids: list[str],
    golden_ids: list[str],
    k: int = 3,
) -> RetrievalScores:
    """Exact deterministic IR metrics (zero LLM judge cost)."""
    if k <= 0:
        raise ValueError("k must be >= 1")
    top_k = retrieved_ids[:k]
    golden_set = set(golden_ids)
    hits = [cid for cid in top_k if cid in golden_set]

    recall = len(set(hits)) / len(golden_set) if golden_set else 0.0
    precision = len(hits) / float(k)

    first_rank: int | None = None
    for idx, cid in enumerate(top_k, start=1):
        if cid in golden_set:
            first_rank = idx
            break
    mrr = (1.0 / first_rank) if first_rank is not None else 0.0

    # Binary relevance DCG@K / IDCG@K
    dcg = 0.0
    seen: set[str] = set()
    for idx, cid in enumerate(top_k, start=1):
        if cid in golden_set and cid not in seen:
            dcg += 1.0 / math.log2(idx + 1)
            seen.add(cid)
    ideal_hits = min(k, len(golden_set))
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    ndcg = (dcg / idcg) if idcg > 0.0 else 0.0

    return RetrievalScores(
        recall_at_k=recall,
        precision_at_k=precision,
        mrr_at_k=mrr,
        ndcg_at_k=ndcg,
        first_hit_rank=first_rank,
    )


def _norm_fact(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip().lower())


def _extract_facts(text: str) -> set[str]:
    return {_norm_fact(m.group(0)) for m in FACT_RE.finditer(text)}


def _content_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for tok in WORD_RE.findall(text.lower()):
        if len(tok) <= 2 or tok in STOPWORDS:
            continue
        if tok.endswith("s") and len(tok) > 4:
            tok = tok[:-1]
        out.add(tok)
    return out


def _split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return parts or [text.strip()]


def _has_polarity_conflict(claim: str, chunk_text: str) -> bool:
    """Catch direct policy polarity reversals (e.g. cannot vs is approved)."""
    c_low = claim.lower()
    t_low = chunk_text.lower()
    if "auto-approved" in c_low and "cannot be auto-approved" in t_low:
        return True
    if "without supervisor" in c_low and "route to a supervisor" in t_low:
        return True
    if c_low.startswith("yes.") and ("cannot" in t_low or "unavailable" in t_low):
        return True
    return False


def score_groundedness_offline(
    model_answer: str,
    retrieved_chunks: list[dict[str, Any]],
) -> tuple[float, list[ClaimVerdict]]:
    """Deterministic entailment proxy mirroring CheckGrounding & grounding_v2.

    Strict whole-entailment rule: every factual slot (amounts, durations,
    codes, polarity) in a claim must be entailed by retrieved chunks. Any
    unsupported or contradictory claim drops the case score to 0.0.
    """
    sentences = _split_sentences(model_answer)
    chunk_texts = [c["text"] for c in retrieved_chunks]
    all_context = " ".join(chunk_texts)
    ctx_facts = _extract_facts(all_context)
    ctx_tokens = _content_tokens(all_context)
    verdicts: list[ClaimVerdict] = []

    for sent in sentences:
        low = sent.lower()
        if any(re.search(pat, low) for pat in ABSTENTION_PATTERNS):
            verdicts.append(
                ClaimVerdict(
                    sentence=sent,
                    label="no_rad",
                    score=1.0,
                    cited_chunk_ids=(),
                    reason="honest abstention",
                )
            )
            continue

        # Short standalone polarity lead-in ("No.", "Yes.") attaches to context
        if low in ("no.", "yes."):
            if low == "yes." and any(
                "cannot" in t.lower() for t in chunk_texts
            ):
                verdicts.append(
                    ClaimVerdict(sent, "contradictory", 0.0, (), "negated by chunk")
                )
            else:
                verdicts.append(
                    ClaimVerdict(sent, "no_rad", 1.0, (), "polarity lead-in")
                )
            continue

        # Direct contradiction check against any retrieved chunk
        contradicted = [
            c["chunk_id"]
            for c in retrieved_chunks
            if _has_polarity_conflict(sent, c["text"])
        ]
        if contradicted:
            verdicts.append(
                ClaimVerdict(
                    sentence=sent,
                    label="contradictory",
                    score=0.0,
                    cited_chunk_ids=tuple(contradicted),
                    reason="contradicts policy",
                )
            )
            continue

        # Every numeric/code fact in the claim must appear in retrieved facts
        sent_facts = _extract_facts(sent)
        missing_facts = sent_facts - ctx_facts
        if missing_facts:
            verdicts.append(
                ClaimVerdict(
                    sentence=sent,
                    label="unsupported",
                    score=0.0,
                    cited_chunk_ids=(),
                    reason=f"no fact '{sorted(missing_facts)[0]}'",
                )
            )
            continue

        # Whole-entailment check: content terms and fact-chunk alignment
        sent_tokens = _content_tokens(sent)
        overlap = len(sent_tokens & ctx_tokens) / max(len(sent_tokens), 1)
        cited: list[str] = []
        for chunk in retrieved_chunks:
            c_toks = _content_tokens(chunk["text"])
            c_facts = _extract_facts(chunk["text"])
            if (sent_facts and (sent_facts & c_facts)) or (
                len(sent_tokens & c_toks) >= 3
            ):
                cited.append(chunk["chunk_id"])

        # Catch mixed-chunk conflation (e.g. locker window + return-label days)
        conflated = False
        if sent_facts and cited:
            for fact in sent_facts:
                owners = [
                    c for c in retrieved_chunks if fact in _extract_facts(c["text"])
                ]
                non_fact_tokens = sent_tokens - _content_tokens(fact)
                if owners and all(
                    len(non_fact_tokens & _content_tokens(o["text"])) < 2
                    for o in owners
                ):
                    conflated = True
                    break

        if conflated or overlap < 0.55 or not cited:
            reason = (
                "distractor conflation"
                if conflated
                else "not wholly entailed"
            )
            verdicts.append(
                ClaimVerdict(sent, "unsupported", 0.0, (), reason)
            )
        else:
            verdicts.append(
                ClaimVerdict(
                    sent,
                    "supported",
                    1.0,
                    tuple(cited),
                    "entailed by chunk(s)",
                )
            )

    if any(v.label in ("unsupported", "contradictory") for v in verdicts):
        return 0.0, verdicts
    supported_count = sum(1 for v in verdicts if v.label in ("supported", "no_rad"))
    return supported_count / max(len(verdicts), 1), verdicts


def score_correctness_offline(model_answer: str, golden_answer: str) -> float:
    """Binary semantic-fact proxy mirroring FINAL_RESPONSE_MATCH (1.0 / 0.0)."""
    if any(re.search(pat, model_answer.lower()) for pat in ABSTENTION_PATTERNS):
        return 0.0

    gold_facts = _extract_facts(golden_answer)
    ans_facts = _extract_facts(model_answer)
    if gold_facts and not gold_facts.issubset(ans_facts):
        return 0.0

    gold_neg = bool(NEGATION_RE.search(golden_answer))
    ans_neg = bool(NEGATION_RE.search(model_answer))
    if gold_neg != ans_neg and not (
        "without supervisor" in model_answer.lower()
        and "automatic" in golden_answer.lower()
    ):
        return 0.0

    gold_toks = _content_tokens(golden_answer)
    ans_toks = _content_tokens(model_answer)
    recall_tok = len(gold_toks & ans_toks) / max(len(gold_toks), 1)
    return 1.0 if recall_tok >= 0.45 else 0.0


def score_groundedness_live_check_grounding(
    model_answer: str,
    retrieved_chunks: list[dict[str, Any]],
    project_id: str,
    citation_threshold: float = 0.6,
) -> tuple[float, list[ClaimVerdict]]:
    """Live call to Agent Search Check Grounding API (<500 ms)."""
    from google.cloud import (  # type: ignore
        discoveryengine_v1 as discoveryengine,
    )

    client = discoveryengine.GroundedGenerationServiceClient()
    grounding_config = client.grounding_config_path(
        project=project_id,
        location="global",
        grounding_config="default_grounding_config",
    )
    facts = [
        discoveryengine.GroundingFact(
            fact_text=c["text"],
            attributes={
                "chunk_id": c["chunk_id"],
                "title": c.get("title", ""),
            },
        )
        for c in retrieved_chunks
    ]
    request = discoveryengine.CheckGroundingRequest(
        grounding_config=grounding_config,
        answer_candidate=model_answer,
        facts=facts,
        grounding_spec=discoveryengine.CheckGroundingSpec(
            citation_threshold=citation_threshold,
            enable_claim_level_score=True,
        ),
    )
    resp = client.check_grounding(request=request)
    verdicts: list[ClaimVerdict] = []
    for cl in resp.claims:
        cited = tuple(
            retrieved_chunks[idx]["chunk_id"]
            for idx in cl.citation_indices
            if 0 <= idx < len(retrieved_chunks)
        )
        req_check = bool(cl.grounding_check_required)
        cl_score = float(getattr(cl, "score", 1.0 if cited else 0.0))
        if not req_check:
            label = "no_rad"
        elif cited and cl_score >= citation_threshold:
            label = "supported"
        else:
            label = "unsupported"
        verdicts.append(
            ClaimVerdict(
                sentence=cl.claim_text,
                label=label,
                score=cl_score,
                cited_chunk_ids=cited,
                reason=f"CheckGrounding score={cl_score:.2f}",
            )
        )
    return float(resp.support_score), verdicts


def score_correctness_live_eval_service(
    cases: list[dict[str, Any]],
    project_id: str,
    location: str,
) -> dict[str, float]:
    """Live call to Gen AI Evaluation Service FINAL_RESPONSE_MATCH."""
    import pandas as pd  # type: ignore
    from vertexai import Client, types  # type: ignore

    client = Client(project=project_id, location=location)
    df = pd.DataFrame(
        {
            "prompt": [c["query"] for c in cases],
            "response": [c["model_answer"] for c in cases],
            "reference": [c["golden_answer"] for c in cases],
        }
    )
    result = client.evals.evaluate(
        dataset=df,
        metrics=[types.RubricMetric.FINAL_RESPONSE_MATCH],
    )
    scores: dict[str, float] = {}
    for case, row in zip(cases, result.eval_case_results):
        val = row.response_candidate_results[0].metric_results[
            "final_response_match_v3"
        ].score
        scores[case["case_id"]] = float(val)
    return scores


def localize_failure(
    retrieval: RetrievalScores,
    groundedness: float,
    correctness: float,
    recall_threshold: float = 0.8,
    grounding_threshold: float = 0.6,
    correctness_threshold: float = 0.8,
) -> tuple[str, str]:
    """2x2 RAG Failure Localization Matrix -> exact engineering fix."""
    recall_ok = retrieval.recall_at_k >= recall_threshold
    grounded_ok = groundedness >= grounding_threshold
    correct_ok = correctness >= correctness_threshold

    if recall_ok and grounded_ok and correct_ok:
        return "SHIP", "Healthy RAG — ready for CI gate"
    if (not recall_ok) and (not grounded_ok) and correct_ok:
        return "PARAMETRIC_LEAK", "Fix retriever + CheckGrounding"
    if not recall_ok and not correct_ok:
        return "RETRIEVAL_FIX", "Chunk/hybrid/rerank (not prompt)"
    if recall_ok and not grounded_ok:
        return "GENERATION_FIX", "Prompt/precision/CheckGrounding"
    if recall_ok and grounded_ok and not correct_ok:
        return "GENERATION_FIX", "Refine synthesis completeness"
    return "RETRIEVAL_FIX", "Audit missing golden chunk IDs"


def evaluate_all(
    cases: list[dict[str, Any]],
    k: int = 3,
    mode: str = "offline",
    project_id: str | None = None,
    location: str = "us-central1",
    use_eval_service: bool = False,
) -> list[CaseDiagnosis]:
    """Run deterministic IR + groundedness + correctness + 2x2 diagnosis."""
    live_correct: dict[str, float] = {}
    if mode == "live":
        if not project_id:
            raise SystemExit(
                "Live mode requires --project or GOOGLE_CLOUD_PROJECT."
            )
        if use_eval_service:
            live_correct = score_correctness_live_eval_service(
                cases, project_id, location
            )

    diagnoses: list[CaseDiagnosis] = []
    for case in cases:
        ret_ids = [c["chunk_id"] for c in case["retrieved_chunks"]]
        ret_scores = compute_retrieval_metrics(
            ret_ids, case["golden_chunk_ids"], k=k
        )
        if mode == "live":
            gnd, claims = score_groundedness_live_check_grounding(
                case["model_answer"],
                case["retrieved_chunks"],
                project_id=project_id or "",
            )
            corr = live_correct.get(
                case["case_id"],
                score_correctness_offline(
                    case["model_answer"], case["golden_answer"]
                ),
            )
        else:
            gnd, claims = score_groundedness_offline(
                case["model_answer"], case["retrieved_chunks"]
            )
            corr = score_correctness_offline(
                case["model_answer"], case["golden_answer"]
            )

        quad, hint = localize_failure(ret_scores, gnd, corr)
        diagnoses.append(
            CaseDiagnosis(
                case_id=case["case_id"],
                topic=case.get("topic", ""),
                retrieval=ret_scores,
                groundedness=gnd,
                correctness=corr,
                quadrant=quad,
                action_hint=hint,
                claims=tuple(claims),
            )
        )
    return diagnoses


def _mean(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def format_retrieval_table(results: list[CaseDiagnosis], k: int) -> str:
    lines = [
        f"STEP 1: DETERMINISTIC RETRIEVAL QUALITY (K={k}, ZERO LLM COST)",
        "=" * 74,
        f"{'CASE':<7} {'TOPIC':<25} {'R@3':>5} {'P@3':>5} {'MRR':>5} {'NDCG':>6} {'HIT':>5}",
        "-" * 74,
    ]
    for r in results:
        hit = f"#{r.retrieval.first_hit_rank}" if r.retrieval.first_hit_rank else "MISS"
        lines.append(
            f"{r.case_id:<7} {r.topic[:25]:<25} "
            f"{r.retrieval.recall_at_k:>5.2f} "
            f"{r.retrieval.precision_at_k:>5.2f} "
            f"{r.retrieval.mrr_at_k:>5.2f} "
            f"{r.retrieval.ndcg_at_k:>6.3f} {hit:>5}"
        )
    lines.append("-" * 74)
    lines.append(
        f"{'MEAN':<33} "
        f"{_mean([r.retrieval.recall_at_k for r in results]):>5.3f} "
        f"{_mean([r.retrieval.precision_at_k for r in results]):>5.3f} "
        f"{_mean([r.retrieval.mrr_at_k for r in results]):>5.3f} "
        f"{_mean([r.retrieval.ndcg_at_k for r in results]):>6.3f}"
    )
    return "\n".join(lines)


def format_groundedness_table(results: list[CaseDiagnosis], mode: str) -> str:
    tag = "CheckGrounding API" if mode == "live" else "Offline Entailment Proxy"
    lines = [
        f"STEP 2: GROUNDEDNESS VS CORRECTNESS ({tag})",
        "=" * 74,
        f"{'CASE':<7} {'GND':>5} {'CORR':>5} {'CITED CHUNKS':<18} {'CLAIM VERDICT'}",
        "-" * 74,
    ]
    for r in results:
        cites = sorted(
            {cid for cl in r.claims for cid in cl.cited_chunk_ids}
        )
        cite_str = (
            f"{cites[0]}+{len(cites)-1}"
            if len(cites) > 1
            else (cites[0] if cites else "none")
        )
        primary = next(
            (cl for cl in r.claims if cl.label in ("contradictory", "unsupported")),
            r.claims[-1],
        )
        verdict = f"{primary.label}: {primary.reason}"[:34]
        lines.append(
            f"{r.case_id:<7} {r.groundedness:>5.2f} {r.correctness:>5.2f} "
            f"{cite_str:<18} {verdict}"
        )
    lines.append("-" * 74)
    lines.append(
        f"Mean Groundedness: {_mean([r.groundedness for r in results]):.3f}  |  "
        f"Mean Final-Answer Correctness: "
        f"{_mean([r.correctness for r in results]):.3f}"
    )
    return "\n".join(lines)


def format_diagnosis_table(results: list[CaseDiagnosis]) -> str:
    counts = {"SHIP": 0, "RETRIEVAL_FIX": 0, "GENERATION_FIX": 0, "PARAMETRIC_LEAK": 0}
    lines = [
        "STEP 3: 2x2 RAG FAILURE LOCALIZATION MATRIX (KESTREL DISPATCH)",
        "=" * 74,
        f"{'CASE':<7} {'R@3':>4} {'GND':>4} {'COR':>4} {'QUADRANT':<16} {'ENGINEERING FIX'}",
        "-" * 74,
    ]
    for r in results:
        counts[r.quadrant] = counts.get(r.quadrant, 0) + 1
        lines.append(
            f"{r.case_id:<7} {r.retrieval.recall_at_k:>4.2f} "
            f"{r.groundedness:>4.2f} {r.correctness:>4.2f} "
            f"{r.quadrant:<16} {r.action_hint[:34]}"
        )
    lines.append("-" * 74)
    lines.append(
        f"SUMMARY: SHIP={counts['SHIP']}  RETRIEVAL_FIX={counts['RETRIEVAL_FIX']}  "
        f"GENERATION_FIX={counts['GENERATION_FIX']}  "
        f"PARAMETRIC_LEAK={counts['PARAMETRIC_LEAK']}"
    )
    naive_pass = sum(1 for r in results if r.correctness >= 0.8)
    true_ship = counts["SHIP"]
    lines.append(
        f"TRAP CHECK: Correctness-only passes {naive_pass}/8; "
        f"true grounded SHIP is {true_ship}/8!"
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Grade Kestrel RAG retrieval, groundedness, and correctness."
    )
    p.add_argument(
        "--step",
        choices=("retrieval", "groundedness", "diagnose", "all"),
        default="all",
        help="Which diagnostic stage to print.",
    )
    p.add_argument(
        "--mode",
        choices=("offline", "live"),
        default="offline",
        help="Offline deterministic proxy or live Google Cloud APIs.",
    )
    p.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET,
        help="Path to golden JSONL dataset.",
    )
    p.add_argument("--k", type=int, default=3, help="Top-K cutoff for IR metrics.")
    p.add_argument(
        "--project",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT"),
        help="Google Cloud project ID for --mode live.",
    )
    p.add_argument(
        "--location",
        default=os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1"),
        help="Google Cloud region for Eval Service in --mode live.",
    )
    p.add_argument(
        "--use-eval-service",
        action="store_true",
        help="In --mode live, also call Gen AI Eval FINAL_RESPONSE_MATCH.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cases = load_golden_dataset(args.dataset)
    results = evaluate_all(
        cases=cases,
        k=args.k,
        mode=args.mode,
        project_id=args.project,
        location=args.location,
        use_eval_service=args.use_eval_service,
    )
    blocks: list[str] = []
    if args.step in ("retrieval", "all"):
        blocks.append(format_retrieval_table(results, k=args.k))
    if args.step in ("groundedness", "all"):
        blocks.append(format_groundedness_table(results, mode=args.mode))
    if args.step in ("diagnose", "all"):
        blocks.append(format_diagnosis_table(results))
    print("\n\n".join(blocks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
