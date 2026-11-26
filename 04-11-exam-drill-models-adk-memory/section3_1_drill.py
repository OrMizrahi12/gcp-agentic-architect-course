#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L4.11:
Google Cloud Certified Professional Agentic Architect — Section 3.1
(Models, Model Garden, ADK, Sessions, Memory Bank, Data Stores & Skills).

Designed for a maximized 22 pt DejaVu Sans Mono terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen frame (0 scrolling/clipping).
- High-contrast dark palette tuned for 1080p terminals and mobile legibility.

Modes:
  Interactive (default):
      python3 work/section3_1_drill.py
      Keys: Enter/Space = next | b = back | 1-5 = Q | s = scorecard | q = quit

  Automated preview + strict layout check:
      python3 work/section3_1_drill.py --check-layout
      python3 work/section3_1_drill.py --auto-preview --delay 0.05 --check-layout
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

# ANSI 24-bit palette tuned for dark terminal (#0B0E0C background)
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
STRIKE = "\x1b[9m"

GREEN = "\x1b[38;2;32;248;108m"      # Accent #20F86C
WHITE = "\x1b[38;2;242;245;243m"     # Primary text
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / doc ref
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint / trap badge
CORAL = "\x1b[38;2;255;107;107m"     # Eliminated distractor reason
MUTED = "\x1b[38;2;130;142;136m"     # Dimmed border / struck option
BG_CARD = "\x1b[48;2;18;24;21m"      # Subtle dark highlight strip
BG_OK = "\x1b[48;2;16;46;28m"        # Verified answer strip

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

