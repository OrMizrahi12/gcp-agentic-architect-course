#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L7.8:
Google Cloud Certified Professional Agentic Architect — Section 4.1
(ADK Eval, Gen AI Evaluation Service, Custom Autoraters, RAG 2x2 Diagnosis,
Continuous CI Gating, and Production OnlineEvaluator Governance).

Designed for a maximized 22 pt monospace terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen (strictly <= 28; 0 clipping).
- Clean Matrix green / white / amber / red-strikethrough ANSI palette.
- Terminal cursor hidden (\x1b[?25l) on entry and restored (\x1b[?25h)
  inside try/finally so no stray cursor appears during interactive runs.

Modes:
  Interactive (default, starts on Framework Matrix -> Q1..Q5 -> Scorecard):
      python3 work/section4_1_drill.py
      python3 work/section4_1_drill.py --start overview
      Keys: Enter/Space = next | b = back | o = overview | m = matrix |
            1-5 = Q1-Q5 | s = scorecard | t = traps | q = quit

  Deterministic single-screen mode (for scripting or inspection):
      python3 work/section4_1_drill.py --screen matrix
      python3 work/section4_1_drill.py --screen q1_stem
      python3 work/section4_1_drill.py --screen q1_elim
      python3 work/section4_1_drill.py --screen q1_ans
      python3 work/section4_1_drill.py --screen scorecard
      python3 work/section4_1_drill.py --screen traps
      python3 work/section4_1_drill.py --list-screens

  Automated layout check:
      python3 work/section4_1_drill.py --check-layout
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import termios
import textwrap
import time
import tty
from dataclasses import dataclass
from typing import Sequence

# ANSI 24-bit palette tuned for dark terminal (#101418 background)
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
STRIKE = "\x1b[9m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

GREEN = "\x1b[38;2;32;248;108m"      # Matrix green accent #20F86C
WHITE = "\x1b[38;2;242;245;243m"     # Primary crisp white text
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / doc ref
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint / trap badge
CORAL = "\x1b[38;2;255;107;107m"     # Eliminated distractor reason
MUTED = "\x1b[38;2;130;142;136m"     # Dimmed border / struck option
BG_CARD = "\x1b[48;2;26;34;40m"      # Crisp dark highlight strip on #101418
BG_OK = "\x1b[48;2;16;48;30m"        # Verified answer strip

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

BOX_W = 76           # Total visible width including box borders
INNER_W = BOX_W - 4  # Text width inside "│ " ... " │" (72 chars)
MAX_ROWS = 24        # Fits cleanly at 22 pt on 1920x1080 (<= 28 ceiling)
ANCHOR_ROWS = 19     # Fixed vertical anchor (= max frame height) so cards never jump


@dataclass(frozen=True)
class Option:
    letter: str
    text: str
    elim_reason: str  # Empty string for the correct option


@dataclass(frozen=True)
class DrillQuestion:
    number: int
    guide: str
    trap_tag: str
    title: str
    scenario: str
    constraint: str
    options: tuple[Option, Option, Option, Option]
    elim_order: tuple[str, str, str]
    correct: str
    correct_why: str
    doc_ref: str


QUESTIONS: tuple[DrillQuestion, ...] = (
    DrillQuestion(
        number=1,
        guide="4.1",
        trap_tag="TRAP 1: .TEST VS .EVALSET, DEFAULT EXACT (1.0) & ROUGE-1",
        title="ADK Evalsets & Semantic Match",
        scenario=(
            "Kestrel Dispatch runs two independent parcel and weather lookups "
            "in parallel across 15 multi-turn conversations, and valid replies "
            "paraphrase policy text. CI now fails on call order and wording."
        ),
        constraint=(
            "Multi-session .evalset.json + ANY_ORDER + final_response_match_v2"
        ),
        options=(
            Option(
                "A",
                "Put all 15 sessions in one .test.json with default EXACT + ROUGE.",
                "TRAP 1: .test.json=1 session; EXACT fails reorder; ROUGE fails.",
            ),
            Option(
                "B",
                "Use .evalset.json with IN_ORDER trajectory and ROUGE-1 at 0.30.",
                "IN_ORDER rejects swapped parallel calls; 0.30 passes wrong facts.",
            ),
            Option(
                "C",
                "Use .evalset.json + ANY_ORDER + final_response_match_v2 judge.",
                "",
            ),
            Option(
                "D",
                "Run UserSimulator scenarios graded with response_match_score.",
                "Reference metrics are unsupported with dynamic UserSimulator.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Multi-session .evalset.json + ANY_ORDER handles parallel reads; "
            "final_response_match_v2 grades semantic equivalence."
        ),
        doc_ref="adk.dev/evaluate/ & adk.dev/evaluate/criteria/ (ADK 2.15.1)",
    ),
    DrillQuestion(
        number=2,
        guide="4.1",
        trap_tag="TRAP 2: PROPRIETARY RUBRIC & 90% RAW-ACCURACY IMBALANCE",
        title="Prebuilt vs Custom Autorater",
        scenario=(
            "Meridian Freight must enforce three proprietary refund-cap, "
            "escalation-code, and SMS-only rules where only 10% fail. Teams "
            "need pairwise prompt rankings calibrated to human SMEs."
        ),
        constraint=(
            "Custom LLMMetric binary rubric + flip_enabled + Cohen's kappa"
        ),
        options=(
            Option(
                "A",
                "Custom LLMMetric binary rubric, flip_enabled=True, temp=0, kappa.",
                "",
            ),
            Option(
                "B",
                "Run prebuilt GENERAL_QUALITY + TOOL_USE_QUALITY at 90% accuracy.",
                "TRAP 2: Prebuilt ignores domain rules; 90% hides 0% recall (k=0).",
            ),
            Option(
                "C",
                "Vague 1-5 Likert judge on same model, high temp, no order flip.",
                "Triggers self-preference, position/verbosity bias & high variance.",
            ),
            Option(
                "D",
                "Use managed SAFETY (safety_v3) treating 1.0 as refund-compliant.",
                "SAFETY checks general harm, and safety_v3 scores 1=violated.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "Custom LLMMetric encodes proprietary rules; flip_enabled, temp=0, "
            "and Cohen's kappa verify unbiased SME alignment."
        ),
        doc_ref="docs.cloud.google.com/.../manage-metrics & configure-judge-model",
    ),
    DrillQuestion(
        number=3,
        guide="4.1",
        trap_tag="TRAP 3: RAG 2x2 DIAGNOSIS & PARAMETRIC_LEAK MASKING",
        title="RAG 2x2 Retrieval & Grounding",
        scenario=(
            "Kestrel Policy RAG scores 50% on FINAL_RESPONSE_MATCH, yet one "
            "passing reply cited a limit absent from top-3 chunks, while two "
            "failures had Recall@3 = 0.0 despite high groundedness."
        ),
        constraint=(
            "Separate zero-LLM Recall@K/NDCG@K + CheckGrounding from match"
        ),
        options=(
            Option(
                "A",
                "Rewrite the system prompt and keep grading FINAL_RESPONSE_MATCH.",
                "TRAP 3: Prompting never fixes Recall=0; match hides PARAMETRIC.",
            ),
            Option(
                "B",
                "Pay an LLM judge per chunk to calculate Recall@3 and NDCG@3.",
                "Recall@K and NDCG@K are deterministic zero-LLM IR metrics.",
            ),
            Option(
                "C",
                "Raise top_k blindly to 50 and skip Precision@K and grounding.",
                "Low Precision@K floods distractors -> GENERATION_FIX conflation.",
            ),
            Option(
                "D",
                "Gate zero-LLM Recall@K/NDCG@K + CheckGrounding/GROUNDING checks.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Zero-LLM IR isolates RETRIEVAL_FIX misses; CheckGrounding (<500ms) "
            "and GROUNDING catch GENERATION_FIX and PARAMETRIC_LEAK."
        ),
        doc_ref="docs.cloud.google.com/.../check-grounding & rubric-metric-details",
    ),
    DrillQuestion(
        number=4,
        guide="4.1",
        trap_tag="TRAP 4: RESULT NOT GATED, INFORMATIONAL METRICS & KEYS",
        title="CI Gating, Thresholds & WIF",
        scenario=(
            "A PR drops tool trajectory from 1.00 to 0.67, yet GitHub Actions "
            "merges green with exit 0. Security bans exported JSON SA keys "
            "and requires fast deterministic PR checks."
        ),
        constraint=(
            "agents-cli --fail-under (exit 1) + num_runs>=2 + keyless WIF"
        ),
        options=(
            Option(
                "A",
                "Run agents-cli with no thresholds; gate token_usage_v1 at 0.8.",
                "TRAP 4: No thresholds=NOT GATED (0); efficiency=INFORMATIONAL.",
            ),
            Option(
                "B",
                "Gate PRs via agents-cli --fail-under (exit 1), num_runs>=2, WIF.",
                "",
            ),
            Option(
                "C",
                "Store static JSON SA key (roles/editor); run 200 cases/commit.",
                "Violates keyless WIF + least privilege; 200 cases run nightly.",
            ),
            Option(
                "D",
                "Rely on untouched agents-cli infra cicd starter pr_checks.yaml.",
                "Starter pr_checks.yaml runs pytest only; add explicit eval gates.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "--fail-under exits 1 after saving reports, num_runs>=2 tames "
            "variance, and GitHub OIDC WIF removes static JSON keys."
        ),
        doc_ref="google.github.io/agents-cli/guide/evaluation/ & iam/.../wif",
    ),
    DrillQuestion(
        number=5,
        guide="4.1",
        trap_tag="TRAP 5: NO_CONTENT TRACES, UNBOUNDED CAP & P4SA SCOPE",
        title="OnlineEvaluator & P4SA IAM",
        scenario=(
            "Prod spans show latency, yet OnlineEvaluator grades zero prompts, "
            "judge spend spikes unbounded, and app devs with aiplatform.user "
            "can attach monitors to Finance agents."
        ),
        constraint=(
            "OTel EVENT_ONLY + sampling cap + Monitoring alert + custom IAM"
        ),
        options=(
            Option(
                "A",
                "Set EVENT_ONLY, cap samples, alert scores metric, custom IAM.",
                "",
            ),
            Option(
                "B",
                "Keep ENABLE_TELEMETRY=true only; leave devs on aiplatform.user.",
                "TRAP 5: NO_CONTENT drops prompts; .user grants project-wide P4SA.",
            ),
            Option(
                "C",
                "Set maxEvaluatedSamplesPerRun=0 at 100% and alert every dip.",
                "0 is unbounded spend; single-window alerts page on noisy blips.",
            ),
            Option(
                "D",
                "Run synchronous adk eval inline on every live production turn.",
                "OnlineEvaluator uses a 10-min async loop; sync blocks live UX.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "EVENT_ONLY feeds the 10-min loop, maxEvaluatedSamplesPerRun caps "
            "cost, scores alerts drift, and custom IAM limits P4SA scope."
        ),
        doc_ref="docs.cloud.google.com/.../evaluate-online & quality-alerts",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", ".test.json (1) vs .evalset.json (N); EXACT (1.0) & ROUGE-1"),
    ("Trap 2", "Prebuilt != proprietary rubric; 90% accuracy hides kappa=0"),
    ("Trap 3", "Correctness hides PARAMETRIC_LEAK; prompts != Recall@K fix"),
    ("Trap 4", "No --fail-under -> NOT GATED (0); efficiency != fail; WIF"),
    ("Trap 5", "NO_CONTENT spans; cap=0 unbounded; .user = project P4SA"),
)

# Ordered interactive walkthrough sequence: matrix -> Q1..Q5 -> scorecard -> traps
INTERACTIVE_SCREENS: tuple[str, ...] = (
    "matrix",
    "q1_stem", "q1_constraint", "q1_elim1", "q1_elim2", "q1_elim", "q1_ans",
    "q2_stem", "q2_constraint", "q2_elim1", "q2_elim2", "q2_elim", "q2_ans",
    "q3_stem", "q3_constraint", "q3_elim1", "q3_elim2", "q3_elim", "q3_ans",
    "q4_stem", "q4_constraint", "q4_elim1", "q4_elim2", "q4_elim", "q4_ans",
    "q5_stem", "q5_constraint", "q5_elim1", "q5_elim2", "q5_elim", "q5_ans",
    "scorecard",
    "traps",
)


def visible_len(text: str) -> int:
    return len(ANSI_RE.sub("", text))


def pad_ansi(text: str, width: int) -> str:
    vis = visible_len(text)
    if vis > width:
        raise ValueError(
            f"Line exceeds box width ({vis} > {width}): {ANSI_RE.sub('', text)!r}"
        )
    return text + (" " * (width - vis))


def wrap_plain(text: str, width: int) -> list[str]:
    return textwrap.wrap(
        text, width=width, break_long_words=False, break_on_hyphens=False
    )


def box_top(title: str, badge: str) -> str:
    label = f" {title} "
    right = f" {badge} "
    fill = BOX_W - 2 - len(label) - len(right)
    if fill < 1:
        raise ValueError(f"Header too wide: {title!r} / {badge!r}")
    return (
        f"{MUTED}┌{RESET}{BOLD}{GREEN}{label}{RESET}"
        f"{MUTED}{'─' * fill}{RESET}{BOLD}{CYAN}{right}{RESET}{MUTED}┐{RESET}"
    )


def box_mid(label: str = "") -> str:
    if not label:
        return f"{MUTED}├{'─' * (BOX_W - 2)}┤{RESET}"
    tag = f" {label} "
    fill = BOX_W - 2 - len(tag)
    if fill < 1:
        raise ValueError(f"Divider label too wide: {label!r}")
    return f"{MUTED}├{RESET}{BOLD}{AMBER}{tag}{RESET}{MUTED}{'─' * fill}┤{RESET}"


def box_bottom(hint: str) -> str:
    tag = f" {hint} "
    fill = BOX_W - 2 - len(tag)
    if fill < 1:
        raise ValueError(f"Footer hint too wide: {hint!r}")
    return f"{MUTED}└{'─' * fill}{tag}┘{RESET}"


def box_row(content: str, bg: str = "") -> str:
    padded = pad_ansi(content, INNER_W)
    if bg:
        padded = padded.replace(RESET, f"{RESET}{bg}")
        return f"{MUTED}│{RESET}{bg} {padded} {RESET}{MUTED}│{RESET}"
    return f"{MUTED}│{RESET} {padded} {MUTED}│{RESET}"


def render_overview_frame() -> list[str]:
    """Drill overview frame introducing Section 4.1 elimination method."""
    lines: list[str] = [
        box_top("SECTION 4.1 EXAM DRILL · OVERVIEW", "MODULE 7 CAPSTONE"),
        box_row(
            f"{BOLD}{GREEN}EVALUATING AGENTS IN DEVELOPMENT AND PRODUCTION{RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{WHITE}Exam Guide 4.1 (~22% Section 4 block) · 5 Original Scenarios{RESET}"
        ),
        box_mid("THREE-STEP ELIMINATION PROTOCOL"),
        box_row(
            f"{BOLD}{AMBER}1. Deciding Constraint:{RESET} {WHITE}Isolate scope, metric & risk in 5 sec.{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}2. Elimination by Mechanism:{RESET} {WHITE}Cut 3 distractors by exact rule.{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}3. Framework Boundary:{RESET} {WHITE}Match ADK, Eval Service, CI, or Online.{RESET}"
        ),
        box_mid("FIVE SCENARIOS COVERED LIVE"),
        box_row(f"{CYAN}Q1{RESET} {WHITE}ADK .evalset.json, ANY_ORDER & final_response_match_v2{RESET}"),
        box_row(f"{CYAN}Q2{RESET} {WHITE}Prebuilt Metrics vs Custom Autorater & Cohen's kappa{RESET}"),
        box_row(f"{CYAN}Q3{RESET} {WHITE}RAG 2x2 Localization: Zero-LLM IR, Grounding & Leaks{RESET}"),
        box_row(f"{CYAN}Q4{RESET} {WHITE}CI Gating (--fail-under), Informational Metrics & WIF{RESET}"),
        box_row(f"{CYAN}Q5{RESET} {WHITE}Prod OnlineEvaluator, EVENT_ONLY, Alerts & P4SA IAM{RESET}"),
        box_bottom("Enter: Framework Matrix | 1-5: Q | s: score | t: traps | q: quit"),
    ]
    return lines


def render_matrix_frame() -> list[str]:
    """One-screen Evaluation Framework & Metric Decision Matrix (<= 24 rows)."""
    lines: list[str] = [
        box_top("SECTION 4.1 · FRAMEWORK & METRIC SELECTOR", "L7.1 - L7.7"),
        box_row(
            f"{BOLD}{CYAN}{'FRAMEWORK':<17} {'USE WHEN':<27} {'DECIDING SIGNAL':<26}{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{BOLD}{GREEN}{'ADK Eval':<17}{RESET} {WHITE}{'Local inner loop / pytest':<27}{RESET} "
            f"{AMBER}{'.evalset + ANY_ORDER':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Gen AI Eval Svc':<17}{RESET} {WHITE}{'Managed rubrics / batch':<27}{RESET} "
            f"{AMBER}{'TOOL_USE / GROUNDING':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Custom Autorater':<17}{RESET} {WHITE}{'Proprietary policy rules':<27}{RESET} "
            f"{AMBER}{'LLMMetric + flip + kappa':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'RAG IR + Ground':<17}{RESET} {WHITE}{'Separate fetch vs synth':<27}{RESET} "
            f"{AMBER}{'Recall@K + CheckGrounding':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'CI Eval Gate':<17}{RESET} {WHITE}{'Block PR regressions':<27}{RESET} "
            f"{AMBER}{'--fail-under + WIF (1)':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'OnlineEvaluator':<17}{RESET} {WHITE}{'Prod drift & alerts':<27}{RESET} "
            f"{AMBER}{'10m + EVENT_ONLY + IAM':<26}{RESET}"
        ),
        box_mid("FAST METRIC BOUNDARY RULES (VERIFIED 2026-11-26)"),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Paraphrase -> final_response_match_v2 (ROUGE-1 lexical fails){RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Efficiency (token/latency) -> INFORMATIONAL (never fails run){RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}RAG Leak -> Recall@K=0 + Grounding=0 + Match=1 -> PARAMETRIC{RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Prod IAM -> roles/aiplatform.user grants project-wide P4SA!{RESET}"
        ),
        box_bottom("Enter: start Q1 | o: overview | 1-5: Q | s: score | t: traps"),
    ]
    return lines


def render_question_frame(q: DrillQuestion, stage: int) -> list[str]:
    """Render one deterministic question frame.

    stage:
      0 -> 1/6 READ (scenario + 4 options)
      1 -> 2/6 CONSTRAINT (highlight deciding constraint — prediction pause)
      2 -> 3/6 ELIM 1/3
      3 -> 4/6 ELIM 2/3
      4 -> 5/6 ELIM 3/3
      5 -> 6/6 VERIFIED (winning option + trap + rationale + doc ref)
    """
    stage_labels = (
        "1/6 READ",
        "2/6 CONSTRAINT",
        "3/6 ELIM 1/3",
        "4/6 ELIM 2/3",
        "5/6 ELIM 3/3",
        "6/6 VERIFIED",
    )
    eliminated = set(q.elim_order[: max(0, min(3, stage - 1))])
    verified = stage >= 5

    lines: list[str] = []
    lines.append(
        box_top(
            f"Q{q.number}/5 · SEC {q.guide} · {q.title.upper()}",
            stage_labels[stage],
        )
    )

    for sline in wrap_plain(q.scenario, INNER_W):
        lines.append(box_row(f"{WHITE}{sline}{RESET}"))

    if stage >= 1:
        lines.append(box_mid("DECIDING CONSTRAINT"))
        lines.append(
            box_row(f"{BOLD}{AMBER}> {q.constraint}{RESET}", bg=BG_CARD)
        )
    else:
        lines.append(box_mid("SCENARIO OPTIONS"))

    for opt in q.options:
        is_elim = opt.letter in eliminated
        is_win = verified and opt.letter == q.correct
        if is_win:
            lines.append(
                box_row(
                    f"{BOLD}{GREEN}OK [{opt.letter}] {opt.text}{RESET}",
                    bg=BG_OK,
                )
            )
        elif is_elim:
            lines.append(
                box_row(
                    f"{CORAL}X{RESET} {MUTED}{STRIKE}{opt.letter}. {opt.text}{RESET}"
                )
            )
            lines.append(
                box_row(f"   {CORAL}-> {opt.elim_reason}{RESET}")
            )
        else:
            lines.append(
                box_row(
                    f"{BOLD}{CYAN}{opt.letter}.{RESET} {WHITE}{opt.text}{RESET}"
                )
            )

    if verified:
        lines.append(box_mid(q.trap_tag))
        for idx, aline in enumerate(wrap_plain(q.correct_why, INNER_W - 10)):
            lead = (
                f"{BOLD}{GREEN}ANSWER {q.correct}:{RESET} "
                if idx == 0
                else "          "
            )
            lines.append(box_row(f"{lead}{WHITE}{aline}{RESET}"))
        doc_max = INNER_W - 5
        if len(q.doc_ref) > doc_max:
            raise ValueError(
                f"Q{q.number} doc_ref too long ({len(q.doc_ref)} > {doc_max})"
            )
        lines.append(box_row(f"{CYAN}DOC:{RESET} {MUTED}{q.doc_ref}{RESET}"))

    hint = "Enter: next | b: back | m: matrix | 1-5: Q | s: score | q: quit"
    lines.append(box_bottom(hint))
    return lines


def render_scorecard_frame() -> list[str]:
    """Completed 5 / 5 VERIFIED scorecard frame (hero opening & final_result)."""
    lines: list[str] = [
        box_top("SECTION 4.1 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"),
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 4.1 SCENARIOS VERIFIED LIVE{RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{WHITE}Balanced Key: Q1=C · Q2=A · Q3=D · Q4=B · Q5=A (Checked 2026-11-26){RESET}"
        ),
        box_mid("FOUR EVALUATION FRAMEWORK BOUNDARIES"),
        box_row(
            f"{CYAN}1. ADK Eval{RESET} {WHITE}(.evalset + ANY_ORDER) ->{RESET} "
            f"{CYAN}2. CI Gate{RESET} {WHITE}(--fail-under + WIF){RESET}"
        ),
        box_row(
            f"{CYAN}3. Managed/Custom{RESET} {WHITE}(LLMMetric + kappa) ->{RESET} "
            f"{CYAN}4. Online{RESET} {WHITE}(10m + EVENT_ONLY){RESET}"
        ),
        box_mid("FIVE NAMED MODULE 7 EXAM TRAPS"),
    ]
    for label, summary in FIVE_TRAPS:
        lines.append(
            box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}")
        )
    lines.append(box_mid("REUSABLE DECISION MATRIX"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}work/eval-framework-selector.md{RESET} "
            f"{MUTED}(<=76 cols · full key){RESET}"
        )
    )
    lines.append(
        box_bottom("Enter: Traps Detail | m: matrix | 1-5: Q | q: quit")
    )
    return lines


def render_traps_frame() -> list[str]:
    """Dedicated five-trap recap screen with exact mechanism & exam fix."""
    lines: list[str] = [
        box_top("MODULE 7 · FIVE NAMED EXAM TRAPS", "SECTION 4.1"),
        box_row(
            f"{BOLD}{AMBER}TRAP 1:{RESET} {WHITE}.test.json (1) vs .evalset.json (N), EXACT 1.0, ROUGE-1{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Use .evalset.json + ANY_ORDER + final_response_match_v2.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 2:{RESET} {WHITE}Prebuilt != proprietary rubric; 90% accuracy hides kappa=0{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Custom LLMMetric binary rubric, flip_enabled, temp=0, kappa.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 3:{RESET} {WHITE}Match-only hides PARAMETRIC_LEAK; prompts != Recall@K fix{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Gate zero-LLM Recall@K/NDCG@K + CheckGrounding/GROUNDING.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 4:{RESET} {WHITE}No --fail-under -> NOT GATED (0); efficiency=INFORMATIONAL{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Require --fail-under (exit 1), num_runs>=2 & keyless WIF.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 5:{RESET} {WHITE}NO_CONTENT spans; cap=0 unbounded; .user = project P4SA{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}EVENT_ONLY + cap + scores alert + custom IAM / .viewer devs.{RESET}"
        ),
        box_bottom("Press q to exit | s: scorecard | m: matrix | 1-5: Q"),
    ]
    return lines


def render_screen(name: str) -> list[str]:
    """Render any named deterministic screen."""
    key = name.strip().lower()
    if key == "overview":
        return render_overview_frame()
    if key == "matrix":
        return render_matrix_frame()
    if key == "scorecard":
        return render_scorecard_frame()
    if key == "traps":
        return render_traps_frame()

    m = re.fullmatch(r"q([1-5])_(stem|constraint|elim1|elim2|elim3|elim|ans)", key)
    if m:
        q = QUESTIONS[int(m.group(1)) - 1]
        stage_map = {
            "stem": 0,
            "constraint": 1,
            "elim1": 2,
            "elim2": 3,
            "elim3": 4,
            "elim": 4,
            "ans": 5,
        }
        return render_question_frame(q, stage_map[m.group(2)])

    raise ValueError(
        f"Unknown screen {name!r}. Run --list-screens for valid screen names."
    )


def all_screen_names() -> list[str]:
    names = ["overview", "matrix"]
    for n in range(1, 6):
        names.extend(
            [
                f"q{n}_stem",
                f"q{n}_constraint",
                f"q{n}_elim1",
                f"q{n}_elim2",
                f"q{n}_elim",
                f"q{n}_ans",
            ]
        )
    names.extend(["scorecard", "traps"])
    return names


def check_all_frames() -> tuple[int, int, int]:
    """Validate every screen frame fits width <= 76 cols and height <= 24 rows."""
    names = all_screen_names()
    max_w = 0
    max_h = 0
    for name in names:
        flines = render_screen(name)
        if len(flines) > MAX_ROWS:
            raise AssertionError(
                f"Frame {name} has {len(flines)} rows (max {MAX_ROWS})"
            )
        max_h = max(max_h, len(flines))
        for idx, ln in enumerate(flines, 1):
            w = visible_len(ln)
            if w > BOX_W:
                raise AssertionError(
                    f"Frame {name} line {idx} width {w} > {BOX_W}: "
                    f"{ANSI_RE.sub('', ln)!r}"
                )
            max_w = max(max_w, w)
    return len(names), max_w, max_h


def display_frame(
    lines: Sequence[str],
    clear: bool = True,
    center: bool = True,
    anchor_rows: int = ANCHOR_ROWS,
) -> None:
    pad_left = ""
    pad_top = ""
    if center and sys.stdout.isatty():
        cols, rows = shutil.get_terminal_size((BOX_W, MAX_ROWS))
        left_n = max(0, (cols - BOX_W) // 2)
        target_top = max(1, (rows - anchor_rows) // 2)
        top_n = min(target_top, max(0, rows - len(lines)))
        pad_left = " " * left_n
        pad_top = "\n" * top_n
    if clear:
        sys.stdout.write("\x1b[2J\x1b[H")
    sys.stdout.write(pad_top + "\n".join(pad_left + ln for ln in lines) + "\n")
    sys.stdout.flush()


def read_key() -> str:
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == "\x03":
            return "q"
        return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def run_interactive(start_screen: str = "matrix") -> int:
    """Step through drill screens with hidden cursor restored in try/finally."""
    seq = list(INTERACTIVE_SCREENS)
    if start_screen == "overview":
        seq = ["overview", *seq]
        idx = 0
    elif start_screen in seq:
        idx = seq.index(start_screen)
    else:
        raise ValueError(f"Invalid --start screen: {start_screen!r}")

    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()
    try:
        while True:
            display_frame(render_screen(seq[idx]), clear=True)
            key = read_key()
            if key in ("q", "Q"):
                return 0
            if key in ("o", "O"):
                if "overview" not in seq:
                    seq.insert(0, "overview")
                idx = seq.index("overview")
                continue
            if key in ("m", "M"):
                idx = seq.index("matrix")
                continue
            if key in ("s", "S"):
                idx = seq.index("scorecard")
                continue
            if key in ("t", "T"):
                idx = seq.index("traps")
                continue
            if key in ("1", "2", "3", "4", "5"):
                idx = seq.index(f"q{key}_stem")
                continue
            if key in ("b", "B"):
                idx = max(0, idx - 1)
                continue
            if key in ("\r", "\n", " ", "n", "N"):
                if idx >= len(seq) - 1:
                    return 0
                idx += 1
    finally:
        sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
        sys.stdout.flush()


def run_single_screen(name: str, clear: bool, hold: float) -> int:
    lines = render_screen(name)
    hide = hold > 0 or (clear and sys.stdout.isatty())
    if hide:
        sys.stdout.write(HIDE_CURSOR)
        sys.stdout.flush()
    try:
        display_frame(lines, clear=clear)
        if hold > 0:
            time.sleep(hold)
        return 0
    finally:
        if hide:
            sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
            sys.stdout.flush()


def run_auto_preview(delay: float, clear: bool) -> int:
    frames_n, max_w, max_h = check_all_frames()
    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()
    try:
        for name in all_screen_names():
            display_frame(render_screen(name), clear=clear)
            if delay > 0:
                time.sleep(delay)
    finally:
        sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
        sys.stdout.flush()
    sys.stdout.write(
        f"\nLAYOUT CHECK PASS: {frames_n} frames | "
        f"max_width={max_w}/{BOX_W} cols | max_height={max_h}/{MAX_ROWS} rows "
        f"(0 lines > {BOX_W} chars, 0 wraps, 0 overflows)\n"
    )
    sys.stdout.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Section 4.1 Interactive Exam Drill Runner (L7.8)"
    )
    parser.add_argument(
        "--screen",
        help="Render one named screen (overview, matrix, q1_stem..q5_ans, scorecard, traps).",
    )
    parser.add_argument(
        "--start",
        default="matrix",
        help="Starting screen for interactive mode (default: matrix).",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=0.0,
        help="Optional seconds to hold --screen before restoring cursor.",
    )
    parser.add_argument(
        "--list-screens",
        action="store_true",
        help="Print every supported --screen name and exit.",
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Validate every screen fits <= 76 cols and <= 24 rows.",
    )
    parser.add_argument(
        "--auto-preview",
        action="store_true",
        help="Render every screen sequentially and validate layout.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Delay in seconds between screens for --auto-preview.",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not emit clear-screen ANSI escape.",
    )
    parser.add_argument(
        "--question",
        type=int,
        choices=(1, 2, 3, 4, 5),
        help="Shortcut for --screen qN_ans.",
    )
    parser.add_argument(
        "--scorecard",
        action="store_true",
        help="Shortcut for --screen scorecard.",
    )
    args = parser.parse_args()

    if args.list_screens:
        for name in all_screen_names():
            print(name)
        return 0
    if args.check_layout and not args.auto_preview:
        frames_n, max_w, max_h = check_all_frames()
        print(
            f"LAYOUT CHECK PASS: {frames_n} frames | "
            f"max_width={max_w}/{BOX_W} cols | max_height={max_h}/{MAX_ROWS} rows "
            f"(0 lines > {BOX_W} chars, 0 wraps, 0 overflows)"
        )
        return 0
    if args.screen:
        check_all_frames()
        return run_single_screen(
            args.screen, clear=not args.no_clear, hold=args.hold
        )
    if args.scorecard:
        check_all_frames()
        return run_single_screen(
            "scorecard", clear=not args.no_clear, hold=args.hold
        )
    if args.question is not None:
        check_all_frames()
        return run_single_screen(
            f"q{args.question}_ans", clear=not args.no_clear, hold=args.hold
        )
    if args.auto_preview:
        return run_auto_preview(
            delay=args.delay, clear=not args.no_clear and sys.stdout.isatty()
        )
    check_all_frames()
    return run_interactive(start_screen=args.start)


if __name__ == "__main__":
    raise SystemExit(main())
