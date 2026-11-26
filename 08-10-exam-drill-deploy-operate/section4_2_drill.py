#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L8.10:
Google Cloud Certified Professional Agentic Architect — Section 4.2
(Runtime Selection & Hard Limits, Safe Release & OTel Spans, Reasoning Loops &
VPC-SC/429 Triage, Drift & Loss Clustering, Cost/Cache/Six Consumption Tiers).

Designed for a maximized 22 pt monospace terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen (strictly <= 28; 0 clipping).
- Clean Matrix green / white / amber / red-strikethrough ANSI palette.
- Terminal cursor hidden (\x1b[?25l) on entry and restored (\x1b[?25h)
  inside try/finally so no stray cursor appears during interactive runs.

Modes:
  Interactive (default, starts on Deploy & Operate Matrix -> Q1..Q5 -> Scorecard):
      python3 work/section4_2_drill.py
      python3 work/section4_2_drill.py --start overview
      Keys: Enter/Space = next | b = back | o = overview | m = matrix |
            1-5 = Q1-Q5 | s = scorecard | t = traps | q = quit

  Deterministic single-screen mode (for scripting or inspection):
      python3 work/section4_2_drill.py --screen overview
      python3 work/section4_2_drill.py --screen matrix
      python3 work/section4_2_drill.py --screen q1_stem
      python3 work/section4_2_drill.py --screen q1_elim
      python3 work/section4_2_drill.py --screen q1_ans
      python3 work/section4_2_drill.py --screen scorecard
      python3 work/section4_2_drill.py --screen traps
      python3 work/section4_2_drill.py --list-screens

  Automated layout check:
      python3 work/section4_2_drill.py --check-layout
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
BG_CARD = "\x1b[48;2;26;34;40m"      # Crisp full-width dark highlight strip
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
        guide="4.2",
        trap_tag="TRAP 1: EPHEMERAL RAM, 60-MIN CAP, 0 MCP/GPU & GEMINI API-ONLY",
        title="Runtime Limits & Sessions",
        scenario=(
            "Kestrel Dispatch on Cloud Run loses context after scale-to-zero; "
            "a 4-hour nightly reconciliation run hits HTTP 504, and the team "
            "must host a private custom Streamable HTTP MCP server at low ops."
        ),
        constraint=(
            "Cloud Run + --session_service_uri + Jobs (<=168h) + Streamable MCP"
        ),
        options=(
            Option(
                "A",
                "Enable --session-affinity and raise Service timeout to 4 hours.",
                "TRAP 1: Affinity keeps RAM ephemeral; Services cap at 60m (3600s).",
            ),
            Option(
                "B",
                "Set --session_service_uri (DB/AE), host MCP on Service, use Jobs.",
                "",
            ),
            Option(
                "C",
                "Host custom MCP server and self-hosted Gemini on Agent Runtime.",
                "Agent Runtime hosts 0 custom MCP & 0 GPUs; Gemini is API-only.",
            ),
            Option(
                "D",
                "Move all three workloads to GKE to self-host Gemini on GPUs.",
                "Gemini can NEVER be self-hosted on GKE/Cloud Run; GKE adds ops.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Persistent DB/agentengine:// sessions survive scale-to-zero, "
            "Services host Streamable HTTP MCP, and Jobs run up to 168 h."
        ),
        doc_ref="adk.dev/deploy/cloud-run/ & .../choose-agentic-ai-architecture",
    ),
    DrillQuestion(
        number=2,
        guide="4.2",
        trap_tag="TRAP 2: :LATEST, APPROVER ROLE, AGENT_ENGINE CLI & NO_CONTENT",
        title="Safe Release & OTel Spans",
        scenario=(
            "After a canary push of Dispatch, latency hits 4.2 s (2.8 s in an "
            "external carrier tool). Leadership wants digest-pinned staging "
            "approvals, zero-rebuild rollback, and trace-correlated spans."
        ),
        constraint=(
            "@sha256 + roles/clouddeploy.approver + --to-revisions + --otel"
        ),
        options=(
            Option(
                "A",
                "Promote :latest, grant releaser to approve, use --trace_to_cloud.",
                "TRAP 2: :latest drifts; releaser/operator omit approve; flag old.",
            ),
            Option(
                "B",
                "Swap to smaller LLM, DELETE ?force=true, read plain stdout logs.",
                "2.8s is execute_tool (not call_llm); ?force=true wipes state/ID.",
            ),
            Option(
                "C",
                "Deploy via adk deploy agent_runtime; keep NO_CONTENT for audit.",
                "CLI stays adk deploy agent_engine; NO_CONTENT omits payloads.",
            ),
            Option(
                "D",
                "Pin @sha256, approver role, --to-revisions=PREV=100, OTel trace.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "@sha256 + Target.requireApproval (approver) gates prod; "
            "--to-revisions rolls back fast; --otel_to_cloud isolates tools."
        ),
        doc_ref="docs.cloud.google.com/deploy/.../iam-roles & .../runtime/tracing",
    ),
    DrillQuestion(
        number=3,
        guide="4.2",
        trap_tag="TRAP 3: DURATION ALERT != LOOP BREAKER, VPC-SC 403 & PAYGO 429",
        title="Loops, VPC-SC 403 & 429",
        scenario=(
            "Dispatch stalls in a 40-step check_carrier loop, logs emit HTTP "
            "403 with vpcServiceControlsUniqueIdentifier, and regional bursts "
            "hit HTTP 429 on Standard PayGo (formerly DSQ)."
        ),
        constraint=(
            "RunConfig(max_llm_calls) + App(plugins) + VPC-SC rule + global"
        ),
        options=(
            Option(
                "A",
                "Bound max_llm_calls + App(plugins), VPC-SC rule, backoff+global.",
                "",
            ),
            Option(
                "B",
                "Add a Cloud Monitoring duration alert and set max_llm_calls=0.",
                "TRAP 3: Alert never stops loops; <=0 disables max_llm_calls!",
            ),
            Option(
                "C",
                "Grant roles/editor for 403 and file a Standard PayGo QIR for 429.",
                "IAM ignores VPC-SC 403; Standard PayGo (DSQ) has no fixed QIR.",
            ),
            Option(
                "D",
                "Pass plugins to Runner(plugins=...), auto-retry writes on 504.",
                "Runner(plugins=...) deprecated (use App); write retries double.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "max_llm_calls + BasePlugin on App stop loops in-flight; VPC-SC "
            "needs perimeter rules; global + jitter backoff tame 429 bursts."
        ),
        doc_ref="docs.cloud.google.com/.../troubleshooting & .../error-code-429",
    ),
    DrillQuestion(
        number=4,
        guide="4.2",
        trap_tag="TRAP 4: PROMPT HACKS VS GLOBAL LOSS CLUSTERS & MODEL PINNING",
        title="Drift & Loss Clustering",
        scenario=(
            "After an upstream API switched delay credits to cents and a model "
            "alias drifted, 18 eval traces fail with 100x payouts, invented "
            "ETAs on empty lookups, and stale 2025 policy limits."
        ),
        constraint=(
            "generate_loss_clusters (global) + fix tool/RAG layer + pin GA"
        ),
        options=(
            Option(
                "A",
                "Patch prompt to divide by 100 and keep auto-updated model alias.",
                "TRAP 4: Prompt hacks regress USD tools; aliases drift silently.",
            ),
            Option(
                "B",
                "Run generate_loss_clusters in us-central1; debug 1 chat by hand.",
                "generate_loss_clusters is global-only; anecdotes miss patterns.",
            ),
            Option(
                "C",
                "Cluster in global, fix tool/abstention/RAG filter, pin GA + CI.",
                "",
            ),
            Option(
                "D",
                "Disable RAG metadata filter; run grounding_v2 without context.",
                "Stale 2025 chunks stay active; missing context drops score to 0.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Global loss clusters rank root causes; tool normalization, "
            "abstention, RAG metadata filter, and pinned GA models pass CI."
        ),
        doc_ref="docs.cloud.google.com/.../view-results & .../models/model-versions",
    ),
    DrillQuestion(
        number=5,
        guide="4.2",
        trap_tag="TRAP 5: FLEX/DEFERRED LIMITS, PREFIX BUST & GEMINI 4 BUDGET=400",
        title="Cost, Cache & Six Tiers",
        scenario=(
            "Kestrel runs Gemini 4 Neon for two workloads: an EU-resident "
            "nightly audit of 100K logs at lowest cost, and a 20-turn live "
            "chat needing high prefix cache hits and burst SLAs."
        ),
        constraint=(
            "Regional Batch (97.5%) + PT/Priority + static-first + compact"
        ),
        options=(
            Option(
                "A",
                "Run EU audit on Flex or Deferred Tier; set thinking_budget=256.",
                "TRAP 5: Flex skips G4; both global-only; thinking_budget = 400.",
            ),
            Option(
                "B",
                "Regional Batch for EU; PT+Priority bursts, static-first, compact.",
                "",
            ),
            Option(
                "C",
                "Put live timestamps first in prompt; buy 1-yr PT for burst peak.",
                "Dynamic prefix busts cache every turn; peak PT wastes idle GSU.",
            ),
            Option(
                "D",
                "Run EU audit on Standard PayGo global; set thinking_level=MIN.",
                "Global breaks EU & skips 50% Batch cut; G4 Neon lacks MINIMAL.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Regional Batch supports EU + Gemini 4 (up to 97.5% cached off); "
            "PT + Priority 1.8x, static-first & compaction cut live cost."
        ),
        doc_ref="docs.cloud.google.com/.../consumption-options & .../batch-inference",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "Cloud Run RAM/60m cap; AR 0 GPU/MCP; Gemini API-only"),
    ("Trap 2", ":latest, approver role, agent_engine CLI, --otel, ?force"),
    ("Trap 3", "Duration alert != loop breaker; VPC-SC 403; PayGo 429"),
    ("Trap 4", "Prompt hacks != tool drift; global clusters; pin GA model"),
    ("Trap 5", "Flex!=G4 & global; Batch EU 97.5%; budget=400 on G4"),
)

# Ordered interactive walkthrough: matrix -> Q1..Q5 -> scorecard -> traps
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
    """Drill overview frame introducing Section 4.2 elimination method."""
    lines: list[str] = [
        box_top("SECTION 4.2 EXAM DRILL · OVERVIEW", "MODULE 8 CAPSTONE"),
        box_row(
            f"{BOLD}{GREEN}DEPLOYING AND SCALING PRODUCTION AGENT WORKLOADS{RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{WHITE}Exam Guide 4.2 (~22% Section 4 block) · 5 Original Scenarios{RESET}"
        ),
        box_mid("THREE-PILLAR SECTION 4.2 PROTOCOL"),
        box_row(
            f"{BOLD}{AMBER}1. Stateful Runtime Boundary:{RESET} {WHITE}Check GPU, MCP, timeout & store.{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}2. In-Flight Circuit Breaker:{RESET} {WHITE}Bound loops & decode 403 vs 429.{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}3. Consumption Tier Fit:{RESET} {WHITE}Match PT, Priority, Batch & Gemini 4.{RESET}"
        ),
        box_mid("FIVE SCENARIOS COVERED LIVE"),
        box_row(f"{CYAN}Q1{RESET} {WHITE}Cloud Run Sessions, 60m Cap vs 168h Jobs, MCP & API-Only{RESET}"),
        box_row(f"{CYAN}Q2{RESET} {WHITE}Cloud Deploy Approver, @sha256, agent_engine & OTel Spans{RESET}"),
        box_row(f"{CYAN}Q3{RESET} {WHITE}In-Flight Loop Breakers, VPC-SC 403 & Standard PayGo 429{RESET}"),
        box_row(f"{CYAN}Q4{RESET} {WHITE}Global Loss Clusters, Tool-Layer Drift Fix & GA Pinning{RESET}"),
        box_row(f"{CYAN}Q5{RESET} {WHITE}Six Consumption Tiers, EU Batch 97.5%, Cache & Gemini 4{RESET}"),
        box_bottom("Enter: Deploy Matrix | 1-5: Q | s: score | t: traps | q: quit"),
    ]
    return lines


def render_matrix_frame() -> list[str]:
    """One-screen Section 4.2 Deploy & Operate Decision Matrix (<= 24 rows)."""
    lines: list[str] = [
        box_top("SECTION 4.2 · DEPLOY & OPERATE SELECTOR", "L8.1 - L8.9"),
        box_row(
            f"{BOLD}{CYAN}{'LAYER':<17} {'USE WHEN':<27} {'HARD LIMIT / SIGNAL':<26}{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{BOLD}{GREEN}{'Agent Runtime':<17}{RESET} {WHITE}{'Managed ADK/Sessions/Mem':<27}{RESET} "
            f"{AMBER}{'0 GPU/MCP; VPC-SC <=100':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Cloud Run':<17}{RESET} {WHITE}{'HTTP/MCP, <=168h Job/Pool':<27}{RESET} "
            f"{AMBER}{'60m Svc; --session_uri':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'GKE Autopilot':<17}{RESET} {WHITE}{'Multi-GPU/TPU, gVisor, PVC':<27}{RESET} "
            f"{AMBER}{'Open LLM only; WIF/llm-d':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Release + OTel':<17}{RESET} {WHITE}{'Approvals, rollback, trace':<27}{RESET} "
            f"{AMBER}{'@sha256 + approver + OTel':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Loops & Drift':<17}{RESET} {WHITE}{'Runaway calls, 403/429':<27}{RESET} "
            f"{AMBER}{'RunConfig+App; global cls':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'6 Consume Tiers':<17}{RESET} {WHITE}{'SLA bursts vs 0.5x async':<27}{RESET} "
            f"{AMBER}{'PT/Prio vs EU Batch 97.5%':<26}{RESET}"
        ),
        box_mid("FAST SECTION 4.2 BOUNDARY RULES (VERIFIED 2026-11-26)"),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Gemini is API-only; regional CMEK fails on global/us/eu!{RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}CLI stays adk deploy agent_engine; ?force=true wipes state{RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Duration alert != loop fix; Runner(plugins=...) deprecated{RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Flex skips G4; Deferred=global; thinking_budget=400 on G4!{RESET}"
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
        box_top("SECTION 4.2 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"),
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 4.2 SCENARIOS VERIFIED LIVE{RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{WHITE}Balanced Key: Q1=B · Q2=D · Q3=A · Q4=C · Q5=B (Checked 2026-11-26){RESET}"
        ),
        box_mid("THREE SECTION 4.2 OPERATING BOUNDARIES"),
        box_row(
            f"{CYAN}1. Runtime & Release{RESET} {WHITE}(AR/Run/GKE + @sha256/approver/OTel){RESET}"
        ),
        box_row(
            f"{CYAN}2. Triage & Breakers{RESET} {WHITE}(RunConfig+App, VPC-SC/429, global clusters){RESET}"
        ),
        box_row(
            f"{CYAN}3. Consumption Fit{RESET} {WHITE}(PT/Priority 1.8x, EU Batch 97.5%, G4 cache){RESET}"
        ),
        box_mid("FIVE NAMED MODULE 8 EXAM TRAPS"),
    ]
    for label, summary in FIVE_TRAPS:
        lines.append(
            box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}")
        )
    lines.append(box_mid("REUSABLE SELECTOR CARD"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}work/deploy-operate-selector.md{RESET} "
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
        box_top("MODULE 8 · FIVE NAMED EXAM TRAPS", "SECTION 4.2"),
        box_row(
            f"{BOLD}{AMBER}TRAP 1:{RESET} {WHITE}Cloud Run RAM/60m cap; AR 0 MCP/GPU; Gemini API-only{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}--session_service_uri, Jobs<=168h, MCP on Run, GKE open.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 2:{RESET} {WHITE}:latest, releaser!=approve, agent_engine CLI, NO_CONTENT{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}@sha256, approver, --to-revisions, --otel_to_cloud.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 3:{RESET} {WHITE}Duration alert != loop fix; VPC-SC 403; PayGo 429 QIR{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}RunConfig(max_llm_calls) + App(plugins); VPC-SC; global.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 4:{RESET} {WHITE}Prompt hacks != unit drift; regional clusters; alias{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}generate_loss_clusters(global), tool/RAG fix, pin GA.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 5:{RESET} {WHITE}Flex!=G4 & global; Deferred=global; budget=400 on G4{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}EU Batch (97.5%), PT+Priority 1.8x, static-first, level.{RESET}"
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
        description="Section 4.2 Interactive Exam Drill Runner (L8.10)"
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
