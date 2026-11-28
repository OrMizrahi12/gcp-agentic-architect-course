#!/usr/bin/env python3
"""1080p terminal slide presentation player for Extra Simulation 2 (LX.3).

Google Cloud Certified Professional Agentic Architect — Complete Exam Prep
60 original exam-grade scenarios across 4 parts (15 questions per part),
weighted strictly to the official Exam Guide (Sections 1-5: 8, 10, 20, 13, 9),
100% distinct from Extra Simulation 1 (LX.2) and all course drills.

Design guarantees (tuned for maximized 22 pt monospace terminal at 1920x1080):
- Hard width ceiling:  <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per frame (0 clipping across all 188 frames).
- Fixed vertical card anchor (ANCHOR_ROWS=23) so cards never jump vertically.
- Full-width edge-to-edge 24-bit Matrix ANSI background strips on dark #101418.
- Unique reveal badges (`ANSWER: X`, `Review: L#.#`, `SEC N (N.N)`) for clean
  non-occluded highlight band targeting.
- Crisp live non-blocking `05s -> 00s` countdown timer (0.90 s/tick -> 4.50 s
  to TIME'S UP 00s, fitting cleanly inside a 5.10 s capture timer slide).
- Zero external dependencies (Python 3 standard library only).
- Terminal cursor hidden (\\x1b[?25l) on entry and restored (\\x1b[0m\\x1b[?25h)
  inside try/finally in every display mode.

Usage:
    python3 work/sim2_presenter.py --check-layout
    python3 work/sim2_presenter.py --part 1
    python3 work/sim2_presenter.py --part 2 --phase intro --no-clear
    python3 work/sim2_presenter.py --question Q01 --phase stem --no-clear
    python3 work/sim2_presenter.py --question Q01 --phase timer --timer-secs 5
    python3 work/sim2_presenter.py --question Q01 --phase reveal --no-clear
    python3 work/sim2_presenter.py --part 1 --auto-preview --delay 0.5
"""

from __future__ import annotations

import argparse
import json
import re
import select
import shutil
import sys
import termios
import textwrap
import time
import tty
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

# 24-bit Matrix ANSI palette tuned for dark #101418 terminal
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
STRIKE = "\x1b[9m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

GREEN = "\x1b[38;2;32;248;108m"      # Matrix green accent #20F86C
WHITE = "\x1b[38;2;242;245;243m"     # Primary crisp white text
CYAN = "\x1b[38;2;92;200;255m"       # Structural accent / option labels
AMBER = "\x1b[38;2;245;183;73m"      # Deciding constraint / countdown bar
CORAL = "\x1b[38;2;255;107;107m"     # Eliminated option badge
MUTED = "\x1b[38;2;130;142;136m"     # Dimmed border / doc reference

# Full-width edge-to-edge background strips (span all 74 inner columns)
BG_HDR = "\x1b[48;2;20;36;28m"       # Header emerald-slate strip
BG_CARD = "\x1b[48;2;24;34;30m"      # Subtle dark emerald-slate section strip
BG_OK = "\x1b[48;2;16;52;32m"        # Verified green answer strip
BG_WARN = "\x1b[48;2;46;34;16m"      # Amber caution / countdown timer strip
BG_ERR = "\x1b[48;2;52;22;24m"       # Crimson eliminated-option banner strip

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

BOX_W = 76                   # Total visible width including box borders
INNER_W = BOX_W - 4          # Text width inside "| " ... " |" (72 chars)
MAX_ROWS = 24                # Hard height ceiling for 22 pt on 1920x1080
ANCHOR_ROWS = 23             # Fixed vertical card anchor (= max height) so cards never jump
DEFAULT_COUNTDOWN_SECS = 5   # Live visual countdown start (05s -> 00s)
DEFAULT_TICK_SECS = 0.90     # 5 x 0.90s = 4.50s to 00s -> 0.60s crisp TIME'S UP in 5.10s slide

WORK_DIR = Path(__file__).resolve().parent
DATA_PATH = WORK_DIR / "sim2_questions.json"

