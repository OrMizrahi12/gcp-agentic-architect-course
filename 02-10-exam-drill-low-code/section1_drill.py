#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L2.10:
Google Cloud Certified Professional Agentic Architect — Section 1 (Low-Code Decisions).

Designed for a maximized 22 pt DejaVu Sans Mono terminal at 1920x1080:
- Hard width ceiling: <= 86 visible columns (zero terminal wrapping).
- Hard height ceiling: <= 24 rows per screen frame (zero scrolling/clipping).
- High-contrast dark palette tuned for 1080p terminals and mobile legibility.

Modes:
  Interactive (default):
      python3 section1_drill.py
      Keys: Enter/Space = next step | b = back | 1-5 = jump to question | s = scorecard | q = quit

  Automated preview + layout check:
      python3 section1_drill.py --auto-preview
      python3 section1_drill.py --auto-preview --delay 0.05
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
DIM = "\x1b[2m"
STRIKE = "\x1b[9m"

GREEN = "\x1b[38;2;32;248;108m"      # Superposition accent #20F86C
WHITE = "\x1b[38;2;242;245;243m"     # Primary text
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / doc ref
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint / trap badge
CORAL = "\x1b[38;2;255;107;107m"     # Eliminated distractor reason
MUTED = "\x1b[38;2;130;142;136m"     # Dimmed border / struck option
BG_CARD = "\x1b[48;2;18;24;21m"      # Subtle dark highlight strip
BG_OK = "\x1b[48;2;16;46;28m"        # Verified answer strip

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