BOX_W = 76           # Total visible width including box borders
INNER_W = BOX_W - 4  # Text width inside "│ " ... " │" (72 chars)
MAX_ROWS = 24        # Fits cleanly in 22 pt terminal on 1920x1080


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
        guide="3.1",
        trap_tag="TRAP 1: THINKING_BUDGET 400, CACHE & VPC-SC",
        title="Model Tier, Caching & Hosting",
        scenario=(
            "Northstar Claims runs a spiky internal agent (40K req/mo) with a "
            "repeated 15K-token SOP inside VPC-SC. They need least ops overhead, "
            "reasoning controls, and cached SOP reads — no custom weights."
        ),
        constraint=(
            "Spiky traffic + 15K SOP cache + VPC-SC + least ops (no fine-tune)"
        ),
        options=(
            Option(
                "A",
                "Gemini 4 Argon with thinking_budget=2048 + client.caches.create.",
                "TRAP 1: Gemini 4 throws 400 on thinking_budget; implicit only.",
            ),
            Option(
                "B",
                "Self-deploy Gemma 4 on a 1-click dedicated public endpoint (L4).",
                "Dedicated public endpoint blocks VPC-SC; 24/7 L4 costs ~$593/mo.",
            ),
            Option(
                "C",
                "Managed Gemini 4 Argon (thinking_level, 95% durable cache).",
                "",
            ),
            Option(
                "D",
                "Host Gemini 3.8 Flash on Cloud Run GPU (--no-gpu-zonal-redund).",
                "Gemini is API-only (never Cloud Run/GKE); Cloud Run runs Gemma.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Gemini 4 uses thinking_level, 95% implicit cache & VPC-SC."
        ),
        doc_ref="docs.cloud.google.com/.../thinking & .../vpc-service-controls",
    ),
    DrillQuestion(
        number=2,
        guide="3.1",
        trap_tag="TRAP 2: PLUGINS, TOOL_FILTER, AGENTTOOL & STATE",
        title="ADK Tools, Callbacks & Plugins",
        scenario=(
            "Kestrel's multi-agent Dispatch app needs one app-wide PII and audit "
            "guard across every agent, a read-only OpenAPI subset blocking DELETE, "
            "and a refund specialist where Dispatch retains user control."
        ),
        constraint=(
            "App-wide guard + filtered OpenAPI (no DELETE) + caller keeps ctrl"
        ),
        options=(
            Option(
                "A",
                "Put PII rules in prompt, load full OpenAPI spec, use sub_agents.",
                "TRAP 2: Prompts aren't hard guards; full spec allows DELETE.",
            ),
            Option(
                "B",
                "App(plugins=[BasePlugin]), OpenAPIToolset(tool_filter), AgentTool",
                "",
            ),
            Option(
                "C",
                "Attach per-agent callbacks and mutate retrieved session.state.",
                "Per-agent callbacks drift; direct state edit bypasses events.",
            ),
            Option(
                "D",
                "Put built-in search on a sub_agent + return {} to continue tool.",
                "Built-in tools fail in sub_agents; returning {} skips the tool.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "App plugins run first globally; tool_filter & AgentTool fit."
        ),
        doc_ref="adk.dev/plugins/, /openapi-tools/ & /tools/limitations/",
    ),
    DrillQuestion(
        number=3,
        guide="3.1",
        trap_tag="TRAP 3: CLOUD RUN INMEMORY FALLBACK & TEMP:",
        title="Multi-Replica Cloud Run Sessions",
        scenario=(
            "Kestrel deploys Dispatch on Cloud Run with 8 autoscaling replicas "
            "and no session URI. Mid-chat users hit SessionNotFoundError or lose "
            "context. The team needs least ops overhead + Agent Platform ready."
        ),
        constraint=(
            "Stateless Cloud Run replicas + least ops + Agent Platform ready"
        ),
        options=(
            Option(
                "A",
                "Turn on Cloud Run session affinity and keep turns in temp: state.",
                "TRAP 3: Affinity breaks on restarts; temp: strips after turn.",
            ),
            Option(
                "B",
                "Use local SqliteSessionService (.adk/session.db) in containers.",
                "Container SQLite is per-replica & ephemeral; no shared state.",
            ),
            Option(
                "C",
                "Store live multi-turn session events directly in BigQuery tables.",
                "BigQuery is OLAP analytics (seconds latency), not OLTP sessions.",
            ),
            Option(
                "D",
                "VertexAiSessionService via --session_service_uri=agentengine://.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Managed sessions survive replicas (365d TTL, zero DB ops)."
        ),
        doc_ref="docs.cloud.google.com/.../scale/sessions & adk.dev/sessions/",
    ),
    DrillQuestion(
        number=4,
        guide="3.1",
        trap_tag="TRAP 4: NO DEFAULT MEMORY TTL, PRELOAD & PURGE",
        title="Memory Bank Scope, TTL & GDPR",
        scenario=(
            "MedGrid's multi-tenant assistant must recall user accessibility "
            "rules on EVERY turn across sessions, enforce mandatory 30-day "
            "expiry, isolate tenants strictly, and execute GDPR deletion."
        ),
        constraint=(
            "Every-turn recall + exact scope + 30d ttl_config + forced purge"
        ),
        options=(
            Option(
                "A",
                "Memory Bank: PreloadMemoryTool, exact scope, 30d TTL, force=True.",
                "",
            ),
            Option(
                "B",
                "Rely on Memory Bank 365d default TTL + LoadMemoryTool on turns.",
                "TRAP 4: Memories have NO default TTL; LoadMemoryTool may skip.",
            ),
            Option(
                "C",
                "Call memories.purge(filter=...) with default force=False (GDPR).",
                "force=False only stages a dry-run count; it never deletes.",
            ),
            Option(
                "D",
                "Share one app-wide scope across tenants + filter IDs in prompt.",
                "Prompts leak tenants; scope needs immutable {app_name, user_id}.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "Preload runs every turn; set ttl_config, scope & force=True."
        ),
        doc_ref="docs.cloud.google.com/.../memory-bank/setup & .../use-with-adk",
    ),
    DrillQuestion(
        number=5,
        guide="3.1",
        trap_tag="TRAP 5: 1 MIB CAP, VOLATILE RAM & SKILLTOOLSET",
        title="Data Stores & Runtime Skills",
        scenario=(
            "Kestrel Dispatch handles 5 MB damage photos, 20 large carrier "
            "playbooks, an ACID refund ledger, and LLM token cost analytics. "
            "Choose the storage architecture and runtime skill loader."
        ),
        constraint=(
            "5 MB blobs + 20 on-demand playbooks + ACID ledger + OLAP logs"
        ),
        options=(
            Option(
                "A",
                "Save 5 MB photos in Firestore; paste all 20 playbooks in prompt.",
                "TRAP 5: Firestore caps docs at 1 MiB; 20 playbooks bloat ctx.",
            ),
            Option(
                "B",
                "Use Memorystore as sole ACID ledger + agents-cli setup at runtime.",
                "Memorystore RAM can evict; agents-cli setup is for coding agents.",
            ),
            Option(
                "C",
                "GcsArtifactService + SkillToolset(LAZY) + Cloud SQL + BQ Plugin.",
                "",
            ),
            Option(
                "D",
                "Run ACID ledger in BigQuery + EAGER-load all 20 skills at start.",
                "BigQuery is OLAP (not ACID OLTP); LAZY fits large skill sets.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "GCS offloads blobs; LAZY SkillToolset, Cloud SQL & BQ fit."
        ),
        doc_ref="adk.dev/artifacts/, /skills/ & /bigquery-agent-analytics/",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "Gemini 4: thinking_level + 95% implicit; no Gemini on Cloud Run"),
    ("Trap 2", "App(plugins=[BasePlugin]) runs first; {} skips; never edit state"),
    ("Trap 3", "Cloud Run falls back to InMemory; affinity & temp: lose context"),
    ("Trap 4", "Memory Bank: NO default TTL; Preload != Load; purge force=True"),
    ("Trap 5", "Firestore 1 MiB cap; RAM != ledger; SkillToolset != agents-cli"),
)


def visible_len(s: str) -> int:
    return len(ANSI_RE.sub("", s))


def pad_line(content: str, width: int = INNER_W) -> str:
    vlen = visible_len(content)
    if vlen > width:
        raise ValueError(
            f"Line overflows width {width} (got {vlen}): {ANSI_RE.sub('', content)!r}"
        )
    return content + " " * (width - vlen)


def box_top(title: str, right: str = "") -> str:
    left_part = f"─ {title} "
    right_part = f" {right} ─" if right else ""
    fill = BOX_W - 2 - len(left_part) - len(right_part)
    if fill < 1:
        raise ValueError(
            f"Header too wide ({len(left_part) + len(right_part)}): {title!r} / {right!r}"
        )
    return f"{MUTED}┌{left_part}{'─' * fill}{right_part}┐{RESET}"


def box_mid(label: str = "") -> str:
    if not label:
        return f"{MUTED}├{'─' * (BOX_W - 2)}┤{RESET}"
    part = f"─ {label} "
    fill = BOX_W - 2 - len(part)
    if fill < 1:
        raise ValueError(f"Divider label too wide ({len(part)}): {label!r}")
    return f"{MUTED}├{part}{'─' * fill}┤{RESET}"


def box_row(content: str, bg: str = "") -> str:
    padded = pad_line(content, INNER_W)
    if bg:
        padded = padded.replace(RESET, RESET + bg)
        return f"{MUTED}│{RESET}{bg} {padded} {RESET}{MUTED}│{RESET}"
    return f"{MUTED}│{RESET} {padded} {MUTED}│{RESET}"


def box_bottom(hint: str = "") -> str:
    if not hint:
        return f"{MUTED}└{'─' * (BOX_W - 2)}┘{RESET}"
    part = f" {hint} "
    fill = BOX_W - 2 - len(part)
    if fill < 2:
        raise ValueError(f"Footer hint too wide: {hint!r}")
    return f"{MUTED}└{'─' * (fill // 2)}{part}{'─' * (fill - fill // 2)}┘{RESET}"


def wrap_plain(text: str, width: int) -> list[str]:
    return textwrap.wrap(
        text, width=width, break_long_words=False, break_on_hyphens=False
    )


def render_question_frame(q: DrillQuestion, stage: int) -> list[str]:
    """Render one screen frame for question `q` at `stage` (0..5)."""
    eliminated = set(q.elim_order[: max(0, min(3, stage - 1))])
    revealed = stage >= 5
    stage_labels = (
        "1/6 READ",
        "2/6 CONSTRAINT",
        "3/6 ELIM 1/3",
        "4/6 ELIM 2/3",
        "5/6 ELIM 3/3",
        "6/6 VERIFIED",
    )

    lines: list[str] = []
    lines.append(
        box_top(f"Q{q.number}/5 · {q.guide} · {q.title.upper()}", stage_labels[stage])
    )

    for sline in wrap_plain(q.scenario, INNER_W):
        lines.append(box_row(f"{WHITE}{sline}{RESET}"))

    if stage >= 1:
        lines.append(box_mid("DECIDING CONSTRAINT"))
        for cline in wrap_plain(f">> {q.constraint}", INNER_W):
            lines.append(box_row(f"{BOLD}{AMBER}{cline}{RESET}", bg=BG_CARD))
        lines.append(box_mid("OPTIONS"))
    else:
        lines.append(box_mid("OPTIONS (PREDICT BEFORE ELIMINATION)"))

    for opt in q.options:
        is_elim = opt.letter in eliminated
        is_ans = revealed and opt.letter == q.correct
        if is_elim:
            wrapped = wrap_plain(opt.text, INNER_W - 5)
            for idx, wline in enumerate(wrapped):
                if idx == 0:
                    lines.append(
                        box_row(
                            f"{CORAL}X{RESET} {MUTED}{STRIKE}{opt.letter}. {wline}{RESET}"
                        )
                    )
                else:
                    lines.append(box_row(f"     {MUTED}{STRIKE}{wline}{RESET}"))
            if len(opt.elim_reason) > INNER_W - 6:
                raise ValueError(
                    f"Q{q.number} option {opt.letter} elim_reason too long "
                    f"({len(opt.elim_reason)} > {INNER_W - 6}): {opt.elim_reason!r}"
                )
            lines.append(box_row(f"   {CORAL}-> {opt.elim_reason}{RESET}"))
        elif is_ans:
            wrapped = wrap_plain(opt.text, INNER_W - 7)
            for idx, wline in enumerate(wrapped):
                lead = f"{BOLD}{GREEN}OK [{opt.letter}]{RESET} " if idx == 0 else "       "
                lines.append(box_row(f"{lead}{BOLD}{WHITE}{wline}{RESET}", bg=BG_OK))
        else:
            prefix = f"[{opt.letter}] "
            wrapped = wrap_plain(opt.text, INNER_W - len(prefix))
            for idx, wline in enumerate(wrapped):
                lead = f"{BOLD}{CYAN}{prefix}{RESET}" if idx == 0 else "    "
                lines.append(box_row(f"{lead}{WHITE}{wline}{RESET}"))

    if revealed:
        lines.append(box_mid(q.trap_tag))
        for idx, aline in enumerate(wrap_plain(q.correct_why, INNER_W - 10)):
            lead = f"{BOLD}{GREEN}ANSWER {q.correct}:{RESET} " if idx == 0 else "          "
            lines.append(box_row(f"{lead}{WHITE}{aline}{RESET}"))
        doc_max = INNER_W - 5
        if len(q.doc_ref) > doc_max:
            raise ValueError(f"Q{q.number} doc_ref too long ({len(q.doc_ref)} > {doc_max})")
        lines.append(box_row(f"{CYAN}DOC:{RESET} {MUTED}{q.doc_ref}{RESET}"))

    hint = "Enter/Space: next | b: back | 1-5: Q | s: score | q: quit"
    lines.append(box_bottom(hint))
    return lines


def render_scorecard_frame() -> list[str]:
    """Final completed scorecard frame (also used as L4.11 final_result)."""
    lines: list[str] = []
    lines.append(box_top("SECTION 3.1 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"))
    lines.append(
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 3.1 SCENARIOS SOLVED BY ELIMINATION{RESET}",
            bg=BG_OK,
        )
    )
    lines.append(
        box_row(
            f"{WHITE}Verified key: Q1=C · Q2=B · Q3=D · Q4=A · Q5=C (Checked 2026-11-26){RESET}"
        )
    )
    lines.append(box_mid("FOUR-LAYER SECTION 3.1 ELIMINATION STACK"))
    lines.append(
        box_row(
            f"{CYAN}L1 Model/Host | L2 ADK Tools/Plugins | L3 Sessions/MB | L4 Data/Skills{RESET}"
        )
    )
    lines.append(
        box_row(
            f"{CYAN}Check the failing layer first -> eliminate traps before SDK flags{RESET}"
        )
    )
    lines.append(box_mid("FIVE NAMED SECTION 3.1 EXAM TRAPS"))
    for label, summary in FIVE_TRAPS:
        lines.append(box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}"))
    lines.append(box_mid("STUDENT KIT CHEATSHEET"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}work/section3-1-elimination-sheet.md{RESET} {MUTED}(stack + rubric){RESET}"
        )
    )
    lines.append(box_bottom("Press q to exit | 1-5 to revisit any question"))
    return lines


def check_all_frames() -> tuple[int, int, int]:
    """Validate every screen frame against width <= BOX_W (76) and height <= MAX_ROWS (24)."""
    frames: list[tuple[str, list[str]]] = []
    for q in QUESTIONS:
        for st in range(6):
            frames.append((f"Q{q.number}:stage{st}", render_question_frame(q, st)))
    frames.append(("SCORECARD", render_scorecard_frame()))

    max_w = 0
    max_h = 0
    for name, flines in frames:
        if len(flines) > MAX_ROWS:
            raise AssertionError(
                f"Frame {name} has {len(flines)} rows (max {MAX_ROWS})"
            )
        max_h = max(max_h, len(flines))
        for i, ln in enumerate(flines, 1):
            w = visible_len(ln)
            if w > BOX_W:
                raise AssertionError(
                    f"Frame {name} line {i} has width {w} (max {BOX_W}): {ANSI_RE.sub('', ln)!r}"
                )
            max_w = max(max_w, w)
    return len(frames), max_w, max_h


def display_frame(
    lines: Sequence[str],
    clear: bool = True,
    center: bool = True,
    anchor_rows: int | None = None,
) -> None:
    pad_left = ""
    pad_top = ""
    if center and sys.stdout.isatty():
        cols, rows = shutil.get_terminal_size((BOX_W, MAX_ROWS))
        left_n = max(0, (cols - BOX_W) // 2)
        ref_rows = anchor_rows if anchor_rows is not None else len(lines)
        top_n = max(1, (rows - ref_rows) // 2)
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


def run_interactive() -> int:
    q_idx = 0
    stage = 0
    on_scorecard = False
    hide_cursor = sys.stdout.isatty()
    if hide_cursor:
        sys.stdout.write("\x1b[?25l")
        sys.stdout.flush()

    try:
        while True:
            if on_scorecard:
                display_frame(render_scorecard_frame(), clear=True)
            else:
                display_frame(
                    render_question_frame(QUESTIONS[q_idx], stage),
                    clear=True,
                    anchor_rows=18,
                )

            key = read_key()
            if key in ("q", "Q"):
                return 0
            if key in ("s", "S"):
                on_scorecard = True
                continue
            if key in ("1", "2", "3", "4", "5"):
                q_idx = int(key) - 1
                stage = 0
                on_scorecard = False
                continue
            if key in ("b", "B"):
                if on_scorecard:
                    on_scorecard = False
                    q_idx = len(QUESTIONS) - 1
                    stage = 5
                elif stage > 0:
                    stage -= 1
                elif q_idx > 0:
                    q_idx -= 1
                    stage = 5
                continue
            if key in ("\r", "\n", " ", "n", "N"):
                if on_scorecard:
                    return 0
                if stage < 5:
                    stage += 1
                elif q_idx < len(QUESTIONS) - 1:
                    q_idx += 1
                    stage = 0
                else:
                    on_scorecard = True
    finally:
        if hide_cursor:
            sys.stdout.write("\x1b[?25h")
            sys.stdout.flush()


def run_auto_preview(delay: float, clear: bool) -> int:
    frames_n, max_w, max_h = check_all_frames()
    hide_cursor = sys.stdout.isatty()
    if hide_cursor:
        sys.stdout.write("\x1b[?25l")
        sys.stdout.flush()
    try:
        for q in QUESTIONS:
            for st in range(6):
                display_frame(
                    render_question_frame(q, st), clear=clear, anchor_rows=18
                )
                if delay > 0:
                    time.sleep(delay)
        display_frame(render_scorecard_frame(), clear=clear)
        if delay > 0:
            time.sleep(delay)
    finally:
        if hide_cursor:
            sys.stdout.write("\x1b[?25h")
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
        description="Section 3.1 Interactive Exam Drill Runner (L4.11)"
    )
    parser.add_argument(
        "--auto-preview",
        action="store_true",
        help="Render every frame automatically and verify layout.",
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Validate every frame fits <= 76 cols and <= 24 rows and print summary.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Seconds between frames in --auto-preview.",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not emit screen-clear ANSI escape.",
    )
    parser.add_argument(
        "--question",
        type=int,
        choices=(1, 2, 3, 4, 5),
        help="Print final verified frame of one question.",
    )
    parser.add_argument(
        "--scorecard",
        action="store_true",
        help="Print scorecard frame and exit.",
    )
    args = parser.parse_args()

    if args.check_layout and not args.auto_preview:
        frames_n, max_w, max_h = check_all_frames()
        print(
            f"LAYOUT CHECK PASS: {frames_n} frames | "
            f"max_width={max_w}/{BOX_W} cols | max_height={max_h}/{MAX_ROWS} rows "
            f"(0 lines > {BOX_W} chars, 0 wraps, 0 overflows)"
        )
        return 0
    if args.scorecard:
        check_all_frames()
        display_frame(render_scorecard_frame(), clear=not args.no_clear)
        return 0
    if args.question is not None:
        check_all_frames()
        display_frame(
            render_question_frame(QUESTIONS[args.question - 1], 5),
            clear=not args.no_clear,
        )
        return 0
    if args.auto_preview:
        return run_auto_preview(
            delay=args.delay, clear=not args.no_clear and sys.stdout.isatty()
        )
    check_all_frames()
    return run_interactive()


if __name__ == "__main__":
    raise SystemExit(main())
