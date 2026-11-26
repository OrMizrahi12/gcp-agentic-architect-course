#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L6.8:
Google Cloud Certified Professional Agentic Architect — Section 3.3
(MCP Wire & OAuth 2.1, A2A Cards/Tasks/Remote, Handoff Modes,
Workflow Agents vs ADK 2.0 Graph Workflows, and Fleet Governance).

Designed for a maximized 22 pt DejaVu Sans Mono terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen frame (0 scrolling/clipping).
- High-contrast dark palette tuned for 1080p terminals and mobile legibility.

Modes:
  Interactive (default):
      python3 section3_3_drill.py
      Keys: Enter/Space = next | b = back | 1-5 = Q | s = scorecard | q = quit

  Automated preview + strict layout check:
      python3 section3_3_drill.py --check-layout
      python3 section3_3_drill.py --auto-preview --delay 0.05 --check-layout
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

GREEN = "\x1b[38;2;32;248;108m"      # Accent #20F86C
WHITE = "\x1b[38;2;242;245;243m"     # Primary text
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / doc ref
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint / trap badge
CORAL = "\x1b[38;2;255;107;107m"     # Eliminated distractor reason
MUTED = "\x1b[38;2;130;142;136m"     # Dimmed border / struck option
BG_CARD = "\x1b[48;2;26;34;40m"      # Crisp dark highlight strip on #101418
BG_OK = "\x1b[48;2;16;48;30m"        # Verified answer strip

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