SEC_LABELS: dict[int, str] = {
    1: "Sec 1 Low-Code",
    2: "Sec 2 Coding Agents",
    3: "Sec 3 Custom & Orch",
    4: "Sec 4 Eval & Ops",
    5: "Sec 5 Security & Gov",
}


def load_bank(path: Path = DATA_PATH) -> dict[str, Any]:
    """Load canonical 60-question Extra Simulation 2 dataset."""
    return json.loads(path.read_text(encoding="utf-8"))


def visible_len(text: str) -> int:
    """Return visible column count after stripping ANSI escape codes."""
    return len(ANSI_RE.sub("", text))


def box_top(left: str, right: str = "") -> str:
    """Render top border line of exact width BOX_W."""
    if right:
        title = f" {left} "
        badge = f" {right} "
        fill = BOX_W - 2 - len(title) - len(badge) - 2
        if fill < 1:
            raise ValueError(f"Header too wide: {left!r} / {right!r}")
        return (
            f"{MUTED}+-{RESET}{BOLD}{GREEN}{title}{RESET}"
            f"{MUTED}{'-' * fill}{RESET}{BOLD}{CYAN}{badge}{RESET}"
            f"{MUTED}-+{RESET}"
        )
    title = f" {left} "
    fill = BOX_W - 2 - len(title) - 1
    if fill < 1:
        raise ValueError(f"Header too wide: {left!r}")
    return f"{MUTED}+-{RESET}{BOLD}{GREEN}{title}{RESET}{MUTED}{'-' * fill}+{RESET}"


def box_mid(label: str = "") -> str:
    """Render middle divider line of exact width BOX_W."""
    if not label:
        return f"{MUTED}+{'-' * (BOX_W - 2)}+{RESET}"
    tag = f" {label} "
    fill = BOX_W - 2 - len(tag) - 2
    if fill < 1:
        raise ValueError(f"Divider label too wide: {label!r}")
    return f"{MUTED}+--{RESET}{BOLD}{AMBER}{tag}{RESET}{MUTED}{'-' * fill}+{RESET}"


def box_bottom(hint: str = "") -> str:
    """Render bottom border line of exact width BOX_W."""
    if not hint:
        return f"{MUTED}+{'-' * (BOX_W - 2)}+{RESET}"
    tag = f" {hint} "
    fill = BOX_W - 2 - len(tag) - 1
    if fill < 1:
        raise ValueError(f"Footer hint too wide: {hint!r}")
    return f"{MUTED}+-{tag}{'-' * fill}+{RESET}"


def box_row(content: str = "", bg: str = "") -> str:
    """Render one padded interior row strictly within BOX_W columns."""
    vlen = visible_len(content)
    if vlen > INNER_W:
        raise ValueError(
            f"Row exceeds {INNER_W} cols ({vlen}): {ANSI_RE.sub('', content)!r}"
        )
    pad = " " * (INNER_W - vlen)
    if bg:
        styled = content.replace(RESET, f"{RESET}{bg}")
        return f"{MUTED}|{RESET}{bg} {styled}{pad} {RESET}{MUTED}|{RESET}"
    return f"{MUTED}| {RESET}{content}{pad}{MUTED} |{RESET}"


def wrap_plain(
    text: str, width: int = INNER_W, break_long_words: bool = True
) -> list[str]:
    """Deterministically wrap plain text to width without overflow."""
    wrapped = textwrap.wrap(
        text,
        width=width,
        break_long_words=break_long_words,
        break_on_hyphens=False,
    )
    return wrapped or [""]


def normalize_question_id(raw: str) -> str:
    """Accept Q01, q1, SIM2-Q01, or 1 and return canonical SIM2-Q01."""
    cleaned = raw.strip().upper()
    m = re.fullmatch(r"(?:SIM2-)?Q?0*([1-9]|[1-5][0-9]|60)", cleaned)
    if not m:
        raise ValueError(
            f"Invalid question specifier {raw!r}. Use Q01..Q60 or SIM2-Q01..SIM2-Q60."
        )
    return f"SIM2-Q{int(m.group(1)):02d}"


