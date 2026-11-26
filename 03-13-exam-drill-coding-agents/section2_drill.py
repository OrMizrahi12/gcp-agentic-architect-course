#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L3.13:
Google Cloud Certified Professional Agentic Architect — Section 2 (Coding Agents).

Designed for a maximized 22 pt DejaVu Sans Mono terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 25 rows per screen frame (0 scrolling/clipping).
- High-contrast dark palette tuned for 1080p terminals and mobile legibility.

Modes:
  Interactive (default):
      python3 section2_drill.py
      Keys: Enter/Space = next | b = back | 1-5 = Q | s = scorecard | q = quit

  Automated preview + strict layout check:
      python3 section2_drill.py --auto-preview --check-layout
      python3 section2_drill.py --auto-preview --delay 0.05 --check-layout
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

BOX_W = 76          # Total visible width including box borders
INNER_W = BOX_W - 4 # Text width inside "│ " ... " │" (72 chars)
MAX_ROWS = 25       # Fits cleanly in 22 pt terminal on 1920x1080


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
        guide="2.1/2.2",
        trap_tag="TRAP 1: RULES (PROBABILISTIC) VS HOOKS (DETERMINISTIC)",
        title="Customization: Hook vs Skill",
        scenario=(
            "Kestrel uses Antigravity CLI on Dispatch repos. Security needs a "
            "deterministic block stopping rm -rf and edits to billing_policy.json "
            "before tools run, while a 180-line SLA checklist loads only on demand."
        ),
        constraint=(
            "Hard pre-tool block (no bypass) + on-demand progressive skill"
        ),
        options=(
            Option(
                "A",
                "Put the delete ban in an always_on rule + inline SLA checklist.",
                "TRAP 1: Rules are probabilistic (24KB cap), never hard gates.",
            ),
            Option(
                "B",
                ".agents/hooks.json PreToolUse deny hook + .agents/skills/ skill.",
                "",
            ),
            Option(
                "C",
                "Expose the SLA checklist via an eager MCP server + disabledTools.",
                "MCP bridges external tools; eager bloats context, never stops rm.",
            ),
            Option(
                "D",
                "Delegate edits to a subagent (commandExecutionPolicy: sandbox).",
                "Subagents isolate context, yet allow workspace writes w/o a hook.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "PreToolUse hooks block hard; skills load only on demand."
        ),
        doc_ref="antigravity.google/docs/hooks/ & /docs/skills/",
    ),
    DrillQuestion(
        number=2,
        guide="2.1",
        trap_tag="TRAP 2: LOCAL SANDBOX VS CLOUD WORKSTATIONS VS GKE",
        title="Sandbox: 300 Untrusted CI Runs",
        scenario=(
            "Horizon FinTech runs 300 concurrent CI coding agents that test "
            "untrusted external PRs. Jobs need kernel isolation from the host, "
            "default-deny egress, sub-second start, and no interactive IDE."
        ),
        constraint=(
            "300 ephemeral untrusted CI jobs + kernel isolation + deny egress"
        ),
        options=(
            Option(
                "A",
                "Antigravity local sandbox (agy --sandbox) on one shared Linux VM.",
                "TRAP 2: Local namespaces fit 1 laptop, never multi-tenant CI.",
            ),
            Option(
                "B",
                "Cloud Workstations (custom image, home disk, idle suspend).",
                "Cloud Workstations = interactive VPC IDE, not 300 ephemeral pods.",
            ),
            Option(
                "C",
                "GKE Sandbox (gVisor) + Agent Sandbox warm pools & deny policy.",
                "",
            ),
            Option(
                "D",
                "Plain GKE containers (runAsNonRoot) + an always_on safety rule.",
                "Plain containers share host kernel; rules cannot stop escapes.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "gVisor isolates kernels; warm pools & NetworkPolicy scale CI."
        ),
        doc_ref="docs.cloud.google.com/kubernetes-engine/.../agent-sandbox",
    ),
    DrillQuestion(
        number=3,
        guide="2.1",
        trap_tag="TRAP 3: CLAUDE OFFERING & UNPINNED DEFAULTS",
        title="Claude on GCP: VPC-SC & Pinning",
        scenario=(
            "MedGrid connects Claude Code to Google Cloud for regulated clinical "
            "code. Compliance requires Google as sole data processor, VPC-SC, "
            "CMEK, FedRAMP High, and predictable costs with zero retired models."
        ),
        constraint=(
            "Sole Google processor (VPC-SC/CMEK/FedRAMP) + pinned GA 5.5 IDs"
        ),
        options=(
            Option(
                "A",
                "CLAUDE_CODE_USE_VERTEX=1 (aiplatform.user) pinned to 5.5 on us.",
                "",
            ),
            Option(
                "B",
                "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1 (claude.user) + wrkspc.",
                "TRAP 3: Anthropic is processor; lacks sole-Google VPC-SC/FedRAMP.",
            ),
            Option(
                "C",
                "CLAUDE_CODE_USE_VERTEX=1 with all model env vars left unpinned.",
                "Unpinned defaults: Opus 5.5 (2x cost) & EOL Sonnet 4.5 (11/30).",
            ),
            Option(
                "D",
                "CLAUDE_CODE_USE_VERTEX=1 pinning claude-sonnet-5-5 on us-east5.",
                "Single-region us-east5 serves 4.6 & earlier; 5+ needs global/us.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "Agent Platform=VPC-SC/CMEK; pinned 5.5 skips Opus & EOL 4.5."
        ),
        doc_ref="code.claude.com/docs/en/google-vertex-ai & partner-models/claude",
    ),
    DrillQuestion(
        number=4,
        guide="2.1/2.2",
        trap_tag="TRAP 4: DENY > ASK > ALLOW, ENTERPRISE AUTO & COOLDOWN",
        title="Modes, Deny & Skill Registry",
        scenario=(
            "Kestrel runs Antigravity CLI under Gemini Enterprise across 15 repos. "
            "Teams need immutable pinned skill revisions plus CLI rules allowing "
            "git while hard-blocking git push --force across all enterprise seats."
        ),
        constraint=(
            "Shared immutable revisions + Deny > Ask > Allow + Enterprise mode"
        ),
        options=(
            Option(
                "A",
                "Put allow command(git) after deny force-push + --mode=auto.",
                "TRAP 4: auto mode blocked on Enterprise; allow never beats deny.",
            ),
            Option(
                "B",
                "Copy .agents/skills/ to 15 repos + grant only agentspaceAdmin.",
                "Copied files drift w/o revisions; Admin role cannot run tools.",
            ),
            Option(
                "C",
                "Delete/recreate Skill Registry skillId per release + --mode=auto.",
                "Deleted skillId locks 24h (use UpdateSkill); auto blocked here.",
            ),
            Option(
                "D",
                "Skill Registry v1beta1 pinned revisions + deny/allow in default.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Skill Registry pins revisions; Deny > Ask > Allow in default."
        ),
        doc_ref="antigravity.google/docs/permissions/ & .../build/skill-registry",
    ),
    DrillQuestion(
        number=5,
        guide="2.1/2.2",
        trap_tag="TRAP 5: VERIFIED PATCHING & AGENTS CLI MODES",
        title="Refactor, Patch & Agents CLI",
        scenario=(
            "Kestrel's Dispatch service has an O(N^2) slowdown and an f-string "
            "SQL injection flaw. After fixing it with a coding agent, CI must run "
            "Agents CLI to evaluate and deploy the ADK agent without hanging."
        ),
        constraint=(
            "Tests + profile + SQLi PoC + diff AND non-interactive CI CLI"
        ),
        options=(
            Option(
                "A",
                "Use Turbo mode to rewrite directly, then agents-cli deploy -i.",
                "TRAP 5: Turbo skips tests/profile; -i human mode hangs CI runs.",
            ),
            Option(
                "B",
                "Tests, cProfile, SQLi PoC + diff review; agents-cli default/-y.",
                "",
            ),
            Option(
                "C",
                "Replace Antigravity with agents-cli as the refactoring agent.",
                "Agents CLI is a tool for coding agents (7 skills), not an agent.",
            ),
            Option(
                "D",
                "Add an always_on speedup rule and skip diff review via eval -i.",
                "Rules cannot profile or prove PoCs; eval run != code diff review.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Tests/profile/PoC/diff verify code; default/-y runs CI clean."
        ),
        doc_ref="google.github.io/agents-cli/cli/ & .../docs/cli/modes/",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "Rules guide probabilistically -> PreToolUse hooks enforce"),
    ("Trap 2", "Local sandbox != central control -> Workstations vs GKE gVisor"),
    ("Trap 3", "Vertex=VPC-SC/CMEK; pin 5.5 (no Opus 2x or Sonnet 4.5 11/30)"),
    ("Trap 4", "Deny > Ask > Allow; no auto in Enterprise; Skill Reg 24h lock"),
    ("Trap 5", "Test+profile+PoC+diff; Agents CLI augments agents (default/-y)"),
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
        raise ValueError(f"Header too wide ({len(left_part) + len(right_part)}): {title!r} / {right!r}")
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
    lines.append(box_top(f"Q{q.number}/5 · {q.guide} · {q.title.upper()}", stage_labels[stage]))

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
                        box_row(f"{CORAL}X{RESET} {MUTED}{STRIKE}{opt.letter}. {wline}{RESET}")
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
    """Final completed 5 / 5 verified Section 2 scorecard frame."""
    lines: list[str] = []
    lines.append(box_top("SECTION 2 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"))
    lines.append(
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 2 SCENARIOS SOLVED BY ELIMINATION{RESET}",
            bg=BG_OK,
        )
    )
    lines.append(
        box_row(
            f"{WHITE}Verified key: Q1=B · Q2=C · Q3=A · Q4=D · Q5=B (Checked 2026-11-26){RESET}"
        )
    )
    lines.append(box_mid("TWO-AXIS SECTION 2 DECISION RULE"))
    lines.append(
        box_row(
            f"{CYAN}Sandbox: Local (1 laptop) | Workstations (VPC dev) | GKE (ephemeral CI){RESET}"
        )
    )
    lines.append(
        box_row(
            f"{CYAN}Steer: Rules (guide) | Skills (load) | Hooks (block) | MCP (external){RESET}"
        )
    )
    lines.append(box_mid("FIVE NAMED SECTION 2 EXAM TRAPS"))
    for label, summary in FIVE_TRAPS:
        lines.append(box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}"))
    lines.append(box_mid("STUDENT KIT CHEATSHEET"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}section2-elimination-sheet.md{RESET} {MUTED}(matrix + full rubric){RESET}"
        )
    )
    lines.append(box_bottom("Press q to exit | 1-5 to revisit any question"))
    return lines


def check_all_frames() -> tuple[int, int, int]:
    """Validate every screen frame against width <= BOX_W (76) and height <= MAX_ROWS (25)."""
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


def display_frame(lines: Sequence[str], clear: bool = True, center: bool = True) -> None:
    pad_left = ""
    pad_top = ""
    if center and sys.stdout.isatty():
        cols, rows = shutil.get_terminal_size((BOX_W, MAX_ROWS))
        left_n = max(0, (cols - BOX_W) // 2)
        top_n = max(0, (rows - len(lines)) // 2)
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

    sys.stdout.write("\x1b[?25l")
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
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()


def run_auto_preview(delay: float, clear: bool) -> int:
    frames_n, max_w, max_h = check_all_frames()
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
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Section 2 Interactive Exam Drill Runner (L3.13)"
    )
    parser.add_argument(
        "--auto-preview",
        action="store_true",
        help="Render every frame automatically and verify layout.",
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Validate every frame fits <= 76 cols and <= 25 rows and print summary.",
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