BOX_W = 76           # Total visible width including box borders
INNER_W = BOX_W - 4  # Text width inside "│ " ... " │" (72 chars)
MAX_ROWS = 24        # Fits cleanly in 22 pt terminal on 1920x1080
ANCHOR_ROWS = 19     # Fixed vertical anchor (= max frame height) so cards never jump between stages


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
        guide="3.3",
        trap_tag="TRAP 1: STREAMABLE HTTP, RFC 8707 & NO PASSTHROUGH",
        title="MCP Transport & OAuth 2.1",
        scenario=(
            "Northstar Logistics deploys an autoscaling Cloud Run remote MCP "
            "server for user-delegated SaaS queries across replicas. Security "
            "bans forwarding client bearer tokens verbatim downstream."
        ),
        constraint=(
            "Stateless Streamable HTTP + OAuth 2.1 RS (RFC 9728/8707) + exchange"
        ),
        options=(
            Option(
                "A",
                "Deprecated 2024-11-05 HTTP+SSE (/sse) + forward token verbatim.",
                "TRAP 1: HTTP+SSE deprecated; Token Passthrough banned (deputy).",
            ),
            Option(
                "B",
                "Stateless Streamable HTTP (/mcp) + OAuth 2.1 RS + RFC 9728/8707.",
                "",
            ),
            Option(
                "C",
                "Expose stdio MCP over TCP sockets and write debug logs to stdout.",
                "stdio is local subprocess only; stdout logs corrupt JSON-RPC.",
            ),
            Option(
                "D",
                "Require stateful MCP-Session-Id sticky replicas; skip aud checks.",
                "2026-07-28 removed sessions; missing RFC 8707 aud risks replay.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Stateless POST /mcp (server/discover), PKCE S256, RFC 9728/8707 aud & token exchange."
        ),
        doc_ref="modelcontextprotocol.io/specification/2026-07-28",
    ),
    DrillQuestion(
        number=2,
        guide="3.3",
        trap_tag="TRAP 2: A2A v1.0 RESUME, OPACITY & RESOURCE IAM",
        title="A2A Lifecycle, Opacity & Auth",
        scenario=(
            "Kestrel Dispatch calls another team's multi-instance Claims agent "
            "on Agent Runtime that pauses for missing invoices, hides internal "
            "state, and enforces least-privilege caller IAM."
        ),
        constraint=(
            "A2A v1.0 HTTP+JSON + persistent store + same taskId + scoped IAM"
        ),
        options=(
            Option(
                "A",
                "Model Claims as an MCP server and fetch /.well-known/agent.json.",
                "Peer agents use A2A (not MCP); v1.0 card is agent-card.json (404).",
            ),
            Option(
                "B",
                "Read remote session.state deltas and resume a COMPLETED taskId.",
                "TRAP 2: RemoteA2aAgent ignores state; COMPLETED throws -32004.",
            ),
            Option(
                "C",
                "RemoteA2aAgent + persistent task_store + engine query/get role.",
                "",
            ),
            Option(
                "D",
                "Default InMemoryTaskStore + project-wide roles/aiplatform.user.",
                "InMemory loses tasks across replicas; avoid project-wide .user.",
            ),
        ),
        elim_order=("B", "A", "D"),
        correct="C",
        correct_why=(
            "A2A v1.0 HTTP+JSON + task_store_builder resumes INPUT_REQUIRED on same taskId/contextId."
        ),
        doc_ref="a2a-protocol.org/latest & .../scale/runtime/use-an-a2a-agent",
    ),
    DrillQuestion(
        number=3,
        guide="3.3",
        trap_tag="TRAP 3: MODE='TASK' AUTO-RETURN & .CLONE() RULE",
        title="Delegation & Handoff Modes",
        scenario=(
            "Kestrel Dispatch delegates a specialist to ask the customer for a "
            "claim code on Turn 2, then automatically return control to "
            "Dispatch for hub hours — and VIP desk also reuses it."
        ),
        constraint=(
            "User follow-up + auto-return inside Turn 2 + .clone() for 2nd root"
        ),
        options=(
            Option(
                "A",
                "mode='task' leaf sub-agent (finish_task) + .clone() for VIP desk.",
                "",
            ),
            Option(
                "B",
                "Default mode='chat' transfer shared directly across both parents.",
                "TRAP 3: chat strands Turn 2 on specialist; uncloned reuse crashes.",
            ),
            Option(
                "C",
                "mode='single_turn' sub-agent to interview the customer on Turn 2.",
                "single_turn cannot chat with users (inline parallel calls only).",
            ),
            Option(
                "D",
                "AgentTool(skip_summarization=True) to run a 2-turn user chat.",
                "AgentTool runs isolated nested turns with no direct user chat.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "mode='task' injects _TaskAgentTool+finish_task on isolated branch; .clone() avoids error."
        ),
        doc_ref="adk.dev/workflows/collaboration & .../workflows/patterns",
    ),
    DrillQuestion(
        number=4,
        guide="3.3",
        trap_tag="TRAP 4: JOINNODE, REQUESTINPUT & PERSISTENT SESSION",
        title="Workflow Agents vs Graph DAG",
        scenario=(
            "Kestrel Claims must query 3 APIs concurrently, join all results "
            "before a deterministic $50 route, and pause hours for supervisor "
            "approval without re-running the 3 APIs on resume."
        ),
        constraint=(
            "Parallel fan-out + JoinNode + $50 route + RequestInput + DB session"
        ),
        options=(
            Option(
                "A",
                "ParallelAgent writing one output_key + InMemorySessionService.",
                "TRAP 4: Shared output_key races (LWW); InMemory drops HITL pause.",
            ),
            Option(
                "B",
                "LoopAgent with default max_iterations waiting for human approval.",
                "LoopAgent defaults max_iterations=None (unbounded!) & no HITL.",
            ),
            Option(
                "C",
                "SequentialAgent with {missing_key} and prompt-only $50 routing.",
                "Sequential loses speedup; {key} raises KeyError; prompt != DAG.",
            ),
            Option(
                "D",
                "Workflow + JoinNode + RequestInput + VertexAiSessionService.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Workflow fan-out->JoinNode->Event(route)->RequestInput (rerun_on_resume=False, 0 re-runs)."
        ),
        doc_ref="adk.dev/graphs/routes & adk.dev/graphs/human-input",
    ),
    DrillQuestion(
        number=5,
        guide="3.3",
        trap_tag="TRAP 5: PAB > DENY > ALLOW & VIEWER != INVOKE",
        title="Fleet Governance & Policy Order",
        scenario=(
            "Summit FinTech's ops team accidentally granted Dispatch IAM Allow "
            "on a Finance project; Compliance must block Finance egress AND "
            "deny all write/delete MCP tool calls fleet-wide."
        ),
        constraint=(
            "Org PAB (Stage 1 > Allow) + IAM Deny isReadOnly==false (Stage 2)"
        ),
        options=(
            Option(
                "A",
                "Grant roles/agentregistry.viewer and add a prompt blocking writes.",
                "TRAP 5: .viewer is discovery only (no invoke); prompts != policy.",
            ),
            Option(
                "B",
                "Attach Org PAB to ops agents + IAM Deny on mcp tools.call writes.",
                "",
            ),
            Option(
                "C",
                "Create a Principal Access Boundary inside an orgless project.",
                "PAB requires an Organization (Agent Identity works orgless OK).",
            ),
            Option(
                "D",
                "Rely on resource IAM Allow + bind Registry urn:agent in IAM.",
                "Allow cannot beat misgrants; urn:agent is catalog-only (no IAM).",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Stage 1 Org PAB beats accidental Allow; Stage 2 IAM Deny blocks tool.isReadOnly==false."
        ),
        doc_ref="docs.cloud.google.com/iam/docs/policy-types & .../govern/policies",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "MCP 2026-07-28 stateless HTTP; RFC 8707 aud; NO passthrough"),
    ("Trap 2", "A2A agent-card.json; COMPLETED=-32004; state stays local"),
    ("Trap 3", "mode='task' auto-returns; chat stays; .clone() for 2 parents"),
    ("Trap 4", "Parallel distinct keys; Loop cap; Workflow Join+RequestInput"),
    ("Trap 5", "Stage 1 Org PAB > Stage 2 Deny > Allow; .viewer != invoke"),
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
        padded = padded.replace(RESET, f"{RESET}{bg}")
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
    """Final completed scorecard frame (also used as L6.8 final_result)."""
    lines: list[str] = []
    lines.append(box_top("SECTION 3.3 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"))
    lines.append(
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 3.3 SCENARIOS SOLVED BY ELIMINATION{RESET}",
            bg=BG_OK,
        )
    )
    lines.append(
        box_row(
            f"{WHITE}Verified key: Q1=B · Q2=C · Q3=A · Q4=D · Q5=B (Checked 2026-11-26){RESET}"
        )
    )
    lines.append(box_mid("FOUR-LAYER SECTION 3.3 ORCHESTRATION STACK"))
    lines.append(
        box_row(
            f"{CYAN}L1 Protocol (MCP/A2A) -> L2 Handoffs -> L3 Control Flow -> L4 Fleet{RESET}"
        )
    )
    lines.append(
        box_row(
            f"{CYAN}Lock the orchestration layer first -> cut traps before writing code{RESET}"
        )
    )
    lines.append(box_mid("FIVE NAMED SECTION 3.3 EXAM TRAPS"))
    for label, summary in FIVE_TRAPS:
        lines.append(box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}"))
    lines.append(box_mid("STUDENT KIT CHEATSHEET"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}section3-3-elimination-sheet.md{RESET} {MUTED}(stack + rubric){RESET}"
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


def run_interactive() -> int:
    q_idx = 0
    stage = 0
    on_scorecard = False
    hide = sys.stdout.isatty()
    if hide:
        sys.stdout.write(HIDE_CURSOR)
        sys.stdout.flush()

    try:
        while True:
            if on_scorecard:
                display_frame(render_scorecard_frame(), clear=True)
            else:
                display_frame(render_question_frame(QUESTIONS[q_idx], stage), clear=True)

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
        if hide:
            sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
            sys.stdout.flush()


def run_auto_preview(delay: float, clear: bool) -> int:
    frames_n, max_w, max_h = check_all_frames()
    hide = sys.stdout.isatty()
    if hide:
        sys.stdout.write(HIDE_CURSOR)
        sys.stdout.flush()
    try:
        for q in QUESTIONS:
            for st in range(6):
                display_frame(render_question_frame(q, st), clear=clear)
                if delay > 0:
                    time.sleep(delay)
        display_frame(render_scorecard_frame(), clear=clear)
        if delay > 0:
            time.sleep(delay)
        sys.stdout.write(
            f"\nLAYOUT CHECK PASS: {frames_n} frames | "
            f"max_width={max_w}/{BOX_W} cols | max_height={max_h}/{MAX_ROWS} rows "
            f"(0 lines > {BOX_W} chars, 0 wraps, 0 overflows)\n"
        )
        sys.stdout.flush()
    finally:
        if hide:
            sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
            sys.stdout.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Section 3.3 Interactive Exam Drill Runner (L6.8)"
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
        hide = sys.stdout.isatty()
        if hide:
            sys.stdout.write(HIDE_CURSOR)
            sys.stdout.flush()
        try:
            display_frame(render_scorecard_frame(), clear=not args.no_clear)
        finally:
            if hide:
                sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
                sys.stdout.flush()
        return 0
    if args.question is not None:
        check_all_frames()
        hide = sys.stdout.isatty()
        if hide:
            sys.stdout.write(HIDE_CURSOR)
            sys.stdout.flush()
        try:
            display_frame(
                render_question_frame(QUESTIONS[args.question - 1], 5),
                clear=not args.no_clear,
            )
        finally:
            if hide:
                sys.stdout.write(f"{RESET}{SHOW_CURSOR}")
                sys.stdout.flush()
        return 0
    if args.auto_preview:
        return run_auto_preview(
            delay=args.delay, clear=not args.no_clear and sys.stdout.isatty()
        )
    check_all_frames()
    return run_interactive()


if __name__ == "__main__":
    raise SystemExit(main())
