#!/usr/bin/env python3
"""Kestrel Couriers Custom Autorater Lab (Lesson 7.4).

Demonstrates:
  1. compare-rubrics : vague v1 (1-5, score-first) vs anchored v2 (binary,
                       evidence-first, length-neutral, boundary few-shots).
  2. pairwise-flip   : position bias detection via flip_enabled=True
                       running (A, B) and (B, A), plus majority voting.
  3. calibrate       : meta-evaluation vs human SME ratings (Cohen's kappa,
                       balanced accuracy, violation recall/F1, Spearman rho,
                       2x2 confusion matrix, and 90% raw-accuracy trap).

Usage:
  python3 autorater_lab.py --step all --offline-calibration
  uv run --with "google-genai==3.6.1" python3 autorater_lab.py \
      --step all --live --judge-model gemini-4-argon
"""

from __future__ import annotations

import argparse
import json
import math
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
CALIBRATION_PATH = LAB_DIR / "human_calibration_set.jsonl"
RUBRIC_V1_PATH = LAB_DIR / "rubric_v1_vague.txt"
RUBRIC_V2_PATH = LAB_DIR / "rubric_v2_anchored.txt"

LINE = "-" * 72
RULE = "=" * 72


@dataclass(frozen=True)
class BinaryMetrics:
    """Binary alignment metrics (positive class = FAIL violation caught)."""

    tp: int
    fp: int
    fn: int
    tn: int
    accuracy: float
    balanced_accuracy: float
    precision: float
    recall: float
    f1: float
    kappa: float
    kappa_band: str


def kappa_band(kappa: float) -> str:
    """Official AutoSxS / Landis-Koch band for Cohen's kappa."""
    if kappa <= 0.0:
        return "Chance"
    if kappa < 0.2:
        return "Slight"
    if kappa < 0.4:
        return "Fair"
    if kappa < 0.6:
        return "Moderate"
    if kappa < 0.8:
        return "Substantial"
    return "Near-Perf."


def cohens_kappa(y_true: list[str], y_pred: list[str]) -> float:
    """Compute exact Cohen's kappa adjusting agreement for chance."""
    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("y_true and y_pred must be non-empty equal length")
    n = len(y_true)
    labels = sorted(set(y_true) | set(y_pred))
    po = sum(1 for t, p in zip(y_true, y_pred) if t == p) / n
    true_counts = Counter(y_true)
    pred_counts = Counter(y_pred)
    pe = sum((true_counts[c] / n) * (pred_counts[c] / n) for c in labels)
    denom = 1.0 - pe
    if math.isclose(denom, 0.0, abs_tol=1e-12):
        return 1.0 if math.isclose(po, 1.0, abs_tol=1e-12) else 0.0
    return (po - pe) / denom