def get_question(bank: dict[str, Any], q_spec: str) -> dict[str, Any]:
    """Find a single question record by specifier."""
    qid = normalize_question_id(q_spec)
    for q in bank["questions"]:
        if q["id"] == qid:
            return q
    raise ValueError(f"Question {qid} not found in {DATA_PATH}")


def render_part_intro(bank: dict[str, Any], part: int) -> list[str]:
    """Render intro slide for Part 1..4."""
    part_qs = [q for q in bank["questions"] if q["part"] == part]
    if not part_qs:
        raise ValueError(f"Invalid part {part}; expected 1..4.")
    sec_counts = Counter(q["exam_section"] for q in part_qs)
    n_single = sum(1 for q in part_qs if q["type"] == "single")
    n_multi = sum(1 for q in part_qs if q["type"] == "multi2")
    start_id, end_id = part_qs[0]["id"], part_qs[-1]["id"]

    lines = [
        box_top(f"EXTRA · EXAM SIMULATION 2 · PART {part} OF 4", f"{start_id} - {end_id}"),
        box_row(
            f"{BOLD}{GREEN}GOOGLE CLOUD CERTIFIED PROFESSIONAL AGENTIC ARCHITECT{RESET}",
            bg=BG_HDR,
        ),
        box_row(
            f"{WHITE}Full-Length Exam Simulation 2 · Interleaved 15-Question Sprint{RESET}"
        ),
        box_row(
            f"{CYAN}Format:{RESET} {WHITE}{n_single} Single-Select (A-D) + "
            f"{n_multi} Choose TWO (A-E)  |  Pace: 30 min{RESET}",
            bg=BG_CARD,
        ),
        box_mid(f"PART {part} EXAM GUIDE SECTION MIX (INTERLEAVED)"),
    ]
    for sec in range(1, 6):
        cnt = sec_counts[sec]
        bar = "#" * (cnt * 3) + "-" * ((5 - cnt) * 3)
        lines.append(
            box_row(
                f"{BOLD}{CYAN}{SEC_LABELS[sec]:<21}{RESET} "
                f"{GREEN}[{bar}]{RESET}  {WHITE}{cnt:>2} questions{RESET}"
            )
        )
    lines.extend([
        box_mid("HOW EACH QUESTION WORKS"),
        box_row(
            f"{BOLD}{AMBER}1. STEM:{RESET}   {WHITE}Read the scenario and isolate the deciding constraint.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}2. TIMER:{RESET}  {WHITE}Pause and mark your sheet before the answer reveals.{RESET}"
        ),
        box_row(
            f"{BOLD}{AMBER}3. REVEAL:{RESET} {WHITE}See why right wins, why every other fails, & lesson.{RESET}"
        ),
        box_mid("PLATFORM VERIFICATION"),
        box_row(
            f"{BOLD}{GREEN}Verified:{RESET} {WHITE}{bank['verified_date']} against official Google Cloud, ADK, MCP, A2A docs{RESET}",
            bg=BG_OK,
        ),
        box_row(
            f"{MUTED}100% original scenarios · Zero overlap with Sim 1 or drills{RESET}"
        ),
        box_bottom(f"Enter: Start {start_id} | 1-4: Switch Part | q: Quit"),
    ])
    return lines


