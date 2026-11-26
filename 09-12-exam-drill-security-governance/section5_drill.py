#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L9.12:
Google Cloud Certified Professional Agentic Architect — Section 5 (5.1 & 5.2)
(Agent Gateway vs Registry & Look-Alike Network Products, Agent Identity &
PAB vs Allow/Deny/VPC-SC, Model Armor Floors/MCP/ADK, Basic/Advanced vs
Standalone SDP, 3LO Propagation/BigQuery RLS/Dual Audit Logs & HITL).

Designed for a maximized 22 pt monospace terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen (strictly <= 28; 0 clipping).
- Clean Matrix green / white / cyan / amber / red-strikethrough ANSI palette.
- Terminal cursor hidden (\x1b[?25l) on entry and restored (\x1b[?25h)
  inside try/finally so no stray cursor appears during interactive runs.

Modes:
  Interactive (default, starts on Look-Alike Map -> Matrix -> Q1..Q5 -> Scorecard):
      python3 work/section5_drill.py
      python3 work/section5_drill.py --start overview
      Keys: Enter/Space = next | b = back | l = lookalikes | m = matrix |
            o = overview | 1-5 = Q1-Q5 | s = scorecard | t = traps | q = quit

  Deterministic single-screen mode (for scripting or inspection):
      python3 work/section5_drill.py --screen overview
      python3 work/section5_drill.py --screen lookalikes
      python3 work/section5_drill.py --screen matrix
      python3 work/section5_drill.py --screen q1_stem
      python3 work/section5_drill.py --screen q1_elim
      python3 work/section5_drill.py --screen q1_ans
      python3 work/section5_drill.py --screen scorecard
      python3 work/section5_drill.py --screen traps
      python3 work/section5_drill.py --list-screens

  Automated layout check:
      python3 work/section5_drill.py --check-layout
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
INNER_W = BOX_W - 4  # Text width inside "| " ... " |" (72 chars)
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
        guide="5.1",
        trap_tag="TRAPS 3 & 4: LOOK-ALIKES, REGISTRY CATALOG, 498 & STREAMING",
        title="Gateway, Registry & Look-Alikes",
        scenario=(
            "Kestrel agents on Agent Runtime call MCP tools and APIs. Security "
            "needs default-deny on shadow MCPs, read-only CEL rules, safe "
            "audit rollout, and multi-hop traces without breaking platform APIs."
        ),
        constraint=(
            "Agent-to-Anywhere GW + Registry + UAP V2 DRY_RUN + exact hosts"
        ),
        options=(
            Option(
                "A",
                "Place Cloud Armor + API Gateway on egress; allow *.googleapis.com.",
                "TRAP 4: Armor/API GW are inbound WAF/REST; GW bans * wildcards.",
            ),
            Option(
                "B",
                "Route egress via standalone Secure Web Proxy or Cloud Service Mesh.",
                "TRAP 4: Standalone SWP & Mesh lack Registry deny & MCP UAP CEL.",
            ),
            Option(
                "C",
                "Link Registry to Egress GW, UAP V2 DRY_RUN & exact hosts.",
                "",
            ),
            Option(
                "D",
                "Use Agent Registry alone to block traffic; Semantic Gov on stream.",
                "TRAP 3: Registry is catalog-only; Semantic Gov skips streaming.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Agent-to-Anywhere GW enforces Registry default-deny, <1ms UAP V2 "
            "CEL, DRY_RUN->omit enforce, exact hosts (no 498), & traceparent."
        ),
        doc_ref="docs.cloud.google.com/.../agent-gateway-overview & .../uap",
    ),
    DrillQuestion(
        number=2,
        guide="5.1",
        trap_tag="TRAPS 1 & 2: AGENT IDENTITY VS SA & PAB VS ALLOW/DENY/VPC-SC",
        title="Agent Identity & PAB Layers",
        scenario=(
            "Kestrel runs 14 ADK agents in kestrel-lab. Security requires "
            "non-impersonable identities with zero static keys and one org "
            "guardrail blocking all project agents from HR/Finance projects."
        ),
        constraint=(
            "Agent Identity SPIFFE + Org PAB (v4) on project principalSet"
        ),
        options=(
            Option(
                "A",
                "Use Agent Identity SPIFFE + Org PAB (v4) on project principalSet.",
                "",
            ),
            Option(
                "B",
                "Share one SA with JSON keys; bind PAB to each agent SPIFFE ID.",
                "TRAPS 1/2: SA keys impersonable; PAB rejects single SPIFFE IDs.",
            ),
            Option(
                "C",
                "Use Org PAB alone to grant BigQuery access to all project agents.",
                "TRAP 2: PAB NEVER grants access (caps only); IAM Allow grants.",
            ),
            Option(
                "D",
                "Grant principalAccessBoundaryAdmin on project + VPC-SC only.",
                "TRAP 2: PAB lives on Org (bind=PABUser); VPC-SC is net perimeter.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "Agent Identity mints 0-key SPIFFE IDs; Org PAB (v4) on project "
            "principalSet caps resources; Deny beats Allow; VPC-SC guards net."
        ),
        doc_ref="docs.cloud.google.com/iam/docs/principal-access-boundary-policies",
    ),
    DrillQuestion(
        number=3,
        guide="5.1/5.2",
        trap_tag="TRAP 5A: GLOBAL FLOOR ROLES, MCP TOOLS/LIST GAP & ADK PLUGIN",
        title="Model Armor Floors, MCP & ADK",
        scenario=(
            "Kestrel must lock an org prompt-injection floor teams cannot "
            "weaken, screen Google Cloud MCP calls, stop poisoned tools/list "
            "metadata, and sanitize Python tool returns in ADK 2.15.1."
        ),
        constraint=(
            "Global Org Floor + Registry/GW (tools/list) + App(ModelArmorPlugin)"
        ),
        options=(
            Option(
                "A",
                "Set integratedServices on Org Floor with roles/modelarmor.admin.",
                "TRAP 5: integratedServices=project-only; needs floorSettingsAdmin.",
            ),
            Option(
                "B",
                "Use GOOGLE_MCP_SERVER floor to sanitize tools/list & resources/*.",
                "TRAP 5: MCP screens tools/call & prompts/get; skips tools/list!",
            ),
            Option(
                "C",
                "Use Gemini Enterprise Model Armor to guard custom ADK/A2A agents.",
                "TRAP 5: Gemini Enterprise skips custom ADK/A2A & blocks not masks.",
            ),
            Option(
                "D",
                "Set global Org Floor, guard tools/list on GW & ADK App plugin.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Org Floor (floorSettingsAdmin) locks PI/RAI; Registry/GW close "
            "MCP tools/list gap; App(plugins=[ModelArmorPlugin]) hooks tools."
        ),
        doc_ref="docs.cloud.google.com/model-armor/configure-floor-settings & mcp",
    ),
    DrillQuestion(
        number=4,
        guide="5.1/5.2",
        trap_tag="TRAP 5B: BASIC VS ADVANCED SDP (SAME REGION/KMS) VS AT-REST",
        title="Model Armor SDP vs Standalone",
        scenario=(
            "Kestrel must mask custom KST- tokens and reversibly pseudonymize "
            "recipient IDs inline in us-central1 responses, while profiling "
            "and scrubbing shadow PII stored at rest in BigQuery and GCS."
        ),
        constraint=(
            "Same-region Advanced SDP + KMS inline; Standalone SDP at rest"
        ),
        options=(
            Option(
                "A",
                "Enable Model Armor Basic SDP to mask KST- tokens & scan BigQuery.",
                "TRAP 5: Basic SDP = 7 fixed types, inspect-only, no storage scan.",
            ),
            Option(
                "B",
                "Wire us-central1 Advanced SDP + KMS inline; standalone SDP rest.",
                "",
            ),
            Option(
                "C",
                "Link us-central1 Model Armor to us-east1 SDP + transient key.",
                "TRAP 5: Advanced SDP needs same region; transient cannot re-id.",
            ),
            Option(
                "D",
                "Use Org Floor SDP conformance & Gemini Enterprise to mask PII.",
                "TRAP 5: Floor conformance skips SDP; GE blocks instead of masking.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Advanced SDP needs same-region inspect+deidentify (intersection) "
            "+ KMS cryptoDeterministicConfig; standalone SDP scans BQ/GCS."
        ),
        doc_ref="docs.cloud.google.com/model-armor/sanitize-prompts-responses & dlp",
    ),
    DrillQuestion(
        number=5,
        guide="5.2",
        trap_tag="TRAPS 1 & 6: 3LO PASSTHROUGH, AUDIT ROLE, HITL RESUME & FATIGUE",
        title="3LO Propagation, RLS & HITL",
        scenario=(
            "Dispatch queries multi-tenant BigQuery shipments per signed-in "
            "user, logs human + agent, caps admin writes on a read-only tool, "
            "and pauses ONLY refunds >$50 without causing approval fatigue."
        ),
        constraint=(
            "3LO PKCE + BQ RLS + privateLogViewer + predicate & Resumability"
        ),
        options=(
            Option(
                "A",
                "Forward user OAuth token raw (passthrough); use logging.viewer.",
                "TRAP 1: RFC 8707 bans Token Passthrough; needs privateLogViewer.",
            ),
            Option(
                "B",
                "Use shared 2LO SA, HumanInputNode & require_confirmation=True all.",
                "TRAP 1/6: 2LO leaks RLS; HumanInputNode absent; all-tool fatigue.",
            ),
            Option(
                "C",
                "Use 3LO PKCE, BQ RLS SESSION_USER(), privateLogViewer & pred.",
                "",
            ),
            Option(
                "D",
                "Pair confirmation with VertexAiSessionService; skip DATA_READ.",
                "TRAP 6: Confirmation skips VertexAi/DB sessions; MCP needs opt-in.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "3LO PKCE enforces User ACL n Tool Scope n PAB & BQ SESSION_USER();"
            " opt-in DATA_READ needs privateLogViewer; predicate+Resume stops."
        ),
        doc_ref="docs.cloud.google.com/bigquery/.../rls-intro & adk.dev/.../hitl",
    ),
)

SIX_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "Agent ID (SPIFFE) vs SA; 2LO vs 3LO PKCE; no Passthrough"),
    ("Trap 2", "Org PAB v4 (project set, no grant) vs Allow/Deny/VPC-SC"),
    ("Trap 3", "Registry=$0 catalog vs GW enforcer; DRY_RUN->omit; no *"),
    ("Trap 4", "Look-alikes: Cloud Armor, standalone SWP, Mesh, API GW"),
    ("Trap 5", "FloorAdmin/project svc/no SDP; MCP tools/list; Adv vs Rest"),
    ("Trap 6", "HITL Resume != DB/VertexAI; RequestInput != HumanInputNode"),
)

# Ordered interactive walkthrough: lookalikes -> matrix -> Q1..Q5 -> scorecard -> traps
INTERACTIVE_SCREENS: tuple[str, ...] = (
    "lookalikes",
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
    """Drill overview frame introducing Section 5 elimination method."""
    lines: list[str] = [
        box_top("SECTION 5 EXAM DRILL · OVERVIEW", "MODULE 9 CAPSTONE"),
        box_row(
            f"{BOLD}{GREEN}SECURING AND GOVERNING AGENTIC WORKFLOWS (5.1 & 5.2){RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{WHITE}Exam Guide Section 5 (~15% weight) · 5 Original Scenarios{RESET}"
        ),
        box_mid("THREE-PILLAR SECTION 5 PROTOCOL"),
        box_row(
            f"{BOLD}{AMBER}1. Look-Alike Elimination:{RESET} {WHITE}Cut Armor/SWP/Mesh/API GW fast.{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}2. Control-Layer Matching:{RESET} {WHITE}Split PAB/VPC-SC, MA/SDP, Floor.{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}3. Permission Intersection:{RESET} {WHITE}User ACL n Tool Scope n Policy.{RESET}"
        ),
        box_mid("FIVE SCENARIOS COVERED LIVE"),
        box_row(f"{CYAN}Q1{RESET} {WHITE}Agent Gateway vs Registry, 4 Look-Alikes, UAP V2 & DRY_RUN{RESET}"),
        box_row(f"{CYAN}Q2{RESET} {WHITE}Agent Identity SPIFFE vs SA & Org PAB v4 vs Allow/Deny/VPC{RESET}"),
        box_row(f"{CYAN}Q3{RESET} {WHITE}Model Armor Floors, MCP tools/list Gap & ADK App Plugin{RESET}"),
        box_row(f"{CYAN}Q4{RESET} {WHITE}Model Armor Basic/Advanced SDP (KMS) vs Standalone at Rest{RESET}"),
        box_row(f"{CYAN}Q5{RESET} {WHITE}3LO PKCE, BQ RLS, Dual Audit Logs & HITL Resumability{RESET}"),
        box_bottom("Enter: Look-Alikes | m: matrix | 1-5: Q | s: score | q: quit"),
    ]
    return lines


def render_lookalikes_frame() -> list[str]:
    """Dedicated Section 5 Look-Alike Product Disqualifier Map (<= 24 rows)."""
    lines: list[str] = [
        box_top("SECTION 5 · LOOK-ALIKE DISQUALIFIER MAP", "MODULE 9"),
        box_row(
            f"{BOLD}{CYAN}{'LOOK-ALIKE':<17} {'REAL JOB':<25} {'WHY IT FAILS FOR AGENTS':<28}{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{BOLD}{CORAL}{'Cloud Armor':<17}{RESET} {WHITE}{'Edge L7 DDoS & OWASP WAF':<25}{RESET} "
            f"{AMBER}{'Inbound only; 0 MCP/Registry':<28}{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}{'Standalone SWP':<17}{RESET} {WHITE}{'VPC HTTP/S URL proxy':<25}{RESET} "
            f"{AMBER}{'No Registry, MCP CEL, Armor':<28}{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}{'Service Mesh':<17}{RESET} {WHITE}{'Envoy mTLS pod L7 mesh':<25}{RESET} "
            f"{AMBER}{'Microservices; 0 MCP/Armor':<28}{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}{'API Gateway':<17}{RESET} {WHITE}{'OpenAPI 2.0 REST ingress':<25}{RESET} "
            f"{AMBER}{'No egress, A2A, MCP, or UAP':<28}{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}{'Registry alone':<17}{RESET} {WHITE}{'$0.00 GA agent catalog':<25}{RESET} "
            f"{AMBER}{'Catalog only; GW enforces!':<28}{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}{'VPC-SC alone':<17}{RESET} {WHITE}{'Network/data perimeter':<25}{RESET} "
            f"{AMBER}{'Not a principal cap (PAB)':<28}{RESET}"
        ),
        box_row(
            f"{BOLD}{CORAL}{'MA Basic SDP':<17}{RESET} {WHITE}{'7 fixed types inspect':<25}{RESET} "
            f"{AMBER}{'No mask, regex, or BQ/GCS':<28}{RESET}"
        ),
        box_mid("FAST SECTION 5 RIGHT-SERVICE RULE (VERIFIED 2026-11-26)"),
        box_row(
            f"{GREEN}*{RESET} {WHITE}Egress/MCP/A2A/Registry enforce -> Agent-to-Anywhere Gateway{RESET}"
        ),
        box_row(
            f"{GREEN}*{RESET} {WHITE}Org-wide principal cap (0 grant)-> Org PAB (v4) project set{RESET}"
        ),
        box_row(
            f"{GREEN}*{RESET} {WHITE}Inline mask vs BigQuery/GCS rest-> Advanced SDP vs Stand SDP{RESET}"
        ),
        box_bottom("Enter: Control Matrix | 1-5: Q | s: score | t: traps | q: quit"),
    ]
    return lines


def render_matrix_frame() -> list[str]:
    """One-screen Section 5 Security & Governance Selector Matrix (<= 24 rows)."""
    lines: list[str] = [
        box_top("SECTION 5 · SECURITY & GOVERNANCE MATRIX", "L9.1 - L9.11"),
        box_row(
            f"{BOLD}{CYAN}{'CONTROL LAYER':<17} {'USE WHEN':<27} {'EXAM CEILING / SIGNAL':<26}{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{BOLD}{GREEN}{'Agent ID + 3LO':<17}{RESET} {WHITE}{'SPIFFE, user-delegated API':<27}{RESET} "
            f"{AMBER}{'0 keys; PKCE S256; no pass':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'PAB/Deny/VPC-SC':<17}{RESET} {WHITE}{'Cap project agents org-wide':<27}{RESET} "
            f"{AMBER}{'Org PAB v4; no grant; set':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Gateway + Reg':<17}{RESET} {WHITE}{'Default-deny MCP/A2A/UAP':<27}{RESET} "
            f"{AMBER}{'DRY_RUN->omit; no * (498)':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'Model Armor':<17}{RESET} {WHITE}{'Org PI floor, MCP, ADK app':<27}{RESET} "
            f"{AMBER}{'FloorAdmin; no tools/list':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'SDP (Adv/Rest)':<17}{RESET} {WHITE}{'Mask/KMS inline vs BQ/GCS':<27}{RESET} "
            f"{AMBER}{'Same region; floor no SDP':<26}{RESET}"
        ),
        box_row(
            f"{BOLD}{GREEN}{'HITL + Audit':<17}{RESET} {WHITE}{'High-impact write & RLS':<27}{RESET} "
            f"{AMBER}{'Resume!=DB/AE; privViewer':<26}{RESET}"
        ),
        box_mid("FAST SECTION 5 BOUNDARY RULES (VERIFIED 2026-11-26)"),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Semantic Gov = non-streaming only; UAP V2 CEL = <1ms!{RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}Gemini Enterprise skips custom ADK/A2A & blocks not masks{RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}DATA_READ audit opt-in outside BQ (needs privateLogViewer){RESET}"
        ),
        box_row(
            f"{CYAN}*{RESET} {WHITE}ADK Graphs use RequestInput (HumanInputNode absent); A2A!{RESET}"
        ),
        box_bottom("Enter: start Q1 | l: lookalikes | 1-5: Q | s: score | t: traps"),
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

    hint = "Enter: next | b: back | l: look | m: matrix | 1-5: Q | q: quit"
    lines.append(box_bottom(hint))
    return lines


def render_scorecard_frame() -> list[str]:
    """Completed 5 / 5 VERIFIED scorecard frame (hero opening & final_result)."""
    lines: list[str] = [
        box_top("SECTION 5 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"),
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 5 SCENARIOS VERIFIED LIVE{RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{WHITE}Balanced Key: Q1=C · Q2=A · Q3=D · Q4=B · Q5=C (Checked 2026-11-26){RESET}"
        ),
        box_mid("THREE SECTION 5 SECURITY PILLARS"),
        box_row(
            f"{CYAN}1. Look-Alike Elim{RESET}  {WHITE}(GW vs Armor/SWP/Mesh/API GW; Registry){RESET}"
        ),
        box_row(
            f"{CYAN}2. Control Layer{RESET}    {WHITE}(Org PAB v4/VPC-SC; MA Floor/MCP/SDP){RESET}"
        ),
        box_row(
            f"{CYAN}3. Perm Intersect{RESET}   {WHITE}(3LO PKCE + BQ RLS + Audit + HITL){RESET}"
        ),
        box_mid("SIX NAMED MODULE 9 EXAM TRAPS"),
    ]
    for label, summary in SIX_TRAPS:
        lines.append(
            box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}")
        )
    lines.append(box_mid("REUSABLE SELECTOR CARD"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}work/section5-lookalike-selector.md{RESET} "
            f"{MUTED}(<=76 cols · key){RESET}"
        )
    )
    lines.append(
        box_bottom("Enter: Traps Detail | l: lookalikes | m: matrix | 1-5: Q")
    )
    return lines


def render_traps_frame() -> list[str]:
    """Dedicated six-trap recap screen with exact mechanism & exam fix."""
    lines: list[str] = [
        box_top("MODULE 9 · SIX NAMED EXAM TRAPS", "SECTION 5.1 & 5.2"),
        box_row(
            f"{BOLD}{AMBER}TRAP 1:{RESET} {WHITE}Shared SA / 2LO leak / raw Token Passthrough / log role{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}SPIFFE Agent ID + 3LO PKCE S256 + opt-in + privateViewer.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 2:{RESET} {WHITE}PAB grants access / single SPIFFE / project PAB / VPC{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Org PAB v4 on project set (no grant); Deny>Allow; VPC-SC.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 3:{RESET} {WHITE}Registry blocks alone / * wildcard 498 / stream Semantic{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Agent-to-Anywhere GW + exact hosts + DRY_RUN->omit + UAP.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 4:{RESET} {WHITE}Cloud Armor / standalone SWP / Service Mesh / API GW{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Use Agent Gateway for Registry deny, MCP CEL & ModelArmor.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 5:{RESET} {WHITE}FloorAdmin / MCP tools/list / GE ADK / Basic vs Rest SDP{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}floorSettingsAdmin, GW+App plugin, same-reg Adv + Stand.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}TRAP 6:{RESET} {WHITE}Confirm on DB/VertexAI / HumanInputNode / fatigue all{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"   {GREEN}FIX:{RESET} {WHITE}Predicate + ResumabilityConfig, RequestInput, A2A pause.{RESET}"
        ),
        box_bottom("Press q to exit | s: scorecard | l: look | m: matrix | 1-5"),
    ]
    return lines


def render_screen(name: str) -> list[str]:
    """Render any named deterministic screen."""
    key = name.strip().lower()
    if key == "overview":
        return render_overview_frame()
    if key == "lookalikes":
        return render_lookalikes_frame()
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
    names = ["overview", "lookalikes", "matrix"]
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


def run_interactive(start_screen: str = "lookalikes") -> int:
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
            if key in ("l", "L"):
                idx = seq.index("lookalikes")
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Interactive Section 5 (Security & Governance) exam drill for "
            "Lesson L9.12."
        )
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Validate every screen fits <= 76 visible cols and <= 24 rows.",
    )
    parser.add_argument(
        "--list-screens",
        action="store_true",
        help="Print all supported --screen names and exit.",
    )
    parser.add_argument(
        "--screen",
        default=None,
        help="Render one deterministic screen (e.g. lookalikes, q1_stem, scorecard).",
    )
    parser.add_argument(
        "--start",
        default="lookalikes",
        help="Initial screen in interactive mode (default: lookalikes).",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="With --screen, do not emit ANSI clear screen.",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=0.0,
        help="With --screen, hold for N seconds with hidden cursor.",
    )
    args = parser.parse_args(argv)

    if args.check_layout:
        frames_n, max_w, max_h = check_all_frames()
        print(
            f"LAYOUT CHECK PASS: {frames_n} frames | "
            f"max_width={max_w}/{BOX_W} cols | "
            f"max_height={max_h}/{MAX_ROWS} rows "
            f"(0 lines > {BOX_W} chars, 0 wraps, 0 overflows)"
        )
        return 0

    if args.list_screens:
        for name in all_screen_names():
            print(name)
        return 0

    if args.screen:
        return run_single_screen(
            args.screen, clear=not args.no_clear, hold=args.hold
        )

    return run_interactive(start_screen=args.start)


if __name__ == "__main__":
    raise SystemExit(main())
