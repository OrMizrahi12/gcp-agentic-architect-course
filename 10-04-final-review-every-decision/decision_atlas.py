#!/usr/bin/env python3
"""Master Decision Atlas CLI for Lesson L10.4:
Final review: every decision in one pass (All 5 Exam Guide Sections).

Zero-dependency stdlib Python 3 CLI presenting all 5 Exam Guide sections
in crisp <= 76x24 one-screen decision tables, plus a 10-Constraint
Rapid-Fire Recall Drill (Constraint -> Winning Product -> Eliminated
Look-Alike) and Top 10 Course-Wide Exam Traps.

Cost: $0.00 (100% local, zero cloud or external API calls).
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import shutil
import sys
import termios
import tty
from dataclasses import dataclass
from typing import Iterator, Sequence

MAX_COLS = 76
MAX_ROWS = 24
ANCHOR_ROWS = 22  # Fixed vertical card anchor (matches tallest screen so cards never jump)

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

# ANSI 24-bit Matrix palette tuned for dark #101418 terminal
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[38;2;130;142;136m"
GREEN = "\x1b[38;2;32;248;108m"      # Matrix green accent #20F86C
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint / warning highlight
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / section headers
RED = "\x1b[38;2;255;107;107m"       # Eliminated look-alike / fatal trap
WHITE = "\x1b[38;2;242;245;243m"     # Primary crisp white text

# Full-width edge-to-edge card background strips (span all 74 inner columns)
BG_HDR = "\x1b[48;2;20;36;28m"       # Header dark emerald-slate strip
BG_CARD = "\x1b[48;2;24;34;30m"      # Subtle dark emerald-slate section/zebra strip
BG_OK = "\x1b[48;2;16;52;32m"        # Verified green winner strip
BG_WARN = "\x1b[48;2;46;34;16m"      # Prediction / amber alert strip
BG_ERR = "\x1b[48;2;52;22;24m"       # Eliminated look-alike crimson strip


@dataclass(frozen=True)
class RapidFireItem:
    item_id: int
    section: str
    weight: str
    short_constraint: str
    short_winner: str
    short_cut: str
    constraint_lines: tuple[str, ...]
    winner_lines: tuple[str, ...]
    eliminated_lines: tuple[str, ...]
    mechanism_lines: tuple[str, ...]
    course_ref: str


SECTION_WEIGHTS: tuple[tuple[str, str, int, str, str], ...] = (
    ("Sec 1", "Platform & Build Surface", 13, "M2", "GE / CES / AppInt / WF / ADK"),
    ("Sec 2", "Coding Agents & Sandboxes", 17, "M3", "AGY / Claude / CW / GKE"),
    ("Sec 3", "Models, Data, RAG & Fleet", 33, "M4-6", "Gemini 4 / 5 DB / MCP / A2A"),
    ("Sec 4", "Eval, Runtime & Pricing", 22, "M7-8", "Evals / AR / CR / GKE / Tiers"),
    ("Sec 5", "Secure & Govern", 15, "M9", "SPIFFE / PAB / GW / MA / SDP"),
)

RAPID_FIRE_ITEMS: tuple[RapidFireItem, ...] = (
    RapidFireItem(
        item_id=1,
        section="Section 1",
        weight="~13%",
        short_constraint="Ext customer bot, depth>1, CX flows, handoff",
        short_winner="CX Agent Studio",
        short_cut="Workflow Builder",
        constraint_lines=(
            "External omnichannel customer contact center needing 3-level",
            "sub-agents, Dialogflow CX flows, and live-agent handoff.",
        ),
        winner_lines=(
            "CX Agent Studio / CES ($0.50/session, us/eu multi-regions,",
            "no employee seat, built-in end_session live-agent handoff).",
        ),
        eliminated_lines=(
            "Gemini Enterprise Workflow Builder (licensed employees only,",
            "sub-agent depth capped at 1, sequential only, no CX flows).",
        ),
        mechanism_lines=(
            "Workflow Builder targets internal employees and caps depth at 1;",
            "pages, transition routes, and event handlers belong to CX flows.",
        ),
        course_ref="L2.4 · L2.5 · L2.10 · L9.10",
    ),
    RapidFireItem(
        item_id=2,
        section="Section 1",
        weight="~13%",
        short_constraint="No-code employee hub + PDF/img MA + review",
        short_winner="GE Workflow Bldr",
        short_cut="Cloud Workflows",
        constraint_lines=(
            "Internal employee hub grounding uploaded PDFs & images with",
            "zero-code Model Armor screening and Jira writes under review.",
        ),
        winner_lines=(
            "Gemini Enterprise + Workflow Builder (PDF/image Model Armor,",
            "Approval/Request info -> Needs Review, per-location licences).",
        ),
        eliminated_lines=(
            "Cloud Workflows / Application Integration (serverless API or",
            "SaaS orchestrators with no employee hub or PDF/img Model Armor).",
        ),
        mechanism_lines=(
            "Gemini Enterprise is the ONLY managed integration screening PDFs",
            "and images in Model Armor; SaaS connectors pause via Approval.",
        ),
        course_ref="L2.1 · L2.3 · L2.10 · L9.8",
    ),
    RapidFireItem(
        item_id=3,
        section="Section 2",
        weight="~17%",
        short_constraint="Claude Code w/ VPC-SC, CMEK & FedRAMP High",
        short_winner="Claude (Vertex)",
        short_cut="Anthropic-managed",
        constraint_lines=(
            "Regulated engineering team running Claude Code requiring Google",
            "sole processor, VPC-SC, CMEK, FedRAMP High, pinned 5.5 models.",
        ),
        winner_lines=(
            "Google-managed Claude Code (CLAUDE_CODE_USE_VERTEX=1, roles/",
            "aiplatform.user, aiplatform.googleapis.com, global/us/eu).",
        ),
        eliminated_lines=(
            "Anthropic-managed (CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1,",
            "claude.googleapis.com, roles/claude.user, CCUs, Anthropic proc).",
        ),
        mechanism_lines=(
            "Only Google-managed keeps data inside sole-GCP VPC-SC/FedRAMP;",
            "single-region us-east5 serves Claude 4.6 & earlier only.",
        ),
        course_ref="L3.9 · L3.13",
    ),
    RapidFireItem(
        item_id=4,
        section="Section 2",
        weight="~17%",
        short_constraint="300 untrusted CI runs, kernel iso, $0 idle",
        short_winner="GKE gVisor Pool",
        short_cut="Cloud Workstations",
        constraint_lines=(
            "300 ephemeral untrusted CI coding runs needing host-kernel",
            "isolation, default-deny egress, and zero $0.20/hr idle clusters.",
        ),
        winner_lines=(
            "GKE Sandbox (runtimeClassName: gvisor) + Agent Sandbox",
            "SandboxWarmPool + default-deny NetworkPolicy (blocks metadata).",
        ),
        eliminated_lines=(
            "Cloud Workstations ($0.20/hr cluster control plane for human",
            "VPC dev) and Local OS sandbox (1 laptop, never central control).",
        ),
        mechanism_lines=(
            "Plain containers share host Linux kernel; Cloud Workstations",
            "fits interactive VPC devs, while GKE gVisor isolates untrusted CI.",
        ),
        course_ref="L3.7 · L3.8 · L3.13",
    ),
    RapidFireItem(
        item_id=5,
        section="Section 3",
        weight="~33%",
        short_constraint="Gemini 4 reasoning + 95% cache + EU CMEK",
        short_winner="G4 Reg + level",
        short_cut="budget/exp/global",
        constraint_lines=(
            "Gemini 4 agent needing reasoning control, 95% prompt caching,",
            "and strict EU single-region residency with Cloud KMS CMEK.",
        ),
        winner_lines=(
            "Gemini 4 on single-region EU (+10% CMEK), thinking_level only,",
            "and automatic implicit 95% caching (4,096 min tokens, $0 store).",
        ),
        eliminated_lines=(
            "thinking_budget (HTTP 400 on Gemini 4), explicit cache (unsupp.",
            "on G4), MINIMAL level (HTTP 400 on 3.8/G4), and global endpoint.",
        ),
        mechanism_lines=(
            "Gemini 4 rejects thinking_budget with HTTP 400 and supports",
            "implicit-only 95% cache; global endpoints prohibit CMEK.",
        ),
        course_ref="L4.1 · L4.2 · L8.9",
    ),
    RapidFireItem(
        item_id=6,
        section="Section 3",
        weight="~33%",
        short_constraint="SaaS ACLs + SQL tools + opaque peer agent",
        short_winner="AS+Toolbox+A2A",
        short_cut="MB / VS1 / MCP",
        constraint_lines=(
            "Multi-team fleet: turnkey SaaS doc ACLs, curated SQL tools with",
            "OIDC user claims, and calling an opaque partner peer agent.",
        ),
        winner_lines=(
            "Agent Search (ACLs) + MCP Toolbox v1.18.0 ($1 SQL, authServices)",
            "and A2A v1.0.1 (/.well-known/agent-card.json, -32004 immutable).",
        ),
        eliminated_lines=(
            "Memory Bank (evolving user facts, no static docs), Vector Search",
            "1.0 (VMs/no ACLs), and MCP for opaque peer agents (vertical only).",
        ),
        mechanism_lines=(
            "MCP connects agents to tools (vertical); A2A connects opaque peer",
            "agents (horizontal); Agent Registry ($0.00) catalogs all three.",
        ),
        course_ref="L5.4 · L5.7 · L5.10 · L6.1 · L6.2",
    ),
    RapidFireItem(
        item_id=7,
        section="Section 4",
        weight="~22%",
        short_constraint="Custom HTTP MCP + 1 GPU vs 4x H100 fleet",
        short_winner="Cloud Run / GKE",
        short_cut="Agent Runtime",
        constraint_lines=(
            "Host a custom Streamable HTTP MCP server plus a 1-GPU burst",
            "open model ($0 idle), alongside a separate 4-GPU H100 cluster.",
        ),
        winner_lines=(
            "Cloud Run Services (custom MCP + max 1 GPU, $0 idle, 60-min cap)",
            "and GKE (multi-GPU/TPU, Inference Gateway, gVisor, StatefulSets).",
        ),
        eliminated_lines=(
            "Agent Runtime (0 GPUs, 0 custom MCP servers, max_instances=100",
            "under VPC-SC/PSC-I) and hosting Gemini on Cloud Run/GKE (banned).",
        ),
        mechanism_lines=(
            "Hard-limit disqualification eliminates Agent Runtime immediately;",
            "on Cloud Run always pass --session_service_uri or lose state.",
        ),
        course_ref="L4.2 · L4.7 · L5.8 · L8.1",
    ),
    RapidFireItem(
        item_id=8,
        section="Section 4",
        weight="~22%",
        short_constraint="Stop loop + EU 50%-off G4 + loss clusters",
        short_winner="RunCfg+Batch+LC",
        short_cut="Alert/Flex/Defer",
        constraint_lines=(
            "Halt runaway loops in-flight, run 50%-off regional Gemini 4",
            "nightly jobs, and cluster failed evaluation traces at scale.",
        ),
        winner_lines=(
            "RunConfig(max_llm_calls) + App(plugins) + Batch Inference (0.5x,",
            "regional, 97.5% G4 cache) + generate_loss_clusters (global).",
        ),
        eliminated_lines=(
            "Cloud Monitoring duration alert (never halts loops), Flex PayGo",
            "(3.8/earlier only), and Deferred Tier (global only, 400 region).",
        ),
        mechanism_lines=(
            "Only hard code bounds stop loops in-flight; Batch is the sole",
            "50%-off tier supporting both Gemini 4 and regional residency.",
        ),
        course_ref="L8.7 · L8.8 · L8.9",
    ),
    RapidFireItem(
        item_id=9,
        section="Section 5",
        weight="~15%",
        short_constraint="Cap org agents + block shadow MCP (0 code)",
        short_winner="PAB v4 + Agent GW",
        short_cut="1-ID PAB / WAF",
        constraint_lines=(
            "Block project agents from external org projects despite IAM",
            "Allow, and stop unregistered shadow MCP servers with 0 code edits.",
        ),
        winner_lines=(
            "Org PAB v4 (bound to project agent principalSet) + Agent Registry",
            "linked to Agent-to-Anywhere Gateway (DRY_RUN -> omit to enforce).",
        ),
        eliminated_lines=(
            "Single-agent SPIFFE PAB (rejected!), Cloud Armor (inbound ALB",
            "WAF), standalone SWP (no Registry/MCP), and Registry alone.",
        ),
        mechanism_lines=(
            "PAB caps eligible resources (never grants) on project principalSet;",
            "Agent Gateway enforces Registry allowlist + UAP V2 CEL inline.",
        ),
        course_ref="L9.3 · L9.4 · L9.6",
    ),
    RapidFireItem(
        item_id=10,
        section="Section 5",
        weight="~15%",
        short_constraint="Org MA floor + KMS mask + dual BQ audit",
        short_winner="Floor+SDP+3LO",
        short_cut="ma.admin / GE MA",
        constraint_lines=(
            "Enforce org Model Armor minimums, mask PII with reversible KMS",
            "tokens, and read dual-attributed BigQuery RLS audit logs.",
        ),
        winner_lines=(
            "Global Floor (floorSettingsAdmin) + same-region Advanced SDP KMS",
            "and 3LO PKCE S256 (User ACL n Tool Scope n PAB) + privateLogViewer.",
        ),
        eliminated_lines=(
            "roles/modelarmor.admin (cannot edit floors), GE Model Armor (no",
            "masking, skips ADK), logging.viewer (cannot read Data Access).",
        ),
        mechanism_lines=(
            "MCP skips tools/list in MA; 3LO dual logs tag is_agentic=true;",
            "Data Access logs require opt-in DATA_READ + privateLogViewer.",
        ),
        course_ref="L9.2 · L9.7 · L9.8 · L9.9 · L9.11",
    ),
)

TOP_TRAPS: tuple[tuple[str, str], ...] = (
    ("S1", "Workflow Builder depth=1/emp-only; CX owns pages & routes."),
    ("S1", "GE Model Armor scans PDF/img, blocks SDP, skips ADK/A2A."),
    ("S2", "Rules are probabilistic (24KB/20K); PreToolUse hooks block."),
    ("S2", "CW cluster bills $0.20/hr idle; agents-cli -i hangs in CI."),
    ("S3", "Gemini 4: thinking_budget=400, implicit 95%, API-only."),
    ("S3", "Sessions 365d TTL vs Memory Bank no TTL; MCP != peer A2A."),
    ("S4", "Agent Runtime: 0 GPUs, 0 custom MCP, max_inst=100 VPC-SC."),
    ("S4", "Duration alert never halts loops; Flex=3.x; Defer=global."),
    ("S5", "PAB binds project principalSet only & never grants roles."),
    ("S5", "MA admin != floorSettingsAdmin; MCP skips tools/list."),
)


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _paint(text: str, code: str, use_color: bool) -> str:
    return f"{code}{text}{RESET}" if use_color else text


def _bar(char: str = "=", use_color: bool = False) -> str:
    raw = "+" + (char * (MAX_COLS - 2)) + "+"
    if not use_color:
        return raw
    color = GREEN if char == "=" else DIM
    return f"{color}{raw}{RESET}"


def _row(
    text: str,
    color: str = "",
    use_color: bool = False,
    bg: str = "",
) -> str:
    inner = MAX_COLS - 4
    plain = strip_ansi(text)
    if len(plain) > inner:
        raise ValueError(
            f"Line exceeds {inner} inner cols ({len(plain)}): {plain!r}"
        )
    pad = " " * (inner - len(plain))
    if not use_color:
        return f"| {text}{pad} |"
    if bg:
        styled = f"{color}{text}{RESET}{bg}" if color else text.replace(RESET, f"{RESET}{bg}")
        return f"{GREEN}|{RESET}{bg} {styled}{pad} {RESET}{GREEN}|{RESET}"
    body = f"{color}{text}{RESET}" if color else text
    return f"{GREEN}|{RESET} {body}{pad} {GREEN}|{RESET}"


def _header(
    title: str,
    badge: str,
    use_color: bool,
    *,
    bg: str = BG_HDR,
    title_color: str = BOLD + GREEN,
    badge_color: str = BOLD + CYAN,
) -> list[str]:
    inner = MAX_COLS - 4
    gap = inner - len(title) - len(badge)
    if gap < 1:
        raise ValueError(
            f"Header too wide ({len(title) + len(badge) + 1} > {inner}): "
            f"{title} / {badge}"
        )
    if not use_color:
        return [_bar("="), f"| {title}{' ' * gap}{badge} |", _bar("=")]
    return [
        _bar("=", True),
        (
            f"{GREEN}|{RESET}{bg} "
            f"{title_color}{title}{RESET}{bg}"
            f"{' ' * gap}"
            f"{badge_color}{badge}{RESET}{bg} "
            f"{RESET}{GREEN}|{RESET}"
        ),
        _bar("=", True),
    ]


def render_overview(use_color: bool = False) -> list[str]:
    lines = _header("MASTER DECISION ATLAS · ALL 5 EXAM SECTIONS", "100% PASS", use_color)
    lines.append(_row("SEC   DOMAIN                     WT  MOD   KEY DECISION ANCHORS", BOLD + WHITE, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    for idx, (sec, dom, wt, mod, anchors) in enumerate(SECTION_WEIGHTS):
        line = f"{sec:<5} {dom:<25} {wt:>2}%  {mod:<4}  {anchors}"
        col = BOLD + GREEN if wt >= 22 else (AMBER if wt >= 17 else CYAN)
        row_bg = BG_OK if wt >= 30 else (BG_CARD if idx % 2 == 1 else "")
        lines.append(_row(line, col, use_color, bg=row_bg))
    lines.append(_bar("-", use_color))
    lines.append(_row("WEIGHT BAR: [S1:13%][S2:17%][==== S3:33% ====][== S4:22% ==][S5:15%]", BOLD + AMBER, use_color, bg=BG_CARD))
    lines.append(_row("S3 + S4 = 55% OF PART 1 · 28 IN-SCOPE TOOLS · VERIFIED 2026-11-26", WHITE, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("3-STEP CONSTRAINT-FIRST RECALL LOOP (EVERY SCENARIO):", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("  1. ISOLATE THE DECIDING CONSTRAINT (audience, limit, residency, SLA)", WHITE, use_color))
    lines.append(_row("  2. APPLY HARD-LIMIT DISQUALIFICATION (0 GPU, depth 1, 400, global)", WHITE, use_color))
    lines.append(_row("  3. SEPARATE CONTROL LAYERS (build, code, data, eval/run, govern)", WHITE, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("DRILL: --step sec1..sec5 | rapid-fire [--id 1..10] | traps | all", DIM, use_color))
    lines.append(_bar("=", use_color))
    return lines


def render_sec1(use_color: bool = False) -> list[str]:
    lines = _header("SEC 1 (~13%) · PLATFORM & BUILD SURFACE", "MODULES 2 & 9", use_color)
    lines.append(_row("SURFACE            DECIDING CONSTRAINT           HARD LIMIT / HITL", BOLD + WHITE, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    lines.append(_row("Gemini Enterprise  Employee hub + no-code chat   Lic/proj+loc; depth=1", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_row("+ Workflow Builder + PDF/img Model Armor + OOB   800K tok; Needs Review", WHITE, use_color))
    lines.append(_row("CX Agent Studio    External omnichannel contact  $0.50/sess; us/eu only", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("(CES / Dialogflow) center, depth>1, CX flows     no PNA py; end_session", WHITE, use_color))
    lines.append(_row("App Integration    Visual SaaS connectors (SAP)  Approval (isApproved)", AMBER, use_color))
    lines.append(_row("Cloud Workflows    Serverless API orchestration  await_callback (0 poll)", AMBER, use_color))
    lines.append(_row("ADK 2.15.1 Code    VPC/CMEK, parallel, raw A/V   Workflow + RequestInput", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_bar("-", use_color))
    lines.append(_row("DATA & MULTIMODAL RULES:", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("  * Knowledge upload (20MB/100f/800K) != Agent Search (large RAG+ACLs)", WHITE, use_color))
    lines.append(_row("  * aclEnabled=true at store creation; Layout Parser = tables+images", WHITE, use_color))
    lines.append(_row("  * Search For Data (per-action) vs Add/Update (connector; needs read)", WHITE, use_color))
    lines.append(_row("  * Federated search sends live query to 3P; GE MA skips custom ADK!", BOLD + AMBER, use_color, bg=BG_WARN))
    lines.append(_bar("=", use_color))
    return lines


def render_sec2(use_color: bool = False) -> list[str]:
    lines = _header("SEC 2 (~17%) · CODING AGENTS & DEV VELOCITY", "MODULE 3", use_color)
    lines.append(_row("TOOL / SURFACE     DECIDING CONSTRAINT           HARD LIMIT / KEY FLAG", BOLD + WHITE, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    lines.append(_row("Antigravity        App/CLI(agy)/SDK/IDE ext      No standalone IDE ent;", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_row(" (ex-Gemini CLI/   PAYG(aiplatform.user) vs GE   no auto mode in ent;", WHITE, use_color))
    lines.append(_row("  Code Assist)     (agentspaceUser required!)    Deny > Ask > Allow", WHITE, use_color))
    lines.append(_row("Claude Code (GCP)  Sole-GCP VPC-SC/CMEK/FedRAMP CLAUDE_CODE_USE_VERTEX=1", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("                   vs Anthropic day-1 / CCUs    USE_ANTHROPIC_GCP=1 CCU", WHITE, use_color))
    lines.append(_row("Cloud Workstations Interactive VPC dev + /home   $0.20/hr idle cluster!", AMBER, use_color))
    lines.append(_row("GKE Sandbox gVisor 300+ untrusted CI, kernel iso WarmPool + deny NetPol", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_row("Agents CLI v1.16.0 Tool FOR coding agents (7 sk) Agent(def/-y) vs -i", CYAN, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("STEERING & SAFETY RULES:", BOLD + AMBER, use_color, bg=BG_CARD))
    lines.append(_row("  * Rules (probabilistic 24KB/20K) != PreToolUse Hooks (.agents/hooks)", WHITE, use_color))
    lines.append(_row("  * Skills = progressive disclosure; Skill Registry = 24h del cooldown", WHITE, use_color))
    lines.append(_row("  * Claude 5+ needs global/us/eu (us-east5 = 4.6 & earlier only!)", WHITE, use_color))
    lines.append(_row("  * Local OS sandbox = 1 laptop, never central control; no -i in CI!", BOLD + AMBER, use_color, bg=BG_WARN))
    lines.append(_bar("=", use_color))
    return lines


def render_sec3(use_color: bool = False) -> list[str]:
    lines = _header("SEC 3 (~33%) · MODELS, DATA, RAG & PROTOCOLS", "MODULES 4-6", use_color)
    lines.append(_row("MODELS (API-ONLY — NEVER HOST GEMINI ON CLOUD RUN OR GKE!):", BOLD + GREEN, use_color, bg=BG_CARD))
    lines.append(_row("  3.5-flash-lite: MINIMAL..HIGH | 3.8-flash: NO MINIMAL (HTTP 400!)", WHITE, use_color))
    lines.append(_row("  Gemini 4 (*): thinking_level ONLY (budget=400), implicit 95% cache", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_row("  MaaS vs Self-Deploy: custom weights/LoRA, VPC, or >802K-1.44M/mo", WHITE, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("DATA STORES, SESSIONS & MEMORY:", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("  Firestore 1MiB/find_nearest | Cloud SQL/AlloyDB/Spanner ACID", WHITE, use_color))
    lines.append(_row("  Memorystore volatile cache  | BQ analytics plugin | GCS GcsArtifact", WHITE, use_color))
    lines.append(_row("  Sessions: 365d TTL, temp: stripped | Memory Bank: NO default TTL!", AMBER, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("6-SERVICE RETRIEVAL TREE (ELIMINATE IN ORDER):", BOLD + AMBER, use_color, bg=BG_CARD))
    lines.append(_row("  1.MemoryBank(user) 2.SQL/AlloyDB/Spanner(ACID) 3.Agent Search(ACLs)", WHITE, use_color))
    lines.append(_row("  4.RAG Engine(pipe) 5.Agent Retrieval(0 VM/hyb) 6.Vector Search 1.0", WHITE, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("PROTOCOLS & FLEET CATALOG:", BOLD + GREEN, use_color, bg=BG_CARD))
    lines.append(_row("  MCP 2026-07-28 (tools): Streamable HTTP, PKCE S256, RFC 9728/8707", WHITE, use_color))
    lines.append(_row("  A2A v1.0.1 (peers): /.well-known/agent-card.json, INPUT_REQ, -32004", WHITE, use_color))
    lines.append(_row("  MCP Toolbox v1.18.0 ($1 SQL) | Agent Registry ($0.00 Always, global)", WHITE, use_color))
    lines.append(_bar("=", use_color))
    return lines


def render_sec4(use_color: bool = False) -> list[str]:
    lines = _header("SEC 4 (~22%) · EVAL, RUNTIME, OPS & PRICING", "MODULES 7-8", use_color)
    lines.append(_row("EVALUATION & CI / PROD MONITORING:", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("  ADK: .test.json(1) vs .evalset.json(N); EXACT vs ANY_ORDER; ROUGE-1", WHITE, use_color))
    lines.append(_row("  GenAI Evals: GROUNDING/HALLUCINATION/SAFETY(1=viol); Custom+kappa", WHITE, use_color))
    lines.append(_row("  IR(Recall/NDCG) vs CheckGrounding; CI --fail-under + keyless WIF", WHITE, use_color))
    lines.append(_row("  OnlineEvaluator: 10m loop, EVENT_ONLY, cap>0, avoid .user P4SA trap", AMBER, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("RUNTIMES & RELEASE SAFETY:", BOLD + GREEN, use_color, bg=BG_CARD))
    lines.append(_row("  Agent Runtime: 0 GPU, 0 custom MCP, max_inst=100 VPC-SC, reg CMEK", WHITE, use_color))
    lines.append(_row("  Cloud Run: Svc 60m+--session_service_uri, 1 GPU, Jobs 168h, WkrPool", WHITE, use_color))
    lines.append(_row("  GKE: multi-GPU/TPU, Inf GW, gVisor | Deploy: @sha256:, requireAppr", WHITE, use_color))
    lines.append(_row("  Ops: --otel_to_cloud NO_CONTENT; max_llm_calls+App(plugins) != alert", AMBER, use_color))
    lines.append(_row("  Drift: client.evals.generate_loss_clusters (global region only!)", WHITE, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("6 CONSUMPTION OPTIONS (2026-11-26 VERIFIED):", BOLD + AMBER, use_color, bg=BG_CARD))
    lines.append(_row("  PT(GSU SLA reg) | Priority(1.8x) | Standard(1.0x) | Flex(0.5x 3.x!)", WHITE, use_color))
    lines.append(_row("  Deferred(0.5x G4 global only!) | Batch(0.5x G4 regional + 97.5% cc)", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_bar("=", use_color))
    return lines


def render_sec5(use_color: bool = False) -> list[str]:
    lines = _header("SEC 5 (~15%) · SECURE & GOVERN", "MODULE 9", use_color)
    lines.append(_row("IDENTITY, OAUTH, BOUNDARIES & DUAL AUDIT:", BOLD + GREEN, use_color, bg=BG_CARD))
    lines.append(_row("  Agent Identity (SPIFFE 24h mTLS+DPoP) != Shared SA; 2LO vs 3LO S256", WHITE, use_color))
    lines.append(_row("  Effective = User ACL n Tool Scope n PAB; dual audit is_agentic=true", WHITE, use_color))
    lines.append(_row("  Data Access logs: opt-in DATA_READ + roles/logging.privateLogViewer", AMBER, use_color))
    lines.append(_row("  Order: PAB v4(org, proj principalSet, never grants) -> Deny -> Allow", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_row("         + independent VPC-SC network/data exfiltration perimeter", WHITE, use_color))
    lines.append(_bar("-", use_color))
    lines.append(_row("AGENT GATEWAY vs 4 LOOK-ALIKES:", BOLD + CYAN, use_color, bg=BG_CARD))
    lines.append(_row("  CLIENT_TO_AGENT vs AGENT_TO_ANYWHERE; DRY_RUN -> omit key to enforce", WHITE, use_color))
    lines.append(_row("  UAP V2 CEL (<1ms) -> Registry -> Model Armor + Semantic Gov (no str)", WHITE, use_color))
    lines.append(_row("  Cut look-alikes: Cloud Armor, standalone SWP, Service Mesh, API GW!", BOLD + AMBER, use_color, bg=BG_WARN))
    lines.append(_bar("-", use_color))
    lines.append(_row("MODEL ARMOR, SDP & 6 HITL SURFACES:", BOLD + AMBER, use_color, bg=BG_CARD))
    lines.append(_row("  Floors: floorSettingsAdmin != admin; MCP skips tools/list; GE no ADK", WHITE, use_color))
    lines.append(_row("  SDP: Basic(insp) vs Adv(same-reg+KMS) vs Standalone(at rest); ADK Plg", WHITE, use_color))
    lines.append(_row("  HITL: req_confirm, RequestInput, AppInt Appr, WF await, NeedsRev, CES", WHITE, use_color))
    lines.append(_bar("=", use_color))
    return lines


def render_rapid_fire_board(use_color: bool = False) -> list[str]:
    lines = _header("10-CONSTRAINT RAPID-FIRE RECALL BOARD", "ALL 5 SECTIONS", use_color)
    lines.append(_row("ID  SEC  CONSTRAINT                     -> WINNER           x CUT", BOLD + WHITE, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    rows: tuple[tuple[str, str, str, str, str], ...] = (
        ("#01", "S1", "Ext bot, depth>1, CX handoff", "CX Agent Studio", "WF Builder"),
        ("#02", "S1", "Emp hub, PDF/img MA, review", "GE + WF Builder", "Workflows"),
        ("#03", "S2", "Claude VPC-SC, CMEK, FedRAMP", "Claude (Vertex)", "Anth-mgd"),
        ("#04", "S2", "300 untrusted CI, kernel iso", "GKE gVisor Pool", "Cloud WS"),
        ("#05", "S3", "Gemini 4 + 95% cache + CMEK", "G4 Reg + level", "budget/glb"),
        ("#06", "S3", "SaaS ACLs + SQL + peer agent", "AS+Toolbox+A2A", "MB/VS1/MCP"),
        ("#07", "S4", "Custom MCP + 1 GPU vs 4xH100", "Cloud Run / GKE", "Agent Run"),
        ("#08", "S4", "Loop stop + EU 50% G4 + LC", "RunCfg+Batch+LC", "Alert/Flex"),
        ("#09", "S5", "Org agent cap + shadow MCP", "PAB v4+Agent GW", "1-ID/WAF"),
        ("#10", "S5", "Org floor + KMS + dual audit", "Floor+SDP+3LO", "ma.admin"),
    )
    for idx, (rid, sec_tag, cons, win, cut) in enumerate(rows, start=1):
        line = f"{rid} {sec_tag}  {cons:<30} -> {win:<16} x {cut}"
        col = GREEN if idx % 2 == 1 else CYAN
        row_bg = BG_CARD if idx % 2 == 1 else ""
        lines.append(_row(line, col, use_color, bg=row_bg))
    lines.append(_bar("-", use_color))
    lines.append(_row("DRILL ONE CARD: --step rapid-fire --id 1..10 [--mask for prediction]", DIM, use_color))
    lines.append(_bar("=", use_color))
    return lines


def render_rapid_fire_card(item_id: int, masked: bool = False, use_color: bool = False) -> list[str]:
    if not (1 <= item_id <= len(RAPID_FIRE_ITEMS)):
        raise ValueError(f"--id must be between 1 and {len(RAPID_FIRE_ITEMS)}, got {item_id}")
    item = RAPID_FIRE_ITEMS[item_id - 1]
    badge = f"{item.section} ({item.weight})"
    mode_tag = "PREDICT" if masked else "VERIFIED"
    lines = _header(
        f"RAPID-FIRE #{item.item_id:02d} / 10 · {mode_tag}",
        badge,
        use_color,
        bg=BG_WARN if masked else BG_OK,
        title_color=(BOLD + AMBER) if masked else (BOLD + GREEN),
    )
    lines.append(_row("DECIDING CONSTRAINT:", BOLD + AMBER, use_color, bg=BG_CARD))
    for ln in item.constraint_lines:
        lines.append(_row(f"  {ln}", BOLD + AMBER, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    if masked:
        lines.append(_row("WINNING PRODUCT:", BOLD + GREEN, use_color))
        lines.append(_row("  [ ? ? ?  PAUSE & PREDICT BEFORE PRESSING ENTER  ? ? ? ]", BOLD + WHITE, use_color, bg=BG_WARN))
        lines.append(_row("", "", use_color))
        lines.append(_bar("-", use_color))
        lines.append(_row("ELIMINATED LOOK-ALIKE:", BOLD + RED, use_color))
        lines.append(_row("  [ ? ? ?  WHICH SOUND-ALIKE BREAKS A HARD LIMIT  ? ? ? ]", DIM, use_color, bg=BG_CARD))
        lines.append(_row("", "", use_color))
        lines.append(_bar("-", use_color))
        lines.append(_row("WHY IT FAILS (MECHANISM):", BOLD + CYAN, use_color))
        lines.append(_row("  Call out the product, the trap, and the hard ceiling first.", DIM, use_color))
        lines.append(_row("", "", use_color))
    else:
        lines.append(_row("WINNING PRODUCT:", BOLD + GREEN, use_color, bg=BG_OK))
        for ln in item.winner_lines:
            lines.append(_row(f"  + {ln}", BOLD + GREEN, use_color, bg=BG_OK))
        lines.append(_bar("-", use_color))
        lines.append(_row("ELIMINATED LOOK-ALIKE:", BOLD + RED, use_color, bg=BG_ERR))
        for ln in item.eliminated_lines:
            lines.append(_row(f"  X {ln}", RED, use_color, bg=BG_ERR))
        lines.append(_bar("-", use_color))
        lines.append(_row("WHY IT FAILS (MECHANISM):", BOLD + CYAN, use_color, bg=BG_CARD))
        for ln in item.mechanism_lines:
            lines.append(_row(f"  > {ln}", WHITE, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    lines.append(_row(f"COURSE REF: {item.course_ref:<42} [2026-11-26]", DIM, use_color))
    lines.append(_bar("=", use_color))
    return lines


def render_traps(use_color: bool = False) -> list[str]:
    lines = _header("TOP 10 COURSE-WIDE FATAL EXAM TRAPS", "2 PER SECTION", use_color)
    lines.append(_row("SEC  TRAP THAT SOUNDS RIGHT — AND THE MECHANISM THAT EXPOSES IT", BOLD + WHITE, use_color, bg=BG_CARD))
    lines.append(_bar("-", use_color))
    for idx, (sec, desc) in enumerate(TOP_TRAPS, start=1):
        col = AMBER if idx % 2 == 1 else RED
        row_bg = BG_CARD if idx % 2 == 1 else ""
        lines.append(_row(f"{idx:>2}. [{sec}] {desc}", col, use_color, bg=row_bg))
    lines.append(_bar("-", use_color))
    lines.append(_row("RULE: NEVER PICK BY BRAND NAME — VERIFY EVERY HARD LIMIT & AND CLAUSE", BOLD + GREEN, use_color, bg=BG_OK))
    lines.append(_bar("=", use_color))
    return lines


def all_layout_screens(use_color: bool = False) -> dict[str, list[str]]:
    screens: dict[str, list[str]] = {
        "overview": render_overview(use_color),
        "sec1": render_sec1(use_color),
        "sec2": render_sec2(use_color),
        "sec3": render_sec3(use_color),
        "sec4": render_sec4(use_color),
        "sec5": render_sec5(use_color),
        "rapid-fire": render_rapid_fire_board(use_color),
        "traps": render_traps(use_color),
    }
    for item in RAPID_FIRE_ITEMS:
        screens[f"rapid-fire-{item.item_id:02d}"] = render_rapid_fire_card(
            item.item_id, masked=False, use_color=use_color
        )
    screens["rapid-fire-05-mask"] = render_rapid_fire_card(5, masked=True, use_color=use_color)
    screens["rapid-fire-09-mask"] = render_rapid_fire_card(9, masked=True, use_color=use_color)
    return screens


def check_all_layouts() -> tuple[int, int, int]:
    """Verify every rendered screen fits <= MAX_COLS x MAX_ROWS with 0 wraps."""
    screens = all_layout_screens(use_color=True)
    max_w = 0
    max_h = 0
    errors: list[str] = []
    for name, lines in screens.items():
        h = len(lines)
        max_h = max(max_h, h)
        if h > MAX_ROWS:
            errors.append(f"{name}: height {h} > {MAX_ROWS}")
        for idx, line in enumerate(lines, start=1):
            w = len(strip_ansi(line))
            max_w = max(max_w, w)
            if w > MAX_COLS:
                errors.append(f"{name} L{idx}: width {w} > {MAX_COLS}")
    if errors:
        raise ValueError("Layout check failed:\n" + "\n".join(errors))
    return len(screens), max_w, max_h


@contextlib.contextmanager
def hidden_cursor(enabled: bool) -> Iterator[None]:
    """Hide terminal cursor during rendering and always restore in finally."""
    if enabled:
        sys.stdout.write(HIDE_CURSOR)
        sys.stdout.flush()
    try:
        yield
    finally:
        if enabled:
            sys.stdout.write(SHOW_CURSOR)
            sys.stdout.flush()


def display_frame(
    lines: Sequence[str],
    *,
    clear: bool = True,
    center: bool = True,
) -> None:
    """Paint one anchored card centered in a TTY (fixed ANCHOR_ROWS prevents vertical jump)."""
    pad_left = ""
    pad_top = ""
    if center and sys.stdout.isatty():
        cols, rows = shutil.get_terminal_size((MAX_COLS, MAX_ROWS))
        left_n = max(0, (cols - MAX_COLS) // 2)
        anchor_h = max(ANCHOR_ROWS, len(lines))
        top_n = max(0, (rows - anchor_h) // 2)
        pad_left = " " * left_n
        pad_top = "\n" * top_n
    if clear:
        sys.stdout.write("\x1b[2J\x1b[H")
    sys.stdout.write(pad_top + "\n".join(pad_left + ln for ln in lines) + "\n")
    sys.stdout.flush()


def _read_key() -> str:
    """Read a single keypress in raw mode, always restoring termios settings."""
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lesson L10.4 Master Decision Atlas CLI ($0.00 local)."
    )
    parser.add_argument(
        "--step",
        choices=("overview", "sec1", "sec2", "sec3", "sec4", "sec5", "rapid-fire", "traps", "all"),
        default="overview",
        help="Decision atlas screen to render",
    )
    parser.add_argument(
        "--id",
        type=int,
        default=None,
        help="Rapid-fire constraint card ID (1..10) when --step rapid-fire",
    )
    parser.add_argument(
        "--mask",
        action="store_true",
        help="Mask winner & look-alike on a rapid-fire card for prediction pause",
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Validate every rendered screen against 76x24 bounds and exit",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color codes",
    )
    parser.add_argument(
        "--color",
        action="store_true",
        help="Force ANSI color codes",
    )
    parser.add_argument(
        "--hide-cursor",
        action="store_true",
        help="Force VT100 cursor hide/restore even when stdout is not a TTY",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Hold anchored screen on TTY until keypress (Enter reveals --mask in place)",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not emit clear-screen escape in interactive wait mode",
    )
    args = parser.parse_args(argv)

    if args.check_layout:
        count, max_w, max_h = check_all_layouts()
        print(
            f"LAYOUT CHECK PASS: {count} screens | "
            f"max_width={max_w}/{MAX_COLS} cols | "
            f"max_height={max_h}/{MAX_ROWS} rows (0 wraps, 0 overflows)"
        )
        return 0

    use_color = args.color or (sys.stdout.isatty() and not args.no_color)
    hide = args.hide_cursor or sys.stdout.isatty()
    wait_mode = (
        (args.wait or os.environ.get("ATLAS_WAIT") == "1")
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and args.step != "all"
    )

    with hidden_cursor(hide):
        if args.step == "overview":
            blocks = [render_overview(use_color)]
        elif args.step == "sec1":
            blocks = [render_sec1(use_color)]
        elif args.step == "sec2":
            blocks = [render_sec2(use_color)]
        elif args.step == "sec3":
            blocks = [render_sec3(use_color)]
        elif args.step == "sec4":
            blocks = [render_sec4(use_color)]
        elif args.step == "sec5":
            blocks = [render_sec5(use_color)]
        elif args.step == "rapid-fire":
            if args.id is not None:
                blocks = [render_rapid_fire_card(args.id, masked=args.mask, use_color=use_color)]
            else:
                blocks = [render_rapid_fire_board(use_color)]
        elif args.step == "traps":
            blocks = [render_traps(use_color)]
        else:
            blocks = [
                render_overview(use_color),
                render_sec1(use_color),
                render_sec2(use_color),
                render_sec3(use_color),
                render_sec4(use_color),
                render_sec5(use_color),
                render_rapid_fire_board(use_color),
                render_traps(use_color),
            ]

        if wait_mode:
            do_clear = not args.no_clear
            display_frame(blocks[0], clear=do_clear, center=True)
            if args.step == "rapid-fire" and args.id is not None and args.mask:
                ch = _read_key()
                if ch not in ("q", "Q"):
                    revealed = render_rapid_fire_card(
                        args.id, masked=False, use_color=use_color
                    )
                    display_frame(revealed, clear=do_clear, center=True)
                    _read_key()
            else:
                _read_key()
            return 0

        for idx, blk in enumerate(blocks):
            if idx > 0:
                print()
            print("\n".join(blk))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