def render_part_summary(bank: dict[str, Any], part: int) -> list[str]:
    """Render compact 15-question answer summary grid for Part 1..4."""
    part_qs = [q for q in bank["questions"] if q["part"] == part]
    if not part_qs:
        raise ValueError(f"Invalid part {part}; expected 1..4.")
    start_id, end_id = part_qs[0]["id"], part_qs[-1]["id"]
    sec_counts = Counter(q["exam_section"] for q in part_qs)

    lines = [
        box_top(f"EXTRA · EXAM SIM 2 · PART {part} SCORECARD", f"{start_id} - {end_id}"),
        box_row(
            f"{BOLD}{GREEN}PART {part} COMPLETE: 15 / 15 SCENARIOS VERIFIED ({bank['verified_date']}){RESET}",
            bg=BG_OK,
        ),
        box_mid("QUICK ANSWER KEY & LESSON TO REVIEW"),
    ]

    # Display 15 questions in two clean side-by-side columns (8 rows)
    left_col = part_qs[:8]
    right_col = part_qs[8:]
    for i in range(8):
        lq = left_col[i]
        lans = ",".join(lq["correct"])
        ltxt = f"{lq['id'][5:]} S{lq['exam_section']} [{lans:<3}] -> {lq['lesson_to_review']:<5}"
        lvis = (
            f"{CYAN}{lq['id'][5:]}{RESET} {MUTED}S{lq['exam_section']}{RESET} "
            f"{BOLD}{GREEN}[{lans:<3}]{RESET} {WHITE}-> {lq['lesson_to_review']:<5}{RESET}"
        )
        if i < len(right_col):
            rq = right_col[i]
            rans = ",".join(rq["correct"])
            rvis = (
                f"{CYAN}{rq['id'][5:]}{RESET} {MUTED}S{rq['exam_section']}{RESET} "
                f"{BOLD}{GREEN}[{rans:<3}]{RESET} {WHITE}-> {rq['lesson_to_review']:<5}{RESET}"
            )
            sep = f"  {MUTED}|{RESET}  "
            # pad left cell to 33 visible chars
            lpad = " " * (33 - len(ltxt))
            lines.append(box_row(f"{lvis}{lpad}{sep}{rvis}"))
        else:
            lines.append(box_row(lvis))

    sec_line = "  ".join(f"S{s}:{sec_counts[s]}" for s in range(1, 6))
    lines.extend([
        box_mid("SECTION TALLY & LEARNER MATERIALS"),
        box_row(
            f"{BOLD}{AMBER}Part {part} Mix:{RESET} {WHITE}{sec_line}   (Compare vs Sim 1 · >=12/15){RESET}",
            bg=BG_CARD,
        ),
        box_row(
            f"{CYAN}Full Key:{RESET}   {WHITE}work/sim2-answer-key.md{RESET}  {MUTED}|  CSV: work/sim2-course-quiz.csv{RESET}"
        ),
        box_bottom("Enter: Next Part | b: Back | 1-4: Part | q: Quit"),
    ])
    return lines


