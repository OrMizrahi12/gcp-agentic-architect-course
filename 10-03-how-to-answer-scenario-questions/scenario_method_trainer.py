#!/usr/bin/env python3
"""Interactive terminal trainer for Lesson L10.3:
Google Cloud Certified Professional Agentic Architect — Part 1 Strategy Drill
(4-Step Elimination Method, 5 Distractor Archetypes, 120-Minute Two-Pass
Pacing Plan, and 3 Original Cross-Section Scenarios incl. Choose TWO).

Designed for a maximized 22 pt monospace terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen (0 clipping, 0 overflow).
- Clean Matrix green / white / amber / red-strikethrough ANSI palette.
- Terminal cursor hidden (\x1b[?25l) on entry and restored (\x1b[?25h)
  inside try/finally so no stray cursor appears during interactive runs.

Modes:
  Interactive (default, starts on 4-Step Method -> Archetypes -> Pacing ->
  Q1..Q3 -> Scorecard):
      python3 scenario_method_trainer.py
      python3 scenario_method_trainer.py --start overview
      Keys: Enter/Space = next | b = back | o = overview | m = method |
            a = archetypes | p = pacing | 1-3 = Q1-Q3 | s = scorecard | q = quit

  Deterministic single-screen mode:
      python3 scenario_method_trainer.py --screen overview
      python3 scenario_method_trainer.py --screen method
      python3 scenario_method_trainer.py --screen archetypes
      python3 scenario_method_trainer.py --screen pacing
      python3 scenario_method_trainer.py --screen q1_raw
      python3 scenario_method_trainer.py --screen q1_mark
      python3 scenario_method_trainer.py --screen q1_elim
      python3 scenario_method_trainer.py --screen q1_ans
      python3 scenario_method_trainer.py --screen scorecard
      python3 scenario_method_trainer.py --list-screens

  Automated layout check:
      python3 scenario_method_trainer.py --check-layout
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import termios
import time
import tty
from dataclasses import dataclass
from typing import Sequence

# ANSI 24-bit palette tuned for dark terminal (#0B0E0C background)
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
STRIKE = "\x1b[9m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

GREEN = "\x1b[38;2;32;248;108m"      # Matrix green accent #20F86C
WHITE = "\x1b[38;2;242;245;243m"     # Primary crisp white text
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / multi-select tag
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint highlight
CORAL = "\x1b[38;2;255;107;107m"     # Eliminated distractor mechanism
MUTED = "\x1b[38;2;130;142;136m"     # Dimmed fluff / borders / struck text
BG_CARD = "\x1b[48;2;24;34;30m"      # Subtle dark emerald-slate card highlight strip
BG_OK = "\x1b[48;2;16;52;32m"        # Verified survivor answer strip

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

BOX_W = 76           # Total visible width including box borders
INNER_W = BOX_W - 4  # Text width inside "| " ... " |" (72 chars)
MAX_ROWS = 24        # Hard ceiling for maximized 22 pt terminal at 1080p
ANCHOR_ROWS = 19     # Fixed vertical card anchor (matches tallest screen so cards never jump)

# Verified Part 1 exam format & 120-minute Two-Pass Pacing constants
EXAM_TOTAL_MINUTES = 120
EXAM_MIN_QUESTIONS = 50
EXAM_MAX_QUESTIONS = 60

SECTION_WEIGHTS: tuple[tuple[str, str, int, str], ...] = (
    ("Sec 1", "Low-code (WB, CX Studio, Search)", 13, "7-8 Qs"),
    ("Sec 2", "Coding (Antigravity, Claude, CLI)", 17, "9-10 Qs"),
    ("Sec 3", "Custom agents (ADK, RAG, MCP, A2A)", 33, "17-20 Qs"),
    ("Sec 4", "Evaluate & deploy (Eval, Run, Ops)", 22, "11-13 Qs"),
    ("Sec 5", "Secure & govern (IAM, PAB, GW, MA)", 15, "8-9 Qs"),
)

PACING_PHASES: tuple[tuple[str, int, str, str], ...] = (
    (
        "PASS 1: TRIAGE",
        85,
        "Min 0-85",
        "<=90s/Q hard cap; answer clean items; guess+flag 50/50s",
    ),
    (
        "PASS 2: DEEP ELIM",
        30,
        "Min 85-115",
        "~2-3m per flagged item; 4-step check; switch only w/ proof",
    ),
    (
        "FINAL AUDIT",
        5,
        "Min 115-120",
        "0 unanswered items (no penalty) + verify Choose-TWO counts",
    ),
)

DISTRACTOR_ARCHETYPES: tuple[tuple[str, str, str], ...] = (
    (
        "OVER-ENGINEERED",
        "Over-Engineered Hammer",
        "Works technically, breaks least-ops, lowest-cost, or zero-code.",
    ),
    (
        "LOOK-ALIKE",
        "Wrong Layer / Look-Alike",
        "Real GCP tool at wrong layer (Cloud Armor, SWP, alert != fix).",
    ),
    (
        "HARD-LIMIT",
        "Hidden Hard-Limit Violation",
        "Breaks doc ceiling (depth-1, 60m, eu CMEK, single-agent PAB).",
    ),
    (
        "HALF-RIGHT",
        "Half-Right Clause Trap",
        "Nails Constraint #1 verbatim, breaks Constraint #2 after AND.",
    ),
    (
        "DEPRECATED",
        "Deprecated / Anti-Pattern Bait",
        "Retired API/flag (HTTP+SSE, Runner(plugins), --trace_to_cloud).",
    ),
)

VALID_ARCHETYPE_CODES = frozenset(code for code, _, _ in DISTRACTOR_ARCHETYPES)


@dataclass(frozen=True)
class Option:
    letter: str
    text: str
    archetype: str    # One of VALID_ARCHETYPE_CODES; "" for correct option(s)
    elim_reason: str  # Empty string for correct option(s)


@dataclass(frozen=True)
class ScenarioQuestion:
    number: int
    sections: str
    ask_type: str                     # "SINGLE-SELECT" or "CHOOSE TWO"
    title: str
    stem_lines: tuple[str, ...]       # Pre-wrapped <= 72 chars each
    highlights: tuple[str, ...]       # Exact phrases lit BOLD+AMBER on *_mark
    constraint_summary: tuple[str, ...]
    options: tuple[Option, ...]
    elim_order: tuple[str, str, str]  # Always 3 distractors eliminated
    correct: tuple[str, ...]          # Length 1 (single) or 2 (Choose TWO)
    and_check: tuple[str, ...]        # Step 4 AND-clause verification lines
    doc_ref: str


QUESTIONS: tuple[ScenarioQuestion, ...] = (
    ScenarioQuestion(
        number=1,
        sections="SEC 1+3+4",
        ask_type="SINGLE-SELECT",
        title="Runtime, CMEK & Ops",
        stem_lines=(
            "Solstice Retail is launching an external customer returns agent on",
            "its public web portal. The agent must run a two-level sub-agent",
            "hierarchy (triage -> fraud -> carrier), keep conversation state",
            "across scale-to-zero with CMEK in europe-west4, and minimize idle",
            "cost and operational overhead. What should you do?",
        ),
        highlights=(
            "external customer",
            "two-level sub-agent",
            "scale-to-zero with CMEK in europe-west4",
            "minimize idle",
            "cost and operational overhead",
            "What should you do?",
        ),
        constraint_summary=(
            "C1: External web + 2-level nesting | C2: State + CMEK europe-west4",
            "C3: Minimize idle cost & ops (scale-to-zero, zero cluster mgmt)",
        ),
        options=(
            Option(
                "A",
                "Build in Workflow Builder w/ nested sub-agents & user seats.",
                "HARD-LIMIT",
                "[HARD-LIMIT] Employee-only seats; sub-agent depth caps at 1.",
            ),
            Option(
                "B",
                "Deploy ADK on GKE Autopilot (europe-west4, CMEK, 24/7 pods).",
                "OVER-ENGINEERED",
                "[OVER-ENGINEERED] Cluster ops + 24/7 pods violate min idle cost.",
            ),
            Option(
                "C",
                "Deploy ADK on Agent Runtime (europe-west4, CMEK, min=0).",
                "",
                "",
            ),
            Option(
                "D",
                "Deploy ADK on Agent Runtime in eu multi-region (CMEK+affinity).",
                "HALF-RIGHT",
                "[HALF-RIGHT] Right runtime, but CMEK is prohibited on eu multi!",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct=("C",),
        and_check=(
            "AND CHECK [C]: External ADK 2-level OK | Built-in Sessions survive",
            "min_instances=0 ($0 idle) | Single-region europe-west4 CMEK OK.",
        ),
        doc_ref="L2.2 quotas-and-limits | L8.1/L8.2 agent-locations & CMEK",
    ),
    ScenarioQuestion(
        number=2,
        sections="SEC 3+5",
        ask_type="SINGLE-SELECT",
        title="MCP, Registry & Gateway",
        stem_lines=(
            "Cobalt Bio's ADK agents on Agent Runtime call third-party remote",
            "MCP servers. Security must centrally block unregistered shadow MCP",
            "servers, screen tools/call payloads for prompt injection without",
            "changing agent code, and roll out rules without breaking live",
            "traffic. What should you do?",
        ),
        highlights=(
            "ADK agents on Agent Runtime",
            "block unregistered shadow MCP",
            "screen tools/call payloads",
            "without",
            "changing agent code",
            "without breaking live",
            "What should you do?",
        ),
        constraint_summary=(
            "C1: Central shadow-MCP block | C2: Inline tools/call scan (0 code)",
            "C3: Safe rollout without breaking live traffic (dry-run first)",
        ),
        options=(
            Option(
                "A",
                "Use Cloud Armor WAF + standalone SWP; register MCPs in catalog.",
                "LOOK-ALIKE",
                "[LOOK-ALIKE] Cloud Armor=inbound WAF; SWP lacks Registry/MCP/MA.",
            ),
            Option(
                "B",
                "Link Agent Registry->Agent-to-Anywhere GW + Model Armor DRY_RUN.",
                "",
                "",
            ),
            Option(
                "C",
                "Add MCPs to Agent Registry + enable Model Armor in Gemini Ent.",
                "HALF-RIGHT",
                "[HALF-RIGHT] Registry never blocks; GE MA skips custom ADK!",
            ),
            Option(
                "D",
                "Use MCP 2024-11-05 HTTP+SSE + ModelArmorPlugin on Runner().",
                "DEPRECATED",
                "[DEPRECATED] HTTP+SSE & Runner(plugins) retired; edits code!",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct=("B",),
        and_check=(
            "AND CHECK [B]: Registry+Egress GW blocks shadow MCPs | GW Model",
            "Armor scans tools/call (0 code) | DRY_RUN+INSPECT_ONLY safe.",
        ),
        doc_ref="L5.10 Registry | L6.1 MCP | L9.4/L9.6/L9.8 Gateway & Model Armor",
    ),
    ScenarioQuestion(
        number=3,
        sections="SEC 4+5",
        ask_type="CHOOSE TWO",
        title="Loops, OTel & Org PAB",
        stem_lines=(
            "Atlas Energy runs ADK agents on Agent Runtime in its GCP Org. One",
            "agent looped 35 times calling a restricted finance API. You must",
            "halt runaway loops in-flight with tool latency traces AND block",
            "project agents from external projects despite any IAM Allow role.",
            "Which TWO actions should you take? (Choose TWO.)",
        ),
        highlights=(
            "GCP Org",
            "halt runaway loops in-flight",
            "tool latency traces",
            "block",
            "project agents from external projects despite any IAM Allow role",
            "Choose TWO.",
        ),
        constraint_summary=(
            "P1 (Sec 4.2): In-flight loop breaker + tool-level OTel traces",
            "P2 (Sec 5.1): Org PAB containment even if IAM Allow is granted",
        ),
        options=(
            Option(
                "A",
                "Set RunConfig(max_llm_calls)+App(plugins); use --otel_to_cloud.",
                "",
                "",
            ),
            Option(
                "B",
                "Add Cloud Monitoring duration alert + deploy --trace_to_cloud.",
                "LOOK-ALIKE",
                "[LOOK-ALIKE+DEPRECATED] Alert never stops loop; flag retired.",
            ),
            Option(
                "C",
                "Bind Org PAB policy directly to each single agent SPIFFE URI.",
                "HARD-LIMIT",
                "[HARD-LIMIT] Single agent IDs reject PAB (project set ONLY!).",
            ),
            Option(
                "D",
                "Use Agent Identity + bind Org PAB to project agent principalSet.",
                "",
                "",
            ),
            Option(
                "E",
                "Add IAM Deny on finance project only + share one project SA.",
                "DEPRECATED",
                "[HALF-RIGHT+ANTI-PATTERN] Shared SA loses audit; misses others.",
            ),
        ),
        elim_order=("B", "C", "E"),
        correct=("A", "D"),
        and_check=(
            "AND CHECK [A+D]: A halts loops in-flight + OTel execute_tool |",
            "D gives per-agent audit + Stage-1 Org PAB on project principalSet.",
        ),
        doc_ref="L8.6 OTel | L8.7 RunConfig/App | L9.3 PAB & principals-overview",
    ),
)

INTERACTIVE_SCREENS: tuple[str, ...] = (
    "method",
    "archetypes",
    "q1_raw",
    "q1_mark",
    "q1_elim1",
    "q1_elim2",
    "q1_elim",
    "q1_ans",
    "pacing",
    "q2_raw",
    "q2_mark",
    "q2_elim1",
    "q2_elim2",
    "q2_elim",
    "q2_ans",
    "q3_raw",
    "q3_mark",
    "q3_elim1",
    "q3_elim2",
    "q3_elim",
    "q3_ans",
    "scorecard",
)


def visible_len(text: str) -> int:
    return len(ANSI_RE.sub("", text))


def box_top(left_label: str, right_label: str = "") -> str:
    if right_label:
        mid = BOX_W - len(left_label) - len(right_label) - 10
        assert mid >= 1, f"Header too wide: {left_label!r} / {right_label!r}"
        return (
            f"{GREEN}+-- {BOLD}{left_label}{RESET}{GREEN} "
            f"{'-' * mid} {CYAN}{right_label}{RESET}{GREEN} --+{RESET}"
        )
    mid = BOX_W - len(left_label) - 7
    assert mid >= 1, f"Header too wide: {left_label!r}"
    return f"{GREEN}+-- {BOLD}{left_label}{RESET}{GREEN} {'-' * mid}-+{RESET}"


def box_sep(label: str = "") -> str:
    if not label:
        return f"{MUTED}+{'-' * (BOX_W - 2)}+{RESET}"
    mid = BOX_W - len(label) - 7
    assert mid >= 1, f"Separator too wide: {label!r}"
    return f"{MUTED}+-- {AMBER}{BOLD}{label}{RESET}{MUTED} {'-' * mid}-+{RESET}"


def box_bottom(hint: str) -> str:
    trimmed = hint[: BOX_W - 8]
    mid = BOX_W - len(trimmed) - 7
    return f"{GREEN}+-- {MUTED}{trimmed}{RESET}{GREEN} {'-' * mid}-+{RESET}"


def box_row(content: str, bg: str = "") -> str:
    vlen = visible_len(content)
    assert vlen <= INNER_W, (
        f"Row overflow ({vlen} > {INNER_W}): {ANSI_RE.sub('', content)!r}"
    )
    pad = " " * (INNER_W - vlen)
    if bg:
        styled = content.replace(RESET, f"{RESET}{bg}")
        return (
            f"{GREEN}|{RESET}{bg} {styled}{pad} {RESET}{GREEN}|{RESET}"
        )
    return f"{GREEN}|{RESET} {content}{pad} {GREEN}|{RESET}"


def highlight_stem_line(line: str, highlights: Sequence[str]) -> str:
    """Render narrative fluff in MUTED and exact deciding constraints in BOLD+AMBER."""
    spans: list[tuple[int, int]] = []
    for phrase in highlights:
        start = 0
        while True:
            idx = line.find(phrase, start)
            if idx == -1:
                break
            spans.append((idx, idx + len(phrase)))
            start = idx + len(phrase)
    if not spans:
        return f"{MUTED}{line}{RESET}"
    # Merge overlapping spans
    spans.sort()
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    out: list[str] = []
    cursor = 0
    for s, e in merged:
        if cursor < s:
            out.append(f"{MUTED}{line[cursor:s]}{RESET}")
        out.append(f"{BOLD}{AMBER}{line[s:e]}{RESET}")
        cursor = e
    if cursor < len(line):
        out.append(f"{MUTED}{line[cursor:]}{RESET}")
    return "".join(out)


def render_overview_frame() -> list[str]:
    lines: list[str] = [
        box_top("PART 1 SCENARIO DRILL · OVERVIEW", "L10.3 · EXAM BLUEPRINT"),
        box_row(
            f"{BOLD}{WHITE}FORMAT:{RESET} {GREEN}120 min (2 hrs){RESET} | "
            f"{GREEN}50-60 Qs{RESET} | {CYAN}Single + Choose TWO{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{BOLD}{WHITE}RULES :{RESET} {WHITE}0 guessing penalty (no blanks!){RESET} | "
            f"{AMBER}Mark for Review{RESET}"
        ),
        box_row(
            f"{BOLD}{WHITE}SCORE :{RESET} {WHITE}Total correct across exam decides pass "
            f"(no per-sec floor){RESET}"
        ),
        box_sep("OFFICIAL 5-SECTION WEIGHTS (PDF SHA-256 740d9293)"),
    ]
    for sec, desc, pct, qs in SECTION_WEIGHTS:
        bar_n = max(2, pct // 3)
        bar = "#" * bar_n
        lines.append(
            box_row(
                f"{CYAN}{sec:<5}{RESET} {GREEN}{pct:2d}%{RESET} "
                f"{GREEN}{bar:<11}{RESET} {WHITE}{desc:<36}{RESET} {MUTED}{qs:>8}{RESET}"
            )
        )
    lines.extend(
        [
            box_sep("WHAT THIS TRAINER DRILLS"),
            box_row(
                f"{AMBER}1.{RESET} {WHITE}4-Step Elimination Method & 5 Distractor "
                f"Archetypes{RESET}"
            ),
            box_row(
                f"{AMBER}2.{RESET} {WHITE}120-Minute Two-Pass Pacing Plan "
                f"(85m + 30m + 5m = 120m){RESET}"
            ),
            box_row(
                f"{AMBER}3.{RESET} {WHITE}3 Cross-Section Scenarios "
                f"(Q1 Sec 1+3+4, Q2 3+5, Q3 Choose TWO){RESET}"
            ),
            box_bottom("Enter: start | m: method | a: archetypes | p: pacing | q: quit"),
        ]
    )
    return lines


def render_method_frame() -> list[str]:
    lines: list[str] = [
        box_top("THE 4-STEP ELIMINATION METHOD", "PART 1 SCENARIO SYSTEM"),
        box_row(
            f"{BOLD}{AMBER}STEP 1  READ THE FINAL ASK FIRST{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"  {WHITE}Check Single vs Choose TWO + goal (min ops, 0 code, residency).{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}STEP 2  EXTRACT THE DECIDING CONSTRAINT(S){RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"  {WHITE}Ignore story fluff. Highlight 2-3 hard nouns, caps & AND clauses.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}STEP 3  ELIMINATE 3 OPTIONS BY MECHANISM{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"  {WHITE}Name the exact limit, wrong layer, retired flag, or broken clause.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}STEP 4  RE-CHECK SURVIVOR AGAINST EVERY 'AND' CLAUSE{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"  {WHITE}Confirm every requirement passes to defeat Half-Right Clause Traps.{RESET}"
        ),
        box_sep("GOLDEN RULE FOR CHOOSE-TWO ITEMS"),
        box_row(
            f"{GREEN}*{RESET} {WHITE}Each survivor owns one distinct constraint pillar; "
            f"cut 3 wrong first.{RESET}"
        ),
        box_bottom("Enter: next (archetypes) | p: pacing | 1-3: Q1-Q3 | s: score | q"),
    ]
    return lines


def render_archetypes_frame() -> list[str]:
    lines: list[str] = [
        box_top("THE 5 DISTRACTOR ARCHETYPES", "SPOT & ELIMINATE FAST"),
    ]
    for idx, (code, name, signal) in enumerate(DISTRACTOR_ARCHETYPES, 1):
        lines.append(
            box_row(
                f"{BOLD}{CORAL}{idx}. [{code:<15}]{RESET} {BOLD}{WHITE}{name}{RESET}",
                bg=BG_CARD,
            )
        )
        lines.append(box_row(f"   {MUTED}->{RESET} {WHITE}{signal}{RESET}"))
    lines.extend(
        [
            box_sep("WHY MECHANISM BEATS INTUITION"),
            box_row(
                f"{GREEN}*{RESET} {WHITE}Never pick by familiarity: cross out "
                f"3 options w/ concrete proof.{RESET}"
            ),
            box_bottom("Enter: start Q1 | m: method | p: pacing | 1-3: Q1-Q3 | s: score | q"),
        ]
    )
    return lines


def render_pacing_frame() -> list[str]:
    total = sum(mins for _, mins, _, _ in PACING_PHASES)
    assert total == EXAM_TOTAL_MINUTES
    lines: list[str] = [
        box_top("120-MINUTE TWO-PASS PACING PLAN", "50-60 Qs · 0 BLANKS"),
        box_row(
            f"{GREEN}[{'=' * 35}{AMBER}{'=' * 12}{CYAN}{'=' * 3}{GREEN}]{RESET} "
            f"{BOLD}{WHITE}120 MIN TOTAL{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f" {GREEN}PASS 1: 85m (71%){RESET}       "
            f"{AMBER}PASS 2: 30m (25%){RESET}  {CYAN}AUDIT: 5m{RESET}"
        ),
        box_sep("PHASE BREAKDOWN (85 + 30 + 5 = 120 MIN)"),
    ]
    colors = (GREEN, AMBER, CYAN)
    for (phase, mins, window, rule), col in zip(PACING_PHASES, colors):
        lines.append(
            box_row(
                f"{BOLD}{col}{phase:<18}{RESET} {WHITE}{mins:2d}m{RESET} "
                f"{MUTED}({window:<11}){RESET}",
                bg=BG_CARD,
            )
        )
        lines.append(box_row(f"  {WHITE}{rule}{RESET}"))
    lines.extend(
        [
            box_sep("THE MINUTE-65 50/50 SPLIT RULE"),
            box_row(
                f"{AMBER}*{RESET} {WHITE}Stuck at 90s? Lock best guess + click "
                f"Mark for Review + move on.{RESET}"
            ),
            box_row(
                f"{GREEN}*{RESET} {WHITE}Pass 2 switch rule: change ONLY when "
                f"a mechanism disproves Pass 1.{RESET}"
            ),
            box_bottom("Enter: next (Q2) | m: method | a: archetypes | 1-3: Q | q: quit"),
        ]
    )
    return lines


def render_question_frame(q: ScenarioQuestion, stage: int) -> list[str]:
    """Render one question stage cleanly within <= 76x24:
    stage 0: raw   (unmarked dense stem + options — Step 1 Read final ask)
    stage 1: mark  (inline amber Deciding Constraints + fluff dimmed — Step 2)
    stage 2: elim1 (1st distractor struck through w/ archetype)
    stage 3: elim2 (2nd distractor struck through)
    stage 4: elim  (all 3 distractors struck through — Step 3)
    stage 5: ans   (survivor(s) lit green + Step 4 AND-clause check)
    """
    stage_tags = {
        0: "1/6 ASK",
        1: "2/6 MARK",
        2: "3/6 ELIM 1",
        3: "4/6 ELIM 2",
        4: "5/6 ELIM 3",
        5: "6/6 PASS",
    }
    mode_tag = "CHOOSE 2" if q.ask_type == "CHOOSE TWO" else "1-SELECT"
    right_badge = f"{q.sections} · {mode_tag} · {stage_tags[stage]}"
    lines: list[str] = [box_top(f"Q{q.number}/3 · {q.title}", right_badge)]

    # On Q3 (5 options), stages >= 2 use compact extracted constraints so total rows <= 24.
    # On Q1 & Q2 (4 options), keep the highlighted stem visible through elim/ans!
    compact_stem = (len(q.options) >= 5 and stage >= 2)

    if not compact_stem:
        for ln in q.stem_lines:
            if stage == 0:
                lines.append(box_row(f"{WHITE}{ln}{RESET}"))
            else:
                lines.append(box_row(highlight_stem_line(ln, q.highlights)))
        if stage == 1:
            lines.append(box_sep("STEP 2 · DECIDING CONSTRAINTS EXTRACTED"))
            for c_ln in q.constraint_summary:
                lines.append(box_row(f"{BOLD}{AMBER}{c_ln}{RESET}", bg=BG_CARD))
            lines.append(box_sep("OPTIONS"))
        else:
            lines.append(box_sep("OPTIONS" if stage == 0 else "STEP 3 · ELIMINATE BY MECHANISM"))
    else:
        for c_ln in q.constraint_summary:
            lines.append(box_row(f"{BOLD}{AMBER}{c_ln}{RESET}", bg=BG_CARD))
        lines.append(box_sep("STEP 3 · ELIMINATE 3 WRONG TO ISOLATE 2 SURVIVORS"))

    eliminated: set[str] = set()
    if stage >= 2:
        eliminated.add(q.elim_order[0])
    if stage >= 3:
        eliminated.add(q.elim_order[1])
    if stage >= 4:
        eliminated.add(q.elim_order[2])

    for opt in q.options:
        if opt.letter in eliminated:
            lines.append(
                box_row(
                    f"{CORAL}{BOLD}X {opt.letter}.{RESET} "
                    f"{MUTED}{STRIKE}{opt.text}{RESET}"
                )
            )
            lines.append(box_row(f"   {CORAL}-> {opt.elim_reason}{RESET}"))
        elif stage == 5 and opt.letter in q.correct:
            lines.append(
                box_row(
                    f"{GREEN}{BOLD}OK [{opt.letter}] {opt.text}{RESET}",
                    bg=BG_OK,
                )
            )
        else:
            lines.append(
                box_row(
                    f"{CYAN}{BOLD}[{opt.letter}]{RESET} {WHITE}{opt.text}{RESET}"
                )
            )

    if stage == 0:
        ask_note = (
            "ASK: Single-select — isolate constraints before reading options."
            if q.ask_type == "SINGLE-SELECT"
            else "ASK: CHOOSE TWO — find 2 complementary pillars, cut 3 wrong."
        )
        lines.append(box_sep("STEP 1 · READ FINAL ASK FIRST"))
        lines.append(box_row(f"{CYAN}{ask_note}{RESET}"))
        lines.append(box_bottom("Enter: extract deciding constraints | b: back | q: quit"))
    elif stage == 1:
        lines.append(
            box_bottom("PAUSE & PREDICT -> Enter: start eliminating distractors")
        )
    elif stage in (2, 3):
        lines.append(box_bottom("Enter: eliminate next distractor | b: back | q: quit"))
    elif stage == 4:
        lines.append(
            box_bottom("Enter: Step 4 re-check survivor(s) vs every AND clause")
        )
    else:
        lines.append(box_sep("STEP 4 · RE-CHECK EVERY 'AND' CLAUSE"))
        for chk in q.and_check:
            lines.append(box_row(f"{GREEN}{chk}{RESET}", bg=BG_CARD))
        lines.append(box_row(f"{MUTED}REF: {q.doc_ref}{RESET}"))
        nxt = "PACING" if q.number == 1 else (f"Q{q.number + 1}" if q.number < len(QUESTIONS) else "SCORECARD")
        lines.append(box_bottom(f"Enter: next ({nxt}) | b: back | s: score | q: quit"))

    return lines


def render_scorecard_frame() -> list[str]:
    lines: list[str] = [
        box_top("PART 1 SCENARIO DRILL · SCORECARD", "3 / 3 VERIFIED"),
        box_row(
            f"{BOLD}{GREEN}SCORE: 3 / 3 VERIFIED{RESET}   "
            f"{CYAN}KEY: Q1=C · Q2=B · Q3=A+D (Choose TWO){RESET}",
            bg=BG_OK,
        ),
        box_sep("WORKED CROSS-SECTION SCENARIOS"),
        box_row(
            f"{GREEN}Q1 [C]{RESET} {WHITE}Sec 1+3+4: Agent Runtime (europe-west4, CMEK, min=0){RESET}"
        ),
        box_row(
            f"   {MUTED}Cut: A [HARD-LIMIT] | B [OVER-ENGINEERED] | D [HALF-RIGHT]{RESET}"
        ),
        box_row(
            f"{GREEN}Q2 [B]{RESET} {WHITE}Sec 3+5: Registry->Agent-to-Anywhere GW + MA DRY_RUN{RESET}"
        ),
        box_row(
            f"   {MUTED}Cut: A [LOOK-ALIKE] | C [HALF-RIGHT] | D [DEPRECATED]{RESET}"
        ),
        box_row(
            f"{GREEN}Q3 [A+D]{RESET} {WHITE}Sec 4+5 (2): RunConfig+OTel + Agent ID/Org PAB set{RESET}"
        ),
        box_row(
            f"   {MUTED}Cut: B [LOOK-ALIKE] | C [HARD-LIMIT] | E [ANTI-PATTERN]{RESET}"
        ),
        box_sep("EXAM-DAY EXECUTION CHECKLIST"),
        box_row(
            f"{AMBER}METHOD:{RESET} {WHITE}1 Ask -> 2 Constraints -> 3 Cut 3 -> 4 Check ANDs{RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{AMBER}CLOCK :{RESET} {WHITE}Pass 1: 85m (<=90s/Q) + Pass 2: 30m + Audit: 5m = 120m{RESET}"
        ),
        box_row(
            f"{AMBER}BLANKS:{RESET} {WHITE}0 guessing penalty -> never leave a blank; verify 2s{RESET}"
        ),
        box_row(
            f"{CYAN}CARD  :{RESET} {WHITE}exam-pacing-method-card.md (1-page strategy card){RESET}"
        ),
        box_bottom("Press q to exit | m: method | a: archetypes | p: pacing | 1-3: Q"),
    ]
    return lines


def render_screen(name: str) -> list[str]:
    """Render any named deterministic screen."""
    key = name.strip().lower()
    if key == "overview":
        return render_overview_frame()
    if key == "method":
        return render_method_frame()
    if key == "archetypes":
        return render_archetypes_frame()
    if key == "pacing":
        return render_pacing_frame()
    if key == "scorecard":
        return render_scorecard_frame()

    m = re.fullmatch(r"q([1-3])_(raw|mark|elim1|elim2|elim3|elim|ans)", key)
    if m:
        q = QUESTIONS[int(m.group(1)) - 1]
        stage_map = {
            "raw": 0,
            "mark": 1,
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
    names = ["overview", "method", "archetypes", "pacing"]
    for n in range(1, len(QUESTIONS) + 1):
        names.extend(
            [
                f"q{n}_raw",
                f"q{n}_mark",
                f"q{n}_elim1",
                f"q{n}_elim2",
                f"q{n}_elim",
                f"q{n}_ans",
            ]
        )
    names.append("scorecard")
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
    lines: Sequence[str], clear: bool = True, center: bool = True
) -> None:
    pad_left = ""
    pad_top = ""
    if center and sys.stdout.isatty():
        cols, rows = shutil.get_terminal_size((BOX_W, MAX_ROWS))
        left_n = max(0, (cols - BOX_W) // 2)
        anchor_h = max(ANCHOR_ROWS, len(lines))
        top_n = max(0, (rows - anchor_h) // 2)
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


def run_interactive(start_screen: str = "method") -> int:
    """Step through trainer screens with hidden cursor restored in try/finally."""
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
                idx = seq.index("method")
                continue
            if key in ("a", "A"):
                idx = seq.index("archetypes")
                continue
            if key in ("p", "P"):
                idx = seq.index("pacing")
                continue
            if key in ("s", "S"):
                idx = seq.index("scorecard")
                continue
            if key in ("1", "2", "3"):
                idx = seq.index(f"q{key}_raw")
                continue
            if key in ("b", "B"):
                idx = max(0, idx - 1)
                continue
            if key in ("\r", "\n", " ", "n", "N"):
                if idx >= len(seq) - 1:
                    return 0
                idx += 1
    finally:
        sys.stdout.write(SHOW_CURSOR)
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
            sys.stdout.write(SHOW_CURSOR)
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
        sys.stdout.write(SHOW_CURSOR)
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
        description="Part 1 Scenario Method Interactive Trainer (L10.3)"
    )
    parser.add_argument(
        "--screen",
        help=(
            "Render one named screen (overview, method, archetypes, pacing, "
            "q1_raw..q3_ans, scorecard)."
        ),
    )
    parser.add_argument(
        "--start",
        default="method",
        help="Starting screen for interactive mode (default: method).",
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
    if args.auto_preview:
        return run_auto_preview(
            delay=args.delay, clear=not args.no_clear and sys.stdout.isatty()
        )
    check_all_frames()
    return run_interactive(start_screen=args.start)


if __name__ == "__main__":
    raise SystemExit(main())