BOX_W = 86          # Total visible width including borders
INNER_W = BOX_W - 4 # Text width inside "│ " ... " │"
MAX_ROWS = 24       # Fits cleanly in 26-27 rows at 22 pt on 1080p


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
        guide="1.1",
        trap_tag="TRAP 1: PAGES & ROUTES -> CX STUDIO FLOWS",
        title="Customer Verification & Builder Choice",
        scenario=(
            "Kestrel launches an external phone and web agent for retail shippers. "
            "Claim intake requires strict 3-field ID checks with reprompts on bad "
            "input or silence, open Q&A, minimal code, and no employee licences."
        ),
        constraint=(
            "External phone/web + strict sequential validation & reprompts + minimal code"
        ),
        options=(
            Option(
                "A",
                "Workflow Builder with pages, transition routes, and event handlers.",
                "TRAP 1: Pages/routes/handlers live in CX Studio flows; WB needs seats.",
            ),
            Option(
                "B",
                "CX Agent Studio app + flow-based agent (pages, routes, event handlers).",
                "",
            ),
            Option(
                "C",
                "CX Agent Studio Global Instructions telling the LLM to never skip fields.",
                "Prompts are probabilistic; they cannot enforce strict state/reprompts.",
            ),
            Option(
                "D",
                "Custom Python ADK service on GKE with a hand-coded telephony state machine.",
                "Violates minimal-code constraint; CX Studio handles telephony & flows.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "CX Studio: web/voice per session + encapsulated Dialogflow CX flows."
        ),
        doc_ref="docs.cloud.google.com/gemini-enterprise-cx/cx-agent-studio/flow",
    ),
    DrillQuestion(
        number=2,
        guide="1.1 / 1.2",
        trap_tag="TRAP 2: UPLOADED KNOWLEDGE VS DATA STORE",
        title="Large Contract Library & Regional ACLs",
        scenario=(
            "An internal Workflow Builder chat agent serves 400 warehouse supervisors "
            "across 1,400 carrier contracts in Cloud Storage (~6M tokens), updated "
            "weekly. Supervisors must only see contracts for their assigned region."
        ),
        constraint=(
            "1,400 files (~6M tokens) + weekly updates + enforced per-region user ACLs"
        ),
        options=(
            Option(
                "A",
                "Upload all 1,400 PDFs to Workflow Builder Knowledge; filter by prompt.",
                "TRAP 2: Knowledge caps at 100 files / 800K tokens & has no doc ACLs.",
            ),
            Option(
                "B",
                "Split files across 20 nested Workflow Builder sub-agents 3 levels deep.",
                "WB caps sub-agent depth at 1 (sequential only); uploads lack ACL sync.",
            ),
            Option(
                "C",
                "Ingest into an ACL-enabled Agent Search data store (acl_info) for GE.",
                "",
            ),
            Option(
                "D",
                "Paste contract summaries into CX Agent Studio Global Instructions.",
                "Wrong product & size: Global Instructions are short rules sent each turn.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Agent Search RAG scales past 800K tokens with sync + acl_info ACLs."
        ),
        doc_ref="docs.cloud.google.com/gemini/enterprise/docs/identity",
    ),
    DrillQuestion(
        number=3,
        guide="1.1",
        trap_tag="TRAP 3: SEARCH VS ADD/UPDATE ACTIONS",
        title="Scheduled Jira Escalation Failures",
        scenario=(
            "A scheduled Workflow Builder job updates overdue Jira freight claims. "
            "You enabled Add Or Update Data but disabled Search For Data for least "
            "privilege; test runs now fail with ENTITY_NOT_FOUND."
        ),
        constraint=(
            "Connector write fails ENTITY_NOT_FOUND + scheduled writes affecting others"
        ),
        options=(
            Option(
                "A",
                "Enable supporting Search For Data actions + plan human review for writes.",
                "",
            ),
            Option(
                "B",
                "Toggle only update_issue inside Add Or Update Data for unattended runs.",
                "TRAP 3: Add Or Update Data is all-or-nothing & still needs lookup + review.",
            ),
            Option(
                "C",
                "Switch to a manual @ chat trigger and turn off approval to skip lookup.",
                "Manual trigger fixes neither missing lookup nor write-review governance.",
            ),
            Option(
                "D",
                "Upload custom ADK Python code to the agent's Knowledge tab to call Jira.",
                "Knowledge tab stores static reference files only, never executable code.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "Writes need granular Search actions enabled & pause for human review."
        ),
        doc_ref="docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/workflows",
    ),
    DrillQuestion(
        number=4,
        guide="1.2",
        trap_tag="TRAP 4: LICENCES PER PROJECT & LOCATION",
        title="Multi-Region EU App Access Denied",
        scenario=(
            "Fifty analysts hold Gemini Enterprise Plus licences for an app in the "
            "global location of project kestrel-ops. After adding a second app in "
            "the eu multi-region of kestrel-ops, those 50 analysts are denied access."
        ),
        constraint=(
            "Same project + second location (global vs eu) + licensed users denied sign-in"
        ),
        options=(
            Option(
                "A",
                "Switch global seats to Pay-as-you-go so one licence roams across regions.",
                "No edition roams across locations; licences are always location-scoped.",
            ),
            Option(
                "B",
                "Switch IdP from Google Identity to Workforce Identity Federation.",
                "Changing IdP never replicates licences (and wipes users' chat history!).",
            ),
            Option(
                "C",
                "Grant the 50 analysts roles/discoveryengine.agentspaceAdmin on kestrel-ops.",
                "IAM admin roles control management; sign-in still requires a user licence.",
            ),
            Option(
                "D",
                "Procure/distribute licences for kestrel-ops in eu and assign them to users.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Licences scope per project + location (Procure -> Distribute -> Assign)."
        ),
        doc_ref="docs.cloud.google.com/gemini/enterprise/docs/licenses",
    ),
    DrillQuestion(
        number=5,
        guide="1.2",
        trap_tag="TRAP 5: FEDERATED VS INGESTED + LAYOUT PARSER",
        title="Live Jira Permissions & Scanned Customs PDFs",
        scenario=(
            "Ground a GE app in two sources: (1) live Jira Cloud tickets with hourly "
            "ACL changes and zero indexed copies in GCP, and (2) scanned Cloud Storage "
            "customs PDFs with dense tariff tables and stamped freight diagrams."
        ),
        constraint=(
            "Zero GCP copy + live Jira ACLs AND scanned PDFs with tables + diagrams"
        ),
        options=(
            Option(
                "A",
                "Jira ingestion connector + default digital parser on customs PDFs.",
                "TRAP 5: Ingestion copies Jira into GCP; digital parser fails scans/tables.",
            ),
            Option(
                "B",
                "Jira federated connector + Agent Search Layout Parser (table/image annot).",
                "",
            ),
            Option(
                "C",
                "Federated connectors for both Jira and Cloud Storage + OCR parser for PDFs.",
                "GCS is ingested, not federated; OCR extracts raw text, not annotations.",
            ),
            Option(
                "D",
                "Upload customs PDFs to WB Knowledge + block 3rd-party connectors via policy.",
                "Blocking allowedDataSources breaks Jira; Knowledge lacks Layout Parser.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Federated queries Jira live; Layout Parser annotates tables & images."
        ),
        doc_ref="docs.cloud.google.com/generative-ai-app-builder/docs/parse-chunk-documents",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "Pages, transition routes & handlers -> CX Studio flows, never WB"),
    ("Trap 2", "WB Knowledge caps at 100 files / 800K tokens -> Agent Search + ACLs"),
    ("Trap 3", "Add Or Update Data is all-or-nothing -> enable Search + human review"),
    ("Trap 4", "GE licences scope per project & location -> Procure/Distribute/Assign"),
    ("Trap 5", "Federated queries live 3rd party -> Layout Parser annotates PDFs"),
)


def visible_len(s: str) -> int:
    return len(ANSI_RE.sub("", s))


def pad_line(content: str, width: int = INNER_W) -> str:
    vlen = visible_len(content)
    if vlen > width:
        raise ValueError(f"Line overflows width {width} (got {vlen}): {ANSI_RE.sub('', content)!r}")
    return content + " " * (width - vlen)


def box_top(title: str, right: str = "") -> str:
    left_part = f"─ {title} "
    right_part = f" {right} ─" if right else ""
    fill = BOX_W - 2 - len(left_part) - len(right_part)
    if fill < 1:
        raise ValueError(f"Header too wide: {title!r} / {right!r}")
    return (
        f"{MUTED}┌{left_part}{'─' * fill}{right_part}┐{RESET}"
    )


def box_mid(label: str = "") -> str:
    if not label:
        return f"{MUTED}├{'─' * (BOX_W - 2)}┤{RESET}"
    part = f"─ {label} "
    fill = BOX_W - 2 - len(part)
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
    return f"{MUTED}└{'─' * (fill // 2)}{part}{'─' * (fill - fill // 2)}┘{RESET}"


def wrap_plain(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)


def render_question_frame(q: DrillQuestion, stage: int) -> list[str]:
    """Render one screen frame for question `q` at `stage`:
    stage 0: Scenario + Options A-D (prediction prompt ready)
    stage 1: + Deciding constraint highlighted
    stage 2: + 1st distractor eliminated
    stage 3: + 2nd distractor eliminated
    stage 4: + 3rd distractor eliminated
    stage 5: + Verified answer + trap badge + official doc ref
    """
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
    lines.append(box_top(f"Q{q.number}/5 · GUIDE {q.guide} · {q.title.upper()}", stage_labels[stage]))

    for sline in wrap_plain(q.scenario, INNER_W):
        lines.append(box_row(f"{WHITE}{sline}{RESET}"))

    if stage >= 1:
        lines.append(box_mid("DECIDING CONSTRAINT"))
        for cline in wrap_plain(f">> {q.constraint}", INNER_W):
            lines.append(box_row(f"{BOLD}{AMBER}{cline}{RESET}", bg=BG_CARD))
    else:
        lines.append(box_mid("OPTIONS (PREDICT BEFORE ELIMINATION)"))

    if stage >= 1:
        lines.append(box_mid("OPTIONS"))

    for opt in q.options:
        is_elim = opt.letter in eliminated
        is_ans = revealed and opt.letter == q.correct
        if is_elim:
            wrapped = wrap_plain(opt.text, INNER_W - 5)
            for idx, wline in enumerate(wrapped):
                if idx == 0:
                    lines.append(box_row(f"{CORAL}X{RESET} {MUTED}{STRIKE}{opt.letter}. {wline}{RESET}"))
                else:
                    lines.append(box_row(f"     {MUTED}{STRIKE}{wline}{RESET}"))
            rline = opt.elim_reason
            if len(rline) > INNER_W - 6:
                rline = rline[: INNER_W - 9] + "..."
            lines.append(box_row(f"   {CORAL}-> {rline}{RESET}"))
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
        lines.append(box_row(f"{BOLD}{GREEN}ANSWER {q.correct}:{RESET} {WHITE}{q.correct_why}{RESET}"))
        lines.append(box_row(f"{CYAN}DOC:{RESET} {MUTED}{q.doc_ref}{RESET}"))

    hint = "Enter/Space: next | b: back | 1-5: Q | s: scorecard | q: quit"
    lines.append(box_bottom(hint))
    return lines


def render_scorecard_frame() -> list[str]:
    """Final completed scorecard frame."""
    lines: list[str] = []
    lines.append(box_top("SECTION 1 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"))
    lines.append(
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SCENARIOS SOLVED BY ELIMINATION{RESET}",
            bg=BG_OK,
        )
    )
    lines.append(box_row(f"{WHITE}Verified answer key: Q1=B · Q2=C · Q3=A · Q4=D · Q5=B  (Docs checked 2026-11-25){RESET}"))
    lines.append(box_mid("DECISION RULE"))
    lines.append(box_row(f"{CYAN}Internal -> Workflow Builder | External / flows -> CX Studio | Custom -> ADK{RESET}"))
    lines.append(box_mid("FIVE NAMED SECTION 1 EXAM TRAPS"))
    for label, summary in FIVE_TRAPS:
        lines.append(box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}"))
    lines.append(box_mid("STUDENT KIT STUDY CARD"))
    lines.append(box_row(f"{GREEN}Saved:{RESET} {WHITE}section1-drill-key.md{RESET} {MUTED}(full rubric + official doc URLs){RESET}"))
    lines.append(box_bottom("Press q to exit | 1-5 to revisit any question"))
    return lines


def check_all_frames() -> tuple[int, int, int]:
    """Validate every screen frame against width <= BOX_W and height <= MAX_ROWS."""
    frames: list[tuple[str, list[str]]] = []
    for q in QUESTIONS:
        for st in range(6):
            frames.append((f"Q{q.number}:stage{st}", render_question_frame(q, st)))
    frames.append(("SCORECARD", render_scorecard_frame()))

    max_w = 0
    max_h = 0
    for name, flines in frames:
        if len(flines) > MAX_ROWS:
            raise AssertionError(f"Frame {name} has {len(flines)} rows (max {MAX_ROWS})")
        max_h = max(max_h, len(flines))
        for i, ln in enumerate(flines, 1):
            w = visible_len(ln)
            if w > BOX_W:
                raise AssertionError(f"Frame {name} line {i} has width {w} (max {BOX_W})")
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
        f"\nLAYOUT CHECK PASS: {frames_n} frames | max_width={max_w}/{BOX_W} cols | max_height={max_h}/{MAX_ROWS} rows (0 wraps, 0 overflows)\n"
    )
    sys.stdout.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Section 1 Interactive Exam Drill Runner (L2.10)")
    parser.add_argument("--auto-preview", action="store_true", help="Render every frame automatically and verify layout.")
    parser.add_argument("--delay", type=float, default=0.0, help="Seconds between frames in --auto-preview.")
    parser.add_argument("--no-clear", action="store_true", help="Do not emit screen-clear ANSI escape in --auto-preview.")
    parser.add_argument("--question", type=int, choices=(1, 2, 3, 4, 5), help="Print final verified frame of one question.")
    parser.add_argument("--scorecard", action="store_true", help="Print scorecard frame and exit.")
    args = parser.parse_args()

    if args.scorecard:
        check_all_frames()
        display_frame(render_scorecard_frame(), clear=not args.no_clear)
        return 0
    if args.question is not None:
        check_all_frames()
        display_frame(render_question_frame(QUESTIONS[args.question - 1], 5), clear=not args.no_clear)
        return 0
    if args.auto_preview:
        return run_auto_preview(delay=args.delay, clear=not args.no_clear and sys.stdout.isatty())
    check_all_frames()
    return run_interactive()


if __name__ == "__main__":
    raise SystemExit(main())