def render_question_frame(
    q: dict[str, Any],
    phase: str,
    timer_secs: int = DEFAULT_COUNTDOWN_SECS,
    timer_max: int | None = None,
) -> list[str]:
    """Render one deterministic question frame: stem, timer, or reveal."""
    phase_clean = phase.strip().lower()
    if phase_clean not in ("stem", "timer", "reveal"):
        raise ValueError(f"Unsupported phase {phase!r}; expected stem, timer, or reveal.")

    q_num = int(q["id"].split("Q")[1])
    part_idx = ((q_num - 1) % 15) + 1
    is_multi = q["type"] == "multi2"
    fmt_badge = "CHOOSE TWO" if is_multi else "SINGLE"

    if phase_clean in ("stem", "timer"):
        lines: list[str] = [
            box_top(
                f"EXTRA · SIM 2 · P{q['part']} · {q['id']}/60",
                f"SEC {q['exam_section']} ({q['guide_bullet']}) · {fmt_badge}",
            ),
            box_row(
                f"{BOLD}{CYAN}{q['company'].upper()}{RESET}  "
                f"{MUTED}|  Part {q['part']} ({part_idx:02d}/15)  |  "
                f"{'Select TWO options' if is_multi else 'Select ONE option'}{RESET}",
                bg=BG_HDR,
            ),
        ]
        for sline in wrap_plain(q["stem"], INNER_W):
            lines.append(box_row(f"{WHITE}{sline}{RESET}"))

        opt_banner = "OPTIONS — CHOOSE TWO (A-E)" if is_multi else "OPTIONS — CHOOSE ONE (A-D)"
        lines.append(box_mid(opt_banner))

        for letter, opt_text in q["options"].items():
            wrapped = wrap_plain(opt_text, INNER_W - 3)
            for idx, oline in enumerate(wrapped):
                if idx == 0:
                    lines.append(
                        box_row(f"{BOLD}{CYAN}{letter}.{RESET} {WHITE}{oline}{RESET}")
                    )
                else:
                    lines.append(box_row(f"   {WHITE}{oline}{RESET}"))

        if phase_clean == "stem":
            lines.append(
                box_row(
                    f"{BOLD}{GREEN}STEP 1:{RESET} {WHITE}Find the deciding constraint, then eliminate wrong options.{RESET}",
                    bg=BG_CARD,
                )
            )
            lines.append(
                box_bottom("Enter: Timer | b: Back | 1-4: Part | q: Quit · Verified 2026-11-26")
            )
        else:
            cap = timer_max if timer_max is not None else (5 if timer_secs <= 5 else 15)
            cap = max(1, cap)
            clamped = max(0, min(cap, timer_secs))
            filled = round((clamped / float(cap)) * 16)
            bar = "#" * filled + "-" * (16 - filled)
            if clamped > 0:
                status_text = (
                    f"{BOLD}{AMBER}DECIDE NOW [{bar}] {clamped:02d}s{RESET}  "
                    f"{WHITE}Mark your {'two letters' if is_multi else 'letter'} before reveal{RESET}"
                )
            else:
                status_text = (
                    f"{BOLD}{GREEN}TIME'S UP  [{bar}] 00s{RESET}  "
                    f"{WHITE}Lock your {'two letters' if is_multi else 'letter'} — reveal next{RESET}"
                )
            lines.append(box_row(status_text, bg=BG_WARN))
            lines.append(
                box_bottom("Enter: Reveal Answer | b: Stem | q: Quit · Extra Simulation 2")
            )
        return lines

    # Reveal phase — keep ANSWER: X and Review: L#.# unique on row 1 (no duplicate tokens on row 0)
    ans_str = " & ".join(q["correct"])
    lines = [
        box_top(
            f"{q['id']}/60 · VERIFIED KEY · PART {q['part']}",
            f"SEC {q['exam_section']} ({q['guide_bullet']}) · {fmt_badge}",
        ),
        box_row(
            f"{BOLD}{GREEN}ANSWER: {ans_str}{RESET}   "
            f"{WHITE}|  Review: {BOLD}{CYAN}{q['lesson_to_review']}{RESET}   "
            f"{MUTED}|  {q['company']} ({q['verified_date']}){RESET}",
            bg=BG_OK,
        ),
    ]

    # Deciding constraint
    c_lines = wrap_plain(f"CONSTRAINT: {q['deciding_constraint']}", INNER_W)
    for idx, cline in enumerate(c_lines):
        if idx == 0:
            rest = cline[len("CONSTRAINT:"):]
            lines.append(
                box_row(
                    f"{BOLD}{AMBER}CONSTRAINT:{RESET}{WHITE}{rest}{RESET}",
                    bg=BG_CARD,
                )
            )
        else:
            lines.append(box_row(f"{WHITE}{cline}{RESET}", bg=BG_CARD))

    # Why correct
    w_lines = wrap_plain(f"WHY RIGHT: {q['why_correct']}", INNER_W)
    for idx, wline in enumerate(w_lines):
        if idx == 0:
            rest = wline[len("WHY RIGHT:"):]
            lines.append(box_row(f"{BOLD}{GREEN}WHY RIGHT:{RESET}{WHITE}{rest}{RESET}"))
        else:
            lines.append(box_row(f"{WHITE}{wline}{RESET}"))

    lines.append(
        box_row(
            f"{BOLD}{CORAL}WHY EACH OTHER OPTION IS WRONG{RESET}",
            bg=BG_ERR,
        )
    )

    for letter in sorted(q["why_wrong"].keys()):
        reason = q["why_wrong"][letter]
        prefix = f"{letter} ->"
        r_lines = wrap_plain(f"{prefix} {reason}", INNER_W)
        for idx, rline in enumerate(r_lines):
            if idx == 0:
                rest = rline[len(prefix):]
                lines.append(
                    box_row(f"{BOLD}{CORAL}{prefix}{RESET}{WHITE}{rest}{RESET}")
                )
            else:
                lines.append(box_row(f"{WHITE}{rline}{RESET}"))

    doc_clean = q["official_doc_url"].replace("https://", "")
    d_lines = wrap_plain(f"DOC: {doc_clean}", INNER_W, break_long_words=True)
    for idx, dline in enumerate(d_lines):
        if idx == 0:
            rest = dline[len("DOC:"):]
            lines.append(box_row(f"{CYAN}DOC:{RESET}{MUTED}{rest}{RESET}"))
        else:
            lines.append(box_row(f"{MUTED}{dline}{RESET}"))

    lines.append(
        box_bottom("Enter: Next Question | b: Timer | 1-4: Part | q: Quit")
    )
    return lines