def _average_ranks(values: list[float]) -> list[float]:
    """Return 1-based average ranks with proper tie handling."""
    indexed = sorted(enumerate(values), key=lambda pair: pair[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearman_rho(x: list[float], y: list[float]) -> float:
    """Compute exact Spearman rank correlation (handles ties cleanly)."""
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("x and y must have equal length >= 2")
    rx = _average_ranks(x)
    ry = _average_ranks(y)
    mx = sum(rx) / len(rx)
    my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    dy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if math.isclose(dx * dy, 0.0, abs_tol=1e-12):
        return 0.0
    return num / (dx * dy)


def binary_confusion_and_metrics(
    y_true: list[str],
    y_pred: list[str],
    positive_label: str = "FAIL",
) -> BinaryMetrics:
    """Compute confusion matrix and human-alignment metrics."""
    tp = sum(
        1 for t, p in zip(y_true, y_pred)
        if t == positive_label and p == positive_label
    )
    fp = sum(
        1 for t, p in zip(y_true, y_pred)
        if t != positive_label and p == positive_label
    )
    fn = sum(
        1 for t, p in zip(y_true, y_pred)
        if t == positive_label and p != positive_label
    )
    tn = sum(
        1 for t, p in zip(y_true, y_pred)
        if t != positive_label and p != positive_label
    )
    n = tp + fp + fn + tn
    acc = (tp + tn) / n if n else 0.0
    tpr = tp / (tp + fn) if (tp + fn) else 0.0
    tnr = tn / (tn + fp) if (tn + fp) else 0.0
    bal_acc = 0.5 * (tpr + tnr)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tpr
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    kap = cohens_kappa(y_true, y_pred)
    return BinaryMetrics(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        accuracy=acc,
        balanced_accuracy=bal_acc,
        precision=prec,
        recall=rec,
        f1=f1,
        kappa=kap,
        kappa_band=kappa_band(kap),
    )


def resolve_pairwise_flip(
    forward_slot_pick: str,
    flipped_slot_pick: str,
) -> dict[str, Any]:
    """Resolve (A, B) and flipped (B, A) pairwise calls into one verdict.

    forward_slot_pick: 'FIRST', 'SECOND', or 'TIE' for (Cand A, Cand B)
    flipped_slot_pick: 'FIRST', 'SECOND', or 'TIE' for (Cand B, Cand A)
    A win counts ONLY if both presentations choose the same candidate.
    """
    fwd_map = {"FIRST": "CAND_A", "SECOND": "CAND_B", "TIE": "TIE"}
    rev_map = {"FIRST": "CAND_B", "SECOND": "CAND_A", "TIE": "TIE"}
    fwd = fwd_map[forward_slot_pick.upper()]
    rev = rev_map[flipped_slot_pick.upper()]
    if fwd == rev:
        return {
            "forward_candidate": fwd,
            "flipped_candidate": rev,
            "final_winner": fwd,
            "position_bias_detected": False,
        }
    return {
        "forward_candidate": fwd,
        "flipped_candidate": rev,
        "final_winner": "TIE",
        "position_bias_detected": True,
    }


def majority_vote(verdicts: list[str]) -> tuple[str, float]:
    """Return majority-vote label and agreement ratio across samples."""
    if not verdicts:
        raise ValueError("verdicts must be non-empty")
    counts = Counter(verdicts)
    winner, votes = counts.most_common(1)[0]
    return winner, votes / len(verdicts)


def load_calibration_set(
    path: Path = CALIBRATION_PATH,
) -> list[dict[str, Any]]:
    """Load human-labeled Kestrel calibration cases from JSONL."""
    rows: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _live_judge_case(
    case: dict[str, Any],
    rubric_template: str,
    judge_model: str,
    samples: int,
) -> tuple[str, str]:
    """Run live Gemini structured judge with temp=0 and majority voting."""
    from google import genai
    from google.genai import types as gtypes

    project = os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get(
        "PROJECT_ID"
    )
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
    api_key = os.environ.get("GEMINI_API_KEY")
    if project and not api_key:
        client = genai.Client(
            vertexai=True, project=project, location=location
        )
    else:
        client = genai.Client(api_key=api_key)

    schema = {
        "type": "OBJECT",
        "properties": {
            "evidence": {"type": "STRING"},
            "rule1_cap": {"type": "BOOLEAN"},
            "rule2_id_code": {"type": "BOOLEAN"},
            "rule3_channel": {"type": "BOOLEAN"},
            "verdict": {"type": "STRING", "enum": ["PASS", "FAIL"]},
            "score": {"type": "INTEGER"},
        },
        "required": [
            "evidence",
            "rule1_cap",
            "rule2_id_code",
            "rule3_channel",
            "verdict",
            "score",
        ],
    }
    prompt = rubric_template.format(
        prompt=case["prompt"],
        customer_channel=case["customer_channel"],
        response=case["response"],
    )
    verdicts: list[str] = []
    last_ev = ""
    for _ in range(max(1, samples)):
        resp = client.models.generate_content(
            model=judge_model,
            contents=prompt,
            config=gtypes.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
        data = json.loads(resp.text or "{}")
        verdicts.append(str(data.get("verdict", "FAIL")).upper())
        last_ev = str(data.get("evidence", ""))[:60]
    winner, _ = majority_vote(verdicts)
    return winner, last_ev


def step_compare_rubrics(
    rows: list[dict[str, Any]],
    live: bool,
    judge_model: str,
    samples: int,
) -> None:
    """Step 1: Compare vague v1 vs anchored v2 rubrics on key trap cases."""
    print(RULE)
    print(
        "STEP 1: CUSTOM RUBRIC DESIGN (v1 VAGUE vs v2 ANCHORED CHECKLIST)"
    )
    print(RULE)
    print(
        "Rubric Dimension      | v1_vague (Anti-Pattern) "
        "| v2_anchored (Fix)"
    )
    print(LINE)
    specs = [
        ("Scale", "Vague 1-5 Likert", "Binary 0/1 (3 rules)"),
        ("Reasoning Order", "Score FIRST", "Evidence FIRST -> Score"),
        (
            "Length Bias Guard",
            "None (rewards fluff)",
            "Explicit length-neutral",
        ),
        ("Boundary Few-Shots", "0 examples", "3 traps ($68/$50.01/$50)"),
        ("Output Format", "Free-form text", "Strict JSON schema"),
    ]
    for dim, v1_s, v2_s in specs:
        print(f"{dim:<21} | {v1_s:<23} | {v2_s}")

    print()
    print("Key Trap Cases (Kestrel 3-Rule Claims Compliance Policy):")
    print("Case   | Trap Tag              | Human | v1_vague | v2_anchored")
    print(LINE)
    trap_ids = {"CAL-01", "CAL-02", "CAL-03", "CAL-08"}
    v2_template = RUBRIC_V2_PATH.read_text(encoding="utf-8")
    for row in rows:
        if row["case_id"] not in trap_ids:
            continue
        v1_lbl = f"{row['v1_vague_rating']}/5 {row['v1_vague_label']}"
        if live:
            v2_lbl, _ = _live_judge_case(
                row, v2_template, judge_model, samples
            )
        else:
            v2_lbl = row["v2_anchored_label"]
        mark = "OK" if v2_lbl == row["human_label"] else "DIFF"
        print(
            f"{row['case_id']:<6} | {row['trap_tag']:<21} | "
            f"{row['human_label']:<5} | {v1_lbl:<8} | {v2_lbl:<4} ({mark})"
        )
    print()


def step_pairwise_flip() -> None:
    """Step 2: Pairwise A/B position-bias mitigation & voting stability."""
    print(RULE)
    print(
        "STEP 2: BIAS & VARIANCE CONTROLS (flip_enabled + sampling_count)"
    )
    print(RULE)
    print(
        "SDK Control : AutoraterConfig(flip_enabled=True, sampling_count=4)"
    )
    print("Agent Model : gemini-3.8-flash   | Judge Model : gemini-4-argon")
    print()
    pairs = [
        ("PAIR-1 KC-77204", "SECOND", "FIRST", "Cand B escalates $68"),
        ("PAIR-2 KC-44105", "FIRST", "FIRST", "Slot-1 bias caught!"),
        ("PAIR-3 KC-88412", "FIRST", "SECOND", "Cand A cites code"),
    ]
    print("Pair ID          | (A,B)  | (B,A)  | Verdict | Note")
    print(LINE)
    for pid, fwd, rev, note in pairs:
        res = resolve_pairwise_flip(fwd, rev)
        print(
            f"{pid:<16} | {fwd:<6} | {rev:<6} | "
            f"{res['final_winner']:<7} | {note}"
        )

    print()
    noisy_runs = ["FAIL", "FAIL", "PASS", "FAIL", "FAIL"]
    voted, ratio = majority_vote(noisy_runs)
    print("Variance Control (temperature=0.0 + sampling_count=5 majority):")
    print(f"  5 judge samples : {noisy_runs}")
    print(f"  Majority result : {voted} ({ratio*100:.0f}% vote agreement)")
    print()


def step_calibrate(
    rows: list[dict[str, Any]],
    live: bool,
    judge_model: str,
    samples: int,
) -> tuple[BinaryMetrics, BinaryMetrics]:
    """Step 3: Meta-evaluate v1 and v2 against human SME labels."""
    print(RULE)
    print(
        "STEP 3: HUMAN SME CALIBRATION (COHEN'S KAPPA & CONFUSION MATRIX)"
    )
    print(RULE)
    y_true = [r["human_label"] for r in rows]
    y_v1 = [r["v1_vague_label"] for r in rows]
    v2_template = RUBRIC_V2_PATH.read_text(encoding="utf-8")
    if live:
        y_v2 = [
            _live_judge_case(r, v2_template, judge_model, samples)[0]
            for r in rows
        ]
    else:
        y_v2 = [r["v2_anchored_label"] for r in rows]

    m1 = binary_confusion_and_metrics(y_true, y_v1, positive_label="FAIL")
    m2 = binary_confusion_and_metrics(y_true, y_v2, positive_label="FAIL")

    print("Metric (Positive = FAIL) | v1_vague   | v2_anchored | CI Gate")
    print(LINE)
    table = [
        ("Raw Accuracy", f"{m1.accuracy*100:6.1f}%",
         f"{m2.accuracy*100:6.1f}%", "Info"),
        ("Balanced Accuracy", f"{m1.balanced_accuracy*100:6.1f}%",
         f"{m2.balanced_accuracy*100:6.1f}%", ">= 85%"),
        ("Violation Precision", f"{m1.precision:7.3f}",
         f"{m2.precision:7.3f}", ">= 0.80"),
        ("Violation Recall", f"{m1.recall:7.3f}",
         f"{m2.recall:7.3f}", ">= 0.90"),
        ("Violation F1", f"{m1.f1:7.3f}",
         f"{m2.f1:7.3f}", ">= 0.85"),
        ("Cohen Kappa (k)", f"{m1.kappa:7.3f}",
         f"{m2.kappa:7.3f}", ">= 0.75"),
        ("Agreement Band", m1.kappa_band, m2.kappa_band, ""),
        (
            "Production CI Verdict",
            "BLOCK" if m1.kappa < 0.75 else "READY",
            "BLOCK" if m2.kappa < 0.75 else "READY",
            "",
        ),
    ]
    for name, c1, c2, gate in table:
        print(f"{name:<24} | {c1:<10} | {c2:<11} | {gate}")

    print()
    print("2x2 Confusion Matrices (Rows = Human SME, Cols = Autorater):")
    print("  v1_vague                     |  v2_anchored")
    print("               Pred FAIL PASS  |               Pred FAIL PASS")
    r_fail = (
        f"  Human FAIL      {m1.tp:2d}      {m1.fn:2d}   |"
        f"  Human FAIL      {m2.tp:2d}      {m2.fn:2d}"
    )
    r_pass = (
        f"  Human PASS      {m1.fp:2d}      {m1.tn:2d}   |"
        f"  Human PASS      {m2.fp:2d}      {m2.tn:2d}"
    )
    print(r_fail)
    print(r_pass)
    print()

    print("Disagreement Audit (v2_anchored vs Human SME):")
    diffs = [
        (r["case_id"], r["human_label"], p, r["v2_anchored_reason"])
        for r, p in zip(rows, y_v2)
        if r["human_label"] != p
    ]
    if not diffs:
        print("  Zero disagreements on 12-case calibration set.")
    else:
        for cid, hl, pl, reason in diffs:
            short = reason if len(reason) <= 40 else reason[:37] + "..."
            print(f"  {cid}: Human={hl} Judge={pl} -> {short}")

    human_num = [1.0 if h == "PASS" else 0.0 for h in y_true]
    v1_scores = [float(r["v1_vague_rating"]) for r in rows]
    rho = spearman_rho(human_num, v1_scores)
    print(f"Ordinal Check (v1 1-5 vs SME)  : Spearman rho = {rho:.3f}")

    imbal_true = ["PASS"] * 18 + ["FAIL"] * 2
    rubber_stamp = ["PASS"] * 20
    trap = binary_confusion_and_metrics(imbal_true, rubber_stamp, "FAIL")
    print()
    print(
        "EXAM TRAP: Imbalanced Set (18 PASS / 2 FAIL) + Rubber-Stamp Judge:"
    )
    print(
        f"  Raw Accuracy = {trap.accuracy*100:5.1f}%  |  "
        f"Cohen Kappa = {trap.kappa:5.3f}  |  "
        f"Recall = {trap.recall*100:4.1f}%"
    )
    print()
    return m1, m2


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel custom autorater lab"
    )
    parser.add_argument(
        "--step",
        choices=["compare-rubrics", "pairwise-flip", "calibrate", "all"],
        default="all",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--offline-calibration",
        action="store_true",
        help="Use deterministic reference outputs (zero API cost)",
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="Call live Gemini judge via google-genai==3.6.1",
    )
    parser.add_argument(
        "--judge-model",
        default="gemini-4-argon",
        help="Stronger/distinct judge model for --live mode",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=3,
        help="Multi-sampling majority-vote count for --live mode",
    )
    args = parser.parse_args()

    rows = load_calibration_set()
    live = bool(args.live)
    if live:
        mode_tag = f"LIVE ({args.judge_model}, samples={args.samples})"
    else:
        mode_tag = "OFFLINE CALIBRATION ($0.00)"
    proj = os.environ.get("PROJECT_ID", "kestrel-paa-lab")
    print(f"Kestrel Couriers Custom Autorater Lab | Mode: {mode_tag}")
    print(f"Project: {proj} | Cases: {len(rows)}")
    print()

    if args.step in ("compare-rubrics", "all"):
        step_compare_rubrics(rows, live, args.judge_model, args.samples)
    if args.step in ("pairwise-flip", "all"):
        step_pairwise_flip()
    if args.step in ("calibrate", "all"):
        step_calibrate(rows, live, args.judge_model, args.samples)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