def check_all_frames(bank: dict[str, Any] | None = None) -> tuple[int, int, int, int]:
    """Validate all 180 question frames + 8 part frames fit strictly <= 76x24
    and verify unique reveal badges (`ANSWER: X`, `Review: L#.#`) + 00s timer frames.
    """
    data = bank or load_bank()
    max_w = 0
    max_h = 0
    q_frames = 0
    total_frames = 0

    def _validate(label: str, flines: list[str]) -> None:
        nonlocal max_w, max_h, total_frames
        total_frames += 1
        if len(flines) > MAX_ROWS:
            raise AssertionError(
                f"Frame {label} has {len(flines)} rows (max {MAX_ROWS})"
            )
        max_h = max(max_h, len(flines))
        for idx, ln in enumerate(flines, 1):
            w = visible_len(ln)
            if w > BOX_W:
                raise AssertionError(
                    f"Frame {label} line {idx} width {w} > {BOX_W}: "
                    f"{ANSI_RE.sub('', ln)!r}"
                )
            max_w = max(max_w, w)

    for part in range(1, 5):
        _validate(f"part{part}_intro", render_part_intro(data, part))
        _validate(f"part{part}_summary", render_part_summary(data, part))

    for q in data["questions"]:
        for phase in ("stem", "timer", "reveal"):
            flines = render_question_frame(q, phase)
            _validate(f"{q['id']}_{phase}", flines)
            q_frames += 1
            if phase == "reveal":
                plain = "\n".join(ANSI_RE.sub("", ln) for ln in flines)
                ans_badge = f"ANSWER: {' & '.join(q['correct'])}"
                rev_badge = f"Review: {q['lesson_to_review']}"
                if plain.count(ans_badge) != 1:
                    raise AssertionError(
                        f"Reveal badge {ans_badge!r} not unique on {q['id']} "
                        f"(count={plain.count(ans_badge)})"
                    )
                if plain.count(rev_badge) != 1:
                    raise AssertionError(
                        f"Review badge {rev_badge!r} not unique on {q['id']} "
                        f"(count={plain.count(rev_badge)})"
                    )
                if plain.count(q["lesson_to_review"]) != 1:
                    raise AssertionError(
                        f"Lesson token {q['lesson_to_review']!r} duplicated on {q['id']} "
                        f"(count={plain.count(q['lesson_to_review'])})"
                    )
        # Also verify the 00s timer-expiry state stays strictly <= 76x24
        t0_lines = render_question_frame(q, "timer", timer_secs=0, timer_max=5)
        if len(t0_lines) > MAX_ROWS:
            raise AssertionError(f"Frame {q['id']}_timer_00s has {len(t0_lines)} rows")
        for idx, ln in enumerate(t0_lines, 1):
            w = visible_len(ln)
            if w > BOX_W:
                raise AssertionError(
                    f"Frame {q['id']}_timer_00s line {idx} width {w} > {BOX_W}"
                )
            max_w = max(max_w, w)
        max_h = max(max_h, len(t0_lines))

    return q_frames, total_frames, max_w, max_h


def display_frame(
    lines: Sequence[str],
    clear: bool = True,
    center: bool = True,
    anchor_rows: int = ANCHOR_ROWS,
) -> None:
    """Write a rendered frame to stdout, anchored vertically when attached to a TTY."""
    is_tty = sys.stdout.isatty()
    pad_left = ""
    top_n = 0
    if center and is_tty:
        cols, rows = shutil.get_terminal_size((BOX_W, MAX_ROWS))
        left_n = max(0, (cols - BOX_W) // 2)
        anchor_h = max(anchor_rows, len(lines))
        top_n = max(0, (rows - anchor_h) // 2)
        pad_left = " " * left_n
    if clear and is_tty:
        # Atomic flicker-free full-screen repaint (erase-to-EOL per row + erase-below)
        top_pad = "\x1b[K\n" * top_n
        body = "\n".join(pad_left + ln + "\x1b[K" for ln in lines)
        sys.stdout.write("\x1b[H" + top_pad + body + "\n\x1b[J")
    else:
        if clear:
            sys.stdout.write("\x1b[2J\x1b[H")
        pad_top = "\n" * top_n
        sys.stdout.write(pad_top + "\n".join(pad_left + ln for ln in lines) + "\n")
    sys.stdout.flush()


def read_key(timeout: float | None = None) -> str | None:
    """Read one keypress in raw mode (optional timeout) and restore terminal attributes."""
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        if timeout is not None:
            ready, _, _ = select.select([fd], [], [], max(0.0, timeout))
            if not ready:
                return None
        ch = sys.stdin.read(1)
        return "q" if ch == "\x03" else ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def build_part_sequence(bank: dict[str, Any], part: int) -> list[tuple[str, Any]]:
    """Build ordered slide sequence for one 15-question Part."""
    seq: list[tuple[str, Any]] = [("intro", part)]
    for q in bank["questions"]:
        if q["part"] == part:
            seq.append(("stem", q))
            seq.append(("timer", q))
            seq.append(("reveal", q))
    seq.append(("summary", part))
    return seq


def render_item(
    bank: dict[str, Any],
    kind: str,
    payload: Any,
    timer_secs: int = DEFAULT_COUNTDOWN_SECS,
    timer_max: int | None = None,
) -> list[str]:
    if kind == "intro":
        return render_part_intro(bank, int(payload))
    if kind == "summary":
        return render_part_summary(bank, int(payload))
    return render_question_frame(payload, kind, timer_secs=timer_secs, timer_max=timer_max)


def run_interactive(
    bank: dict[str, Any],
    part: int = 1,
    countdown_secs: int = DEFAULT_COUNTDOWN_SECS,
    tick_secs: float = DEFAULT_TICK_SECS,
) -> int:
    """Run interactive presentation for a chosen Part (1..4) with live timer countdown."""
    cur_part = part
    seq = build_part_sequence(bank, cur_part)
    idx = 0
    step_s = max(0.2, float(tick_secs))
    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()
    try:
        while True:
            kind, payload = seq[idx]
            key: str | None = None
            if kind == "timer" and countdown_secs > 0:
                rem = countdown_secs
                display_frame(
                    render_item(bank, kind, payload, timer_secs=rem, timer_max=countdown_secs),
                    clear=True,
                )
                while rem > 0:
                    deadline = time.monotonic() + step_s
                    while True:
                        wait = deadline - time.monotonic()
                        if wait <= 0:
                            break
                        pressed = read_key(timeout=wait)
                        if pressed is not None:
                            key = pressed
                            break
                    if key is not None:
                        break
                    rem -= 1
                    display_frame(
                        render_item(
                            bank, kind, payload, timer_secs=rem, timer_max=countdown_secs
                        ),
                        clear=True,
                    )
                if key is None:
                    key = read_key()
            else:
                display_frame(render_item(bank, kind, payload), clear=True)
                key = read_key()

            if key in ("q", "Q"):
                return 0
            if key in ("1", "2", "3", "4"):
                cur_part = int(key)
                seq = build_part_sequence(bank, cur_part)
                idx = 0
                continue
            if key in ("b", "B"):
                idx = max(0, idx - 1)
                continue
            if key in ("\r", "\n", " ", "n", "N"):
                if idx >= len(seq) - 1:
                    if cur_part < 4:
                        cur_part += 1
                        seq = build_part_sequence(bank, cur_part)
                        idx = 0
                        continue
                    return 0
                idx += 1
    finally:
        sys.stdout.write(RESET + SHOW_CURSOR)
        sys.stdout.flush()


def run_auto_preview(bank: dict[str, Any], part: int, delay: float) -> int:
    """Non-interactive preview stepping through every frame of a Part."""
    seq = build_part_sequence(bank, part)
    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()
    try:
        for kind, payload in seq:
            display_frame(render_item(bank, kind, payload), clear=True)
            if delay > 0:
                time.sleep(delay)
        return 0
    finally:
        sys.stdout.write(RESET + SHOW_CURSOR)
        sys.stdout.flush()


def run_single_frame(
    lines: list[str], clear: bool, hold: float
) -> int:
    """Render one deterministic frame with cursor hidden & restored in try/finally."""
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
            sys.stdout.write(RESET + SHOW_CURSOR)
            sys.stdout.flush()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extra Simulation 2 — 60-Question 1080p Presentation Player."
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Verify all 180 question frames + 8 part frames fit strictly <= 76x24.",
    )
    parser.add_argument(
        "--part",
        type=int,
        choices=(1, 2, 3, 4),
        default=None,
        help="Select simulation part (1..4).",
    )
    parser.add_argument(
        "--question",
        default=None,
        help="Render a specific question (Q01..Q60 or SIM2-Q01..SIM2-Q60).",
    )
    parser.add_argument(
        "--phase",
        choices=("stem", "timer", "reveal", "intro", "summary"),
        default=None,
        help="Render phase: stem | timer | reveal (with --question) or intro | summary (with --part).",
    )
    parser.add_argument(
        "--timer-secs",
        type=int,
        default=DEFAULT_COUNTDOWN_SECS,
        help="Countdown value (0..15) shown on --phase timer (default: 5).",
    )
    parser.add_argument(
        "--tick-secs",
        type=float,
        default=DEFAULT_TICK_SECS,
        help="Seconds per visual countdown tick in interactive mode (default: 0.90).",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not emit ANSI clear screen before single-frame output.",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=0.0,
        help="Hold a rendered single frame for N seconds with hidden cursor.",
    )
    parser.add_argument(
        "--auto-preview",
        action="store_true",
        help="Step automatically through a Part without waiting for keypresses.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.8,
        help="Delay in seconds between frames in --auto-preview mode.",
    )
    args = parser.parse_args(argv)
    bank = load_bank()

    if args.check_layout:
        q_frames, total_frames, max_w, max_h = check_all_frames(bank)
        print(
            f"LAYOUT CHECK PASS: {q_frames} question frames ({total_frames} total) | "
            f"max_width={max_w}/{BOX_W} cols | "
            f"max_height={max_h}/{MAX_ROWS} rows "
            f"(0 lines > {BOX_W} cols, 0 overflows)"
        )
        return 0

    if args.question:
        q = get_question(bank, args.question)
        if args.part is not None and q["part"] != args.part:
            raise SystemExit(
                f"Error: {q['id']} belongs to Part {q['part']}, not Part {args.part}."
            )
        phase = args.phase or "stem"
        if phase not in ("stem", "timer", "reveal"):
            raise SystemExit(
                f"Error: --phase {phase!r} is only valid with --part (without --question)."
            )
        lines = render_question_frame(q, phase, timer_secs=args.timer_secs)
        return run_single_frame(lines, clear=not args.no_clear, hold=args.hold)

    part = args.part or 1
    if args.phase in ("intro", "summary"):
        lines = (
            render_part_intro(bank, part)
            if args.phase == "intro"
            else render_part_summary(bank, part)
        )
        return run_single_frame(lines, clear=not args.no_clear, hold=args.hold)

    if args.phase in ("stem", "timer", "reveal"):
        # Default to first question of selected part when --phase given without --question
        first_q = next(q for q in bank["questions"] if q["part"] == part)
        lines = render_question_frame(first_q, args.phase, timer_secs=args.timer_secs)
        return run_single_frame(lines, clear=not args.no_clear, hold=args.hold)

    if args.auto_preview:
        return run_auto_preview(bank, part=part, delay=args.delay)

    return run_interactive(
        bank,
        part=part,
        countdown_secs=max(1, min(15, args.timer_secs)),
        tick_secs=args.tick_secs,
    )


if __name__ == "__main__":
    raise SystemExit(main())
