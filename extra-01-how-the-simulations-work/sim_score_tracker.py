#!/usr/bin/env python3
"""Extra Exam Simulation Score Tracker & Review Planner (Lesson X.1).

Zero-dependency Python stdlib CLI for the Google Cloud Certified Professional
Agentic Architect Extra Full Exam Simulations (X.2 & X.3). Tracks 60-question
weighted runs (8/10/20/13/9 across Sections 1-5, split 4 x 15), highlights
weak sections (< 75%), flags lucky guesses [F], generates a prioritized
Section-Weighted Review Plan, and compares Simulation 1 against Simulation 2.

Every rendered screen fits strictly within <= 76 columns x <= 24 rows
(zero terminal wraps on 22 pt displays, $0.00 cost), with 24-bit Matrix ANSI
styling tuned for dark #101418 terminals, full-width edge-to-edge card strips,
fixed vertical card anchoring, and clean VT100 cursor hide/restore.

Usage:
  python3 sim_score_tracker.py --step overview
  python3 sim_score_tracker.py --step demo
  python3 sim_score_tracker.py --step plan
  python3 sim_score_tracker.py --step compare
  python3 sim_score_tracker.py --step all
  python3 sim_score_tracker.py --check-layout
  python3 sim_score_tracker.py --step demo --input sample_sim1_scores.json
  python3 sim_score_tracker.py --step plan --input my_sim1_scores.json
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import os
import re
import shutil
import sys
import termios
import time
import tty
from pathlib import Path
from typing import Any, Iterator, Sequence, TextIO

MAX_COLS = 76
MAX_ROWS = 24
INNER_COLS = MAX_COLS - 4  # 72 content chars inside "| <72> |"
ANCHOR_ROWS = 22  # Fixed vertical card anchor so views never jump between steps
FRAME_WIDTH = 74
TOTAL_QUESTIONS = 60
WEAK_THRESHOLD_PCT = 75.0

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
CURSOR_HIDE = "\x1b[?25l"
CURSOR_SHOW = "\x1b[?25h"

# 24-bit Matrix ANSI palette tuned for dark #101418 terminal
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[38;2;130;142;136m"
GREEN = "\x1b[38;2;32;248;108m"      # Matrix green accent #20F86C
AMBER = "\x1b[38;2;245;183;73m"      # Warning / [F] flags / spacing rule
CYAN = "\x1b[38;2;92;200;255m"       # Section & structural accent
RED = "\x1b[38;2;255;107;107m"       # Weak section (<75%) alert
WHITE = "\x1b[38;2;242;245;243m"     # Crisp primary foreground text

# Full-width edge-to-edge background strips (span all 74 inner columns)
BG_HDR = "\x1b[48;2;20;36;28m"       # Header emerald-slate strip
BG_CARD = "\x1b[48;2;24;34;30m"      # Subtle dark emerald-slate section strip
BG_OK = "\x1b[48;2;16;52;32m"        # Verified green / CLOSED / READY strip
BG_WARN = "\x1b[48;2;46;34;16m"      # Amber [F] / SPACING RULE strip
BG_ERR = "\x1b[48;2;52;22;24m"       # Crimson WEAK <75% / PRIORITY 1 strip

# Official Exam Guide weighting per 60-question simulation (8+10+20+13+9 = 60)
EXAM_SECTIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "1",
        "short": "Low-code tools",
        "compact": "Low-code",
        "modules": "Mod 2",
        "questions": 8,
        "share_pct": 13.3,
    },
    {
        "id": "2",
        "short": "Coding agents",
        "compact": "Coding",
        "modules": "Mod 3",
        "questions": 10,
        "share_pct": 16.7,
    },
    {
        "id": "3",
        "short": "Custom agents",
        "compact": "Custom",
        "modules": "Mod 4-6",
        "questions": 20,
        "share_pct": 33.3,
    },
    {
        "id": "4",
        "short": "Evaluate & deploy",
        "compact": "Eval/Dep",
        "modules": "Mod 7-8",
        "questions": 13,
        "share_pct": 21.7,
    },
    {
        "id": "5",
        "short": "Secure & govern",
        "compact": "Sec/Gov",
        "modules": "Mod 9",
        "questions": 9,
        "share_pct": 15.0,
    },
)

SECTION_BY_ID: dict[str, dict[str, Any]] = {s["id"]: s for s in EXAM_SECTIONS}

PART_SPLIT: tuple[tuple[str, str, int], ...] = (
    ("Part A", "Q01-Q15", 15),
    ("Part B", "Q16-Q30", 15),
    ("Part C", "Q31-Q45", 15),
    ("Part D", "Q46-Q60", 15),
)

LESSON_TOPICS: dict[str, str] = {
    "L2.5": "State flows",
    "L2.8": "Data ACLs",
    "L2.9": "Multimodal",
    "L3.4": "Rules/hooks",
    "L3.6": "Skill Reg",
    "L3.8": "Cloud box",
    "L4.6": "ADK state",
    "L4.8": "Memory Bank",
    "L4.9": "Data stores",
    "L5.3": "Vector/Retr",
    "L5.4": "Retrieval",
    "L5.5": "Agent ID",
    "L5.8": "MCP Run",
    "L6.1": "MCP proto",
    "L6.3": "A2A",
    "L6.6": "Graph flow",
    "L7.3": "GenAI eval",
    "L8.1": "Runtime",
    "L8.7": "Debug loops",
    "L9.3": "PAB",
    "L9.4": "Gateway",
    "L9.6": "Policies",
    "L9.8": "Model Armor",
    "L9.9": "SDP/DLP",
    "L9.11": "ID propag",
}

DEFAULT_SIM1: dict[str, Any] = {
    "simulation_id": "X.2",
    "simulation_name": "Extra Exam Simulation 1",
    "learner_label": "Sample Baseline Run",
    "mode": "video-sheet",
    "date": "2026-11-26",
    "duration_minutes": 116,
    "total_questions": 60,
    "parts": {
        "Part A (Q01-Q15)": {"correct": 11, "total": 15},
        "Part B (Q16-Q30)": {"correct": 10, "total": 15},
        "Part C (Q31-Q45)": {"correct": 11, "total": 15},
        "Part D (Q46-Q60)": {"correct": 11, "total": 15},
    },
    "sections": {
        "1": {
            "name": "Low-code tools",
            "modules": "Mod 2",
            "correct": 7,
            "total": 8,
            "missed_lessons": ["L2.5"],
            "flagged_correct_lessons": ["L2.8"],
        },
        "2": {
            "name": "Coding agents",
            "modules": "Mod 3",
            "correct": 8,
            "total": 10,
            "missed_lessons": ["L3.4", "L3.8"],
            "flagged_correct_lessons": [],
        },
        "3": {
            "name": "Custom agents",
            "modules": "Mod 4-6",
            "correct": 12,
            "total": 20,
            "missed_lessons": [
                "L4.9",
                "L4.9",
                "L5.4",
                "L5.4",
                "L6.1",
                "L6.1",
                "L4.8",
                "L6.3",
            ],
            "flagged_correct_lessons": ["L5.5", "L6.6"],
        },
        "4": {
            "name": "Evaluate & deploy",
            "modules": "Mod 7-8",
            "correct": 11,
            "total": 13,
            "missed_lessons": ["L7.3", "L8.1"],
            "flagged_correct_lessons": [],
        },
        "5": {
            "name": "Secure & govern",
            "modules": "Mod 9",
            "correct": 5,
            "total": 9,
            "missed_lessons": ["L9.4", "L9.4", "L9.8", "L9.3"],
            "flagged_correct_lessons": ["L9.6"],
        },
    },
}

DEFAULT_SIM2: dict[str, Any] = {
    "simulation_id": "X.3",
    "simulation_name": "Extra Exam Simulation 2",
    "learner_label": "Sample Follow-Up Run (After 4-Day Review)",
    "mode": "quiz-first",
    "date": "2026-11-30",
    "duration_minutes": 109,
    "total_questions": 60,
    "parts": {
        "Part A (Q01-Q15)": {"correct": 13, "total": 15},
        "Part B (Q16-Q30)": {"correct": 13, "total": 15},
        "Part C (Q31-Q45)": {"correct": 14, "total": 15},
        "Part D (Q46-Q60)": {"correct": 13, "total": 15},
    },
    "sections": {
        "1": {
            "name": "Low-code tools",
            "modules": "Mod 2",
            "correct": 7,
            "total": 8,
            "missed_lessons": ["L2.9"],
            "flagged_correct_lessons": [],
        },
        "2": {
            "name": "Coding agents",
            "modules": "Mod 3",
            "correct": 9,
            "total": 10,
            "missed_lessons": ["L3.6"],
            "flagged_correct_lessons": [],
        },
        "3": {
            "name": "Custom agents",
            "modules": "Mod 4-6",
            "correct": 17,
            "total": 20,
            "missed_lessons": ["L4.6", "L5.8", "L6.6"],
            "flagged_correct_lessons": ["L5.3"],
        },
        "4": {
            "name": "Evaluate & deploy",
            "modules": "Mod 7-8",
            "correct": 12,
            "total": 13,
            "missed_lessons": ["L8.7"],
            "flagged_correct_lessons": [],
        },
        "5": {
            "name": "Secure & govern",
            "modules": "Mod 9",
            "correct": 8,
            "total": 9,
            "missed_lessons": ["L9.11"],
            "flagged_correct_lessons": ["L9.9"],
        },
    },
}


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _fit(line: str, limit: int = INNER_COLS) -> str:
    if len(line) <= limit:
        return line
    return line[: limit - 3] + "..."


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
    plain = strip_ansi(text)
    if len(plain) > INNER_COLS:
        plain = _fit(plain, INNER_COLS)
        text = plain
    pad = " " * (INNER_COLS - len(plain))
    if not use_color:
        return f"| {plain}{pad} |"
    if bg:
        styled = (
            f"{color}{text}{RESET}{bg}"
            if color
            else text.replace(RESET, f"{RESET}{bg}")
        )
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
    if len(title) + len(badge) + 1 > INNER_COLS:
        max_title = INNER_COLS - len(badge) - 1
        title = _fit(title, max_title)
    gap = INNER_COLS - len(title) - len(badge)
    if not use_color:
        return [
            _bar("=", False),
            f"| {title}{' ' * gap}{badge} |",
            _bar("=", False),
        ]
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


def _meter(pct: float, width: int = 10) -> str:
    filled = max(0, min(width, int(round((pct / 100.0) * width))))
    return "#" * filled + "-" * (width - filled)


def _meter_colored(pct: float, weak: bool, width: int = 10, bg: str = "") -> str:
    filled = max(0, min(width, int(round((pct / 100.0) * width))))
    fill_col = BOLD + RED if weak else GREEN
    tail_col = DIM
    return (
        f"{fill_col}{'#' * filled}{RESET}{bg}"
        f"{tail_col}{'-' * (width - filled)}{RESET}{bg}"
    )


@contextlib.contextmanager
def hidden_cursor(
    stream: TextIO | None = None, *, force: bool = False
) -> Iterator[None]:
    """Hide VT100 terminal cursor on interactive/static views; always restore."""
    out = stream if stream is not None else sys.stdout
    active = force or bool(getattr(out, "isatty", lambda: False)())
    if active:
        out.write(CURSOR_HIDE)
        out.flush()
    try:
        yield
    finally:
        if active:
            out.write(CURSOR_SHOW)
            out.flush()


def display_frame(
    lines: Sequence[str],
    *,
    clear: bool = True,
    center: bool = True,
) -> None:
    """Paint one anchored card centered in a TTY (fixed ANCHOR_ROWS prevents jump)."""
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


def validate_run(run: dict[str, Any]) -> dict[str, Any]:
    """Validate a 60-question weighted simulation run payload."""
    sections = run.get("sections")
    if not isinstance(sections, dict):
        raise ValueError("Missing 'sections' object in simulation score data")
    total_q = 0
    for spec in EXAM_SECTIONS:
        sid = spec["id"]
        if sid not in sections:
            raise ValueError(f"Missing section {sid!r} in simulation score data")
        entry = sections[sid]
        expected = spec["questions"]
        tot = int(entry.get("total", expected))
        cor = int(entry.get("correct", 0))
        if tot != expected:
            raise ValueError(
                f"Section {sid} total must be {expected}, got {tot}"
            )
        if not (0 <= cor <= tot):
            raise ValueError(
                f"Section {sid} correct ({cor}) out of range 0..{tot}"
            )
        total_q += tot
    if total_q != TOTAL_QUESTIONS:
        raise ValueError(f"Total questions must equal {TOTAL_QUESTIONS}, got {total_q}")

    parts = run.get("parts")
    if isinstance(parts, dict) and parts:
        part_total = sum(int(p.get("total", 0)) for p in parts.values())
        if len(parts) != 4 or part_total != TOTAL_QUESTIONS:
            raise ValueError(
                f"Parts must be 4 x 15 = {TOTAL_QUESTIONS}, got {len(parts)} parts summing to {part_total}"
            )
    return run


def load_score_file(path: Path) -> dict[str, Any]:
    """Load and validate a learner simulation JSON score file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return validate_run(data)


def compute_summary(run: dict[str, Any]) -> dict[str, Any]:
    """Compute section percentages, weak flags, totals, and flagged guesses."""
    validate_run(run)
    sec_rows: list[dict[str, Any]] = []
    total_correct = 0
    all_flagged: list[str] = []

    for spec in EXAM_SECTIONS:
        sid = spec["id"]
        entry = run["sections"][sid]
        correct = int(entry["correct"])
        total = int(entry["total"])
        missed = total - correct
        pct = round((correct / total) * 100.0, 1)
        weak = pct < WEAK_THRESHOLD_PCT
        missed_lessons = [str(x) for x in entry.get("missed_lessons", [])]
        flagged_lessons = [str(x) for x in entry.get("flagged_correct_lessons", [])]
        all_flagged.extend(flagged_lessons)
        total_correct += correct
        sec_rows.append(
            {
                "id": sid,
                "short": spec["short"],
                "compact": spec["compact"],
                "modules": spec["modules"],
                "correct": correct,
                "total": total,
                "missed": missed,
                "pct": pct,
                "share_pct": spec["share_pct"],
                "weak": weak,
                "missed_lessons": missed_lessons,
                "flagged_correct_lessons": flagged_lessons,
            }
        )

    total_pct = round((total_correct / TOTAL_QUESTIONS) * 100.0, 1)
    weak_sections = [row for row in sec_rows if row["weak"]]
    parts_raw = run.get("parts") or {}
    parts_list = [
        (label, int(vals.get("correct", 0)), int(vals.get("total", 15)))
        for label, vals in parts_raw.items()
    ]

    return {
        "simulation_id": str(run.get("simulation_id", "X.2")),
        "simulation_name": str(run.get("simulation_name", "Extra Exam Simulation")),
        "mode": str(run.get("mode", "video-sheet")),
        "duration_minutes": int(run.get("duration_minutes", 120)),
        "total_correct": total_correct,
        "total_questions": TOTAL_QUESTIONS,
        "total_missed": TOTAL_QUESTIONS - total_correct,
        "total_pct": total_pct,
        "sections": sec_rows,
        "weak_sections": weak_sections,
        "flagged_lessons": all_flagged,
        "flagged_count": len(all_flagged),
        "parts": parts_list,
    }


def _ranked_lessons(lessons: list[str]) -> list[tuple[str, int]]:
    # Preserve first-seen order as tie-breaker after highest miss count
    order: list[str] = []
    counts: dict[str, int] = {}
    for lid in lessons:
        if lid not in counts:
            order.append(lid)
            counts[lid] = 0
        counts[lid] += 1
    rank_index = {lid: i for i, lid in enumerate(order)}
    return sorted(counts.items(), key=lambda kv: (-kv[1], rank_index[kv[0]]))


def build_review_plan(run: dict[str, Any]) -> dict[str, Any]:
    """Generate a Section-Weighted Review Plan prioritizing weak sections (<75%)."""
    summary = compute_summary(run)
    # Prioritize weak sections by missed questions weighted by exam guide share
    prioritized_weak = sorted(
        summary["weak_sections"],
        key=lambda r: (-(r["missed"] * r["share_pct"]), -r["missed"], r["pct"]),
    )
    strong_misses: list[str] = []
    for row in summary["sections"]:
        if not row["weak"]:
            for lesson in row["missed_lessons"]:
                if lesson not in strong_misses:
                    strong_misses.append(lesson)

    priorities: list[dict[str, Any]] = []
    for idx, row in enumerate(prioritized_weak, 1):
        priorities.append(
            {
                "priority": idx,
                "section_id": row["id"],
                "section_name": row["short"],
                "correct": row["correct"],
                "total": row["total"],
                "missed": row["missed"],
                "pct": row["pct"],
                "share_pct": row["share_pct"],
                "lessons": _ranked_lessons(row["missed_lessons"]),
            }
        )

    return {
        "summary": summary,
        "priorities": priorities,
        "flagged_lessons": summary["flagged_lessons"],
        "maintenance_lessons": strong_misses,
    }


def compute_comparison(
    sim1: dict[str, Any], sim2: dict[str, Any]
) -> dict[str, Any]:
    """Compare Simulation 1 baseline against Simulation 2 post-review run."""
    s1 = compute_summary(sim1)
    s2 = compute_summary(sim2)
    rows: list[dict[str, Any]] = []
    for r1, r2 in zip(s1["sections"], s2["sections"]):
        delta_pct = round(r2["pct"] - r1["pct"], 1)
        delta_qs = r2["correct"] - r1["correct"]
        if r2["weak"]:
            status = "REVIEW"
        elif r1["weak"] and not r2["weak"]:
            status = "CLOSED"
        else:
            status = "READY"
        rows.append(
            {
                "id": r1["id"],
                "compact": r1["compact"],
                "total": r1["total"],
                "sim1_correct": r1["correct"],
                "sim1_pct": r1["pct"],
                "sim2_correct": r2["correct"],
                "sim2_pct": r2["pct"],
                "delta_qs": delta_qs,
                "delta_pct": delta_pct,
                "status": status,
            }
        )

    total_delta_pct = round(s2["total_pct"] - s1["total_pct"], 1)
    total_delta_qs = s2["total_correct"] - s1["total_correct"]
    all_ready = len(s2["weak_sections"]) == 0
    return {
        "sim1": s1,
        "sim2": s2,
        "rows": rows,
        "total_delta_pct": total_delta_pct,
        "total_delta_qs": total_delta_qs,
        "all_ready": all_ready,
    }


def render_overview(use_color: bool = False) -> str:
    """Protocol & exact Exam Guide weighting overview (76x22)."""
    lines = _header(
        "EXTRA FULL EXAM SIMULATIONS (X.2 & X.3) · PROTOCOL",
        "60 Qs / 4x15",
        use_color,
    )
    lines.extend(
        [
            _row(
                "60 original scenario Qs each (120 total) | ZERO overlap across course",
                WHITE,
                use_color,
            ),
            _row(
                "4 parts x 15 Qs: Part A (01-15) B (16-30) C (31-45) D (46-60)",
                CYAN,
                use_color,
            ),
            _row(
                "Sit as ONE 120-min mock exam OR FOUR focused 30-min sprints",
                GREEN,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "EXAM SECTION (OFFICIAL GUIDE)      | MODULES | Qs / 60 | SHARE",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
        ]
    )
    for spec in EXAM_SECTIONS:
        is_sec3 = spec["id"] == "3"
        suffix = " (1/3!)" if is_sec3 else ""
        row_txt = (
            f"Sec {spec['id']}: {spec['short']:<28s}| {spec['modules']:<7s} "
            f"| {spec['questions']:>4d} Qs | {spec['share_pct']:>5.1f}%{suffix}"
        )
        lines.append(
            _row(
                row_txt,
                (BOLD + AMBER) if is_sec3 else WHITE,
                use_color,
                bg=BG_CARD if is_sec3 else "",
            )
        )
    lines.extend(
        [
            _row(
                "TOTAL (matches official guide)     | Mod 2-9 |   60 Qs | 100.0%",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _bar("-", use_color),
            _row(
                "PER-QUESTION VIDEO CADENCE (5-BEAT LOOP)",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "Read Q -> Timer (pause OK) -> Answer + Why Right/Wrong + Sec + Lesson",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "TWO RECOMMENDED MODES",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "(a) Quiz-First  : 60Q course-page quiz (120m) -> watch misses & [F]",
                CYAN,
                use_color,
            ),
            _row(
                "(b) Video-Sheet : Print sheet -> mark [A-D] + [F] -> score -> plan",
                GREEN,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines[:MAX_ROWS])


def render_demo(
    run: dict[str, Any] | None = None,
    use_color: bool = False,
) -> str:
    """Single-simulation weighted scorecard & weak-section view (76x19)."""
    summary = compute_summary(run if run is not None else copy.deepcopy(DEFAULT_SIM1))
    part_bits = []
    for idx, (_, cor, tot) in enumerate(summary["parts"][:4]):
        letter = "ABCD"[idx]
        part_bits.append(f"{letter} {cor:>2d}/{tot}")
    parts_line = (
        " | ".join(part_bits)
        if part_bits
        else "A --/15 | B --/15 | C --/15 | D --/15"
    )
    badge = f"{summary['total_correct']}/60 · {summary['total_pct']:.1f}%"
    badge_col = (BOLD + AMBER) if summary["weak_sections"] else (BOLD + GREEN)

    lines = _header(
        f"SIMULATION SCORECARD · {summary['simulation_name']} ({summary['simulation_id']})",
        badge,
        use_color,
        badge_color=badge_col,
    )
    lines.extend(
        [
            _row(
                f"Mode: {summary['mode']} | Time: {summary['duration_minutes']}/120m "
                f"| Score: {summary['total_correct']}/60 ({summary['total_pct']:.1f}%) "
                f"| [F]: {summary['flagged_count']}",
                WHITE,
                use_color,
            ),
            _row(f"Parts (4x15): {parts_line}", CYAN, use_color),
            _bar("-", use_color),
            _row(
                "SECTION               | SCORE |    PCT | WEIGHT | BAR        | STATUS",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
        ]
    )
    for row in summary["sections"]:
        score_str = f"{row['correct']:>2d}/{row['total']:<2d}"
        status = "WEAK <75%" if row["weak"] else "OK"
        label = row["short"] if len(row["short"]) <= 15 else "Eval & deploy"
        if use_color:
            bg = BG_ERR if row["weak"] else ""
            fg = (BOLD + RED) if row["weak"] else WHITE
            st_col = (BOLD + RED) if row["weak"] else (BOLD + GREEN)
            meter = _meter_colored(row["pct"], row["weak"], bg=bg)
            styled = (
                f"{fg}Sec {row['id']} {label:<16s}{RESET}{bg}"
                f"{DIM}| {RESET}{bg}{fg}{score_str}{RESET}{bg}"
                f"{DIM} | {RESET}{bg}{fg}{row['pct']:>5.1f}%{RESET}{bg}"
                f"{DIM} | {RESET}{bg}{fg}{row['share_pct']:>5.1f}%{RESET}{bg}"
                f"{DIM} | {RESET}{bg}{meter}"
                f"{DIM} | {RESET}{bg}{st_col}{status}{RESET}{bg}"
            )
            lines.append(_row(styled, "", True, bg=bg))
        else:
            plain = (
                f"Sec {row['id']} {label:<16s}| {score_str} | "
                f"{row['pct']:>5.1f}% | {row['share_pct']:>5.1f}% | "
                f"{_meter(row['pct'])} | {status}"
            )
            lines.append(_row(plain, "", False))

    overall_weak = bool(summary["weak_sections"])
    overall_status = "REVIEW" if overall_weak else "READY"
    lines.append(_bar("-", use_color))
    if use_color:
        tot_bg = BG_CARD if overall_weak else BG_OK
        tot_fg = (BOLD + AMBER) if overall_weak else (BOLD + GREEN)
        tot_meter = _meter_colored(summary["total_pct"], overall_weak, bg=tot_bg)
        tot_styled = (
            f"{tot_fg}{'TOTAL':<22s}{RESET}{tot_bg}"
            f"{DIM}| {RESET}{tot_bg}{tot_fg}{summary['total_correct']:>2d}/60{RESET}{tot_bg}"
            f"{DIM} | {RESET}{tot_bg}{tot_fg}{summary['total_pct']:>5.1f}%{RESET}{tot_bg}"
            f"{DIM} | {RESET}{tot_bg}{tot_fg}100.0%{RESET}{tot_bg}"
            f"{DIM} | {RESET}{tot_bg}{tot_meter}"
            f"{DIM} | {RESET}{tot_bg}{tot_fg}{overall_status}{RESET}{tot_bg}"
        )
        lines.append(_row(tot_styled, "", True, bg=tot_bg))
    else:
        lines.append(
            _row(
                f"{'TOTAL':<22s}| {summary['total_correct']:>2d}/60 | "
                f"{summary['total_pct']:>5.1f}% | 100.0% | "
                f"{_meter(summary['total_pct'])} | {overall_status}",
                "",
                False,
            )
        )
    lines.append(_bar("-", use_color))
    if summary["weak_sections"]:
        weak_str = " & ".join(
            f"Sec {r['id']} ({r['pct']:.1f}%)" for r in summary["weak_sections"]
        )
        lines.append(
            _row(
                f"WEAK SECTIONS (<75%): {len(summary['weak_sections'])} flagged -> {weak_str}",
                BOLD + RED,
                use_color,
                bg=BG_ERR,
            )
        )
    else:
        lines.append(
            _row(
                "WEAK SECTIONS (<75%): 0 flagged -> ALL 5 SECTIONS READY!",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            )
        )
    flagged_str = (
        ", ".join(summary["flagged_lessons"]) if summary["flagged_lessons"] else "None"
    )
    lines.append(
        _row(
            f"CONFIDENCE FLAGS [F]: {summary['flagged_count']} lucky guesses -> {flagged_str}",
            BOLD + AMBER,
            use_color,
            bg=BG_WARN,
        )
    )
    lines.append(
        _row(
            "NEXT STEP: Run --step plan to map every miss to exact course lessons.",
            GREEN,
            use_color,
        )
    )
    lines.append(_bar("=", use_color))
    return "\n".join(lines[:MAX_ROWS])


def _format_lesson_chunks(lessons: list[tuple[str, int]]) -> tuple[str, str]:
    tokens = []
    for lid, cnt in lessons:
        topic = LESSON_TOPICS.get(lid, "")
        label = f"{lid} ({cnt}x) {topic}".strip() if topic else f"{lid} ({cnt}x)"
        tokens.append(label)
    if not tokens:
        return ("Review module drill & exam-facts cards", "")
    first: list[str] = []
    second: list[str] = []
    prefix_len = 13  # len("  Review   : ")
    overflowed = False
    for tok in tokens:
        if not overflowed:
            cand1 = " | ".join(first + [tok])
            if len(cand1) + prefix_len <= INNER_COLS:
                first.append(tok)
                continue
            overflowed = True
        cand2 = " | ".join(second + [tok])
        if len(cand2) + prefix_len <= INNER_COLS:
            second.append(tok)
    return (" | ".join(first), " | ".join(second))


def render_plan(
    run: dict[str, Any] | None = None,
    use_color: bool = False,
) -> str:
    """Section-Weighted Review Plan mapping weak areas to exact lessons (76x20)."""
    plan = build_review_plan(run if run is not None else copy.deepcopy(DEFAULT_SIM1))
    summary = plan["summary"]
    lines = _header(
        f"SECTION-WEIGHTED REVIEW PLAN · Sim {summary['simulation_id']}",
        "TARGET >=75.0%",
        use_color,
    )
    lines.extend(
        [
            _row(
                f"Baseline: {summary['total_correct']}/60 ({summary['total_pct']:.1f}%) "
                f"| Target: >=75.0% / section | Missed: {summary['total_missed']} Qs",
                WHITE,
                use_color,
            ),
            _row(
                "Priority Rule: Rank weak sections (<75%) by missed Qs x exam weight.",
                DIM,
                use_color,
            ),
            _bar("-", use_color),
        ]
    )

    if plan["priorities"]:
        for item in plan["priorities"][:2]:
            is_p1 = item["priority"] == 1
            p_bg = BG_ERR if is_p1 else BG_WARN
            p_col = (BOLD + RED) if is_p1 else (BOLD + AMBER)
            lines.append(
                _row(
                    f"PRIORITY {item['priority']} | Sec {item['section_id']}: {item['section_name']} "
                    f"({item['correct']}/{item['total']} = {item['pct']:.1f}%, "
                    f"{item['missed']} missed, {item['share_pct']:.1f}% wt)",
                    p_col,
                    use_color,
                    bg=p_bg,
                )
            )
            l1, l2 = _format_lesson_chunks(item["lessons"])
            lines.append(_row(f"  Review   : {l1}", BOLD + WHITE, use_color))
            if l2:
                lines.append(_row(f"           : {l2}", WHITE, use_color))
            lines.append(_bar("-", use_color))
        if len(plan["priorities"]) > 2:
            extra = ", ".join(
                f"Sec {p['section_id']} ({p['pct']:.1f}%)"
                for p in plan["priorities"][2:]
            )
            lines.append(_row(f"ALSO WEAK  | {extra}", AMBER, use_color))
    else:
        lines.append(
            _row(
                "STATUS     | ALL 5 SECTIONS >= 75.0% -- EXAM READY!",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            )
        )
        lines.append(
            _row(
                "           | Do a quick spot-check on any missed or [F] lessons below.",
                WHITE,
                use_color,
            )
        )
        lines.append(_bar("-", use_color))

    flagged_str = (
        ", ".join(plan["flagged_lessons"]) if plan["flagged_lessons"] else "None"
    )
    maint_str = (
        ", ".join(plan["maintenance_lessons"])
        if plan["maintenance_lessons"]
        else "None"
    )
    lines.append(
        _row(
            f"PRIORITY 3 | Flagged [F] guesses ({len(plan['flagged_lessons'])}): {flagged_str}",
            AMBER,
            use_color,
            bg=BG_CARD,
        )
    )
    lines.append(
        _row(
            f"MAINTENANCE| Strong sections (>=75%): {maint_str}",
            DIM,
            use_color,
        )
    )
    lines.append(_bar("-", use_color))
    lines.append(
        _row(
            "SPACING RULE (ARCHITECT DECISION):",
            BOLD + AMBER,
            use_color,
            bg=BG_WARN,
        )
    )
    lines.append(
        _row(
            "Do NOT sit Sim 2 the same afternoon! Close P1-P3 first, let concepts",
            WHITE,
            use_color,
            bg=BG_WARN,
        )
    )
    lines.append(
        _row(
            "settle 3-5 days, then sit Sim 2 so the delta measures real closure.",
            WHITE,
            use_color,
            bg=BG_WARN,
        )
    )
    lines.append(_bar("=", use_color))
    return "\n".join(lines[:MAX_ROWS])


def render_compare(
    sim1: dict[str, Any] | None = None,
    sim2: dict[str, Any] | None = None,
    use_color: bool = False,
) -> str:
    """Hero progression screen: Sim 1 -> Targeted Review -> Sim 2 (76x20)."""
    comp = compute_comparison(
        sim1 if sim1 is not None else copy.deepcopy(DEFAULT_SIM1),
        sim2 if sim2 is not None else copy.deepcopy(DEFAULT_SIM2),
    )
    s1 = comp["sim1"]
    s2 = comp["sim2"]
    plan1 = build_review_plan(sim1 if sim1 is not None else copy.deepcopy(DEFAULT_SIM1))

    top_lessons: list[str] = []
    if plan1["priorities"]:
        quotas = (
            [3, 2]
            if len(plan1["priorities"]) == 2
            else [5]
            if len(plan1["priorities"]) == 1
            else [2, 2, 1]
        )
        for p, q_limit in zip(plan1["priorities"], quotas):
            taken = 0
            for lid, _ in p["lessons"]:
                if lid not in top_lessons:
                    top_lessons.append(lid)
                    taken += 1
                if taken >= q_limit or len(top_lessons) >= 5:
                    break
            if len(top_lessons) >= 5:
                break
    focus_str = ", ".join(top_lessons) if top_lessons else "Missed & [F] items"
    weak_names = " & ".join(f"Sec {r['id']}" for r in s1["weak_sections"]) or "None"
    min_s2_pct = min(r["pct"] for r in s2["sections"])

    sign_tot = "+" if comp["total_delta_pct"] >= 0 else ""
    sign_q = "+" if comp["total_delta_qs"] >= 0 else ""

    p1 = {i: cor for i, (_, cor, _) in enumerate(s1["parts"][:4])}
    p2 = {i: cor for i, (_, cor, _) in enumerate(s2["parts"][:4])}
    part_prog = " | ".join(
        f"{'ABCD'[i]} {p1.get(i, 0):>2d}->{p2.get(i, 0):>2d}" for i in range(4)
    )

    lines = _header(
        "SIMULATION PROGRESSION: SIM 1 (X.2) -> REVIEW -> SIM 2 (X.3)",
        f"{sign_tot}{comp['total_delta_pct']:.1f}%",
        use_color,
        badge_color=BOLD + GREEN,
    )
    lines.extend(
        [
            _row(
                "SECTION (QS / WT)     |  SIM 1 SCORE |  SIM 2 SCORE |  DELTA | STATUS",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _bar("-", use_color),
        ]
    )
    for row in comp["rows"]:
        s1_cell = f"{row['sim1_correct']:>2d}/{row['total']:<2d} {row['sim1_pct']:>5.1f}%"
        s2_cell = f"{row['sim2_correct']:>2d}/{row['total']:<2d} {row['sim2_pct']:>5.1f}%"
        d_sign = "+" if row["delta_pct"] >= 0 else ""
        delta_cell = f"{d_sign}{row['delta_pct']:.1f}%"
        closed = row["status"] == "CLOSED"
        needs_rev = row["status"] == "REVIEW"
        row_txt = (
            f"Sec {row['id']} {row['compact']:<9s} ({row['total']:>2d})  | "
            f"{s1_cell} | {s2_cell} | {delta_cell:>6s} | {row['status']}"
        )
        if closed:
            lines.append(_row(row_txt, BOLD + GREEN, use_color, bg=BG_OK))
        elif needs_rev:
            lines.append(_row(row_txt, BOLD + RED, use_color, bg=BG_ERR))
        else:
            lines.append(_row(row_txt, WHITE, use_color))

    tot_status = "READY" if comp["all_ready"] else "REVIEW"
    tot_bg = BG_OK if comp["all_ready"] else BG_WARN
    tot_fg = (BOLD + GREEN) if comp["all_ready"] else (BOLD + AMBER)
    tot_txt = (
        f"TOTAL (60 Qs, 4x15)   | {s1['total_correct']:>2d}/60 {s1['total_pct']:>5.1f}% "
        f"| {s2['total_correct']:>2d}/60 {s2['total_pct']:>5.1f}% "
        f"| {sign_tot}{comp['total_delta_pct']:>4.1f}% | {tot_status}"
    )
    lines.extend(
        [
            _bar("-", use_color),
            _row(tot_txt, tot_fg, use_color, bg=tot_bg),
            _bar("-", use_color),
            _row(
                f"REVIEW LOOP THAT DROVE THE {sign_tot}{comp['total_delta_pct']:.1f}% JUMP "
                f"({sign_q}{comp['total_delta_qs']} QUESTIONS):",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                f"  1. Sim 1 baseline : {s1['total_correct']}/60 ({s1['total_pct']:.1f}%) "
                f"-- flagged {weak_names} (<75%)",
                AMBER,
                use_color,
            ),
            _row(
                f"  2. Targeted study : {focus_str} + [F] guesses",
                CYAN,
                use_color,
            ),
            _row(
                f"  3. Sim 2 check    : {s2['total_correct']}/60 ({s2['total_pct']:.1f}%) "
                f"-- all 5 sections now >= {min_s2_pct:.1f}%",
                BOLD + GREEN,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                f"Parts Sim 1 -> Sim 2: {part_prog} (/15)",
                WHITE,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines[:MAX_ROWS])


def render_all(
    sim1: dict[str, Any] | None = None,
    sim2: dict[str, Any] | None = None,
    use_color: bool = False,
) -> str:
    """Compact master summary combining protocol, modes, and sample progression."""
    comp = compute_comparison(
        sim1 if sim1 is not None else copy.deepcopy(DEFAULT_SIM1),
        sim2 if sim2 is not None else copy.deepcopy(DEFAULT_SIM2),
    )
    s1 = comp["sim1"]
    s2 = comp["sim2"]
    sign_tot = "+" if comp["total_delta_pct"] >= 0 else ""
    lines = _header(
        "EXTRA EXAM SIMULATIONS (X.1-X.3) · COMPLETE TRACKER",
        "60 Qs · 4x15",
        use_color,
    )
    lines.extend(
        [
            _row(
                "1. STRUCTURE | X.2 (Sim 1) & X.3 (Sim 2): 60 original Qs each",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "             | 4 parts x 15 Qs (A:01-15 B:16-30 C:31-45 D:46-60)",
                WHITE,
                use_color,
            ),
            _row(
                "             | Weight: S1=8 S2=10 S3=20 S4=13 S5=9 (13/17/33/22/15%)",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "2. TWO MODES | Quiz-First : 60Q course quiz (120m) -> watch misses",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "             | Video-Sheet: Print sheet -> mark [A-D]+[F] -> score",
                WHITE,
                use_color,
            ),
            _row(
                "             | Video loop : Read -> Timer -> Answer/Why/Sec/Lesson",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                f"3. SAMPLE    | Sim 1: {s1['total_correct']}/60 ({s1['total_pct']:.1f}%) "
                "-> Weak: S3 (60.0%), S5 (55.6%)",
                AMBER,
                use_color,
            ),
            _row(
                "   PROGRESS  | Plan : L4.9, L5.4, L6.1, L9.4, L9.8 + 4 [F] guesses",
                CYAN,
                use_color,
            ),
            _row(
                f"             | Sim 2: {s2['total_correct']}/60 ({s2['total_pct']:.1f}%) "
                f"-> {sign_tot}{comp['total_delta_pct']:.1f}% jump! All 5 secs >=85%",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _bar("-", use_color),
            _row(
                "4. COMMANDS  | --step overview | demo | plan | compare | all",
                WHITE,
                use_color,
            ),
            _row(
                "             | --input my_sim1.json  (score your own JSON sheet!)",
                GREEN,
                use_color,
            ),
            _row(
                "             | Spacing: Review weak lessons 3-5 days BEFORE Sim 2.",
                AMBER,
                use_color,
                bg=BG_WARN,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines[:MAX_ROWS])


STEP_NAMES = ("overview", "demo", "compare", "plan", "all")


def render_step(
    step: str,
    *,
    sim1: dict[str, Any] | None = None,
    sim2: dict[str, Any] | None = None,
    use_color: bool = False,
) -> str:
    if step == "overview":
        return render_overview(use_color=use_color)
    if step == "demo":
        return render_demo(sim1, use_color=use_color)
    if step == "plan":
        return render_plan(sim1, use_color=use_color)
    if step == "compare":
        return render_compare(sim1, sim2, use_color=use_color)
    if step == "all":
        return render_all(sim1, sim2, use_color=use_color)
    raise ValueError(f"Unknown step: {step!r}")


def check_all_layouts() -> tuple[int, int, int]:
    """Verify every step in plain & 24-bit ANSI modes fits <= 76x24 (0 wraps)."""
    errors: list[str] = []
    max_w = 0
    max_h = 0
    for step in STEP_NAMES:
        for use_color in (False, True):
            rendered = render_step(step, use_color=use_color)
            rows = rendered.splitlines()
            max_h = max(max_h, len(rows))
            if len(rows) > MAX_ROWS:
                errors.append(
                    f"step={step} color={use_color}: {len(rows)} rows > {MAX_ROWS}"
                )
            for idx, ln in enumerate(rows, 1):
                plain = strip_ansi(ln)
                max_w = max(max_w, len(plain))
                if len(plain) > MAX_COLS:
                    errors.append(
                        f"step={step} color={use_color} row {idx}: "
                        f"{len(plain)} cols > {MAX_COLS}: {plain!r}"
                    )
    if errors:
        raise ValueError("Layout check failed:\n" + "\n".join(errors))
    return len(STEP_NAMES), max_w, max_h


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Google Cloud Professional Agentic Architect: "
            "Extra Exam Simulation Score Tracker & Review Planner."
        )
    )
    parser.add_argument(
        "--step",
        choices=STEP_NAMES,
        default="overview",
        help="View to display: overview, demo, compare, plan, or all.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional JSON score file for your own simulation run.",
    )
    parser.add_argument(
        "--compare-input",
        type=Path,
        default=None,
        help="Optional second JSON score file (Sim 2) for --step compare.",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=0.0,
        help="Optional static hold in seconds with terminal cursor hidden.",
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Validate every rendered screen against 76x24 bounds and exit.",
    )
    parser.add_argument(
        "--color",
        action="store_true",
        help="Force 24-bit ANSI colors even when stdout is not a TTY.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color output.",
    )
    parser.add_argument(
        "--hide-cursor",
        action="store_true",
        help="Force VT100 cursor hide/restore even when stdout is not a TTY.",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Hold anchored screen cleanly on TTY until keypress (q/Enter).",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not emit clear-screen escape in interactive wait mode.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.check_layout:
        count, max_w, max_h = check_all_layouts()
        print(
            f"LAYOUT CHECK PASS: {count} screens | "
            f"max_width={max_w}/{MAX_COLS} cols | "
            f"max_height={max_h}/{MAX_ROWS} rows (0 wraps, 0 overflows)"
        )
        return 0

    sim1 = load_score_file(args.input) if args.input is not None else None
    sim2 = (
        load_score_file(args.compare_input)
        if args.compare_input is not None
        else None
    )
    use_color = args.color or (sys.stdout.isatty() and not args.no_color)
    hide = args.hide_cursor or sys.stdout.isatty()
    wait_mode = (
        (args.wait or os.environ.get("SIM_TRACKER_WAIT") == "1")
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and args.step != "all"
    )

    output = render_step(args.step, sim1=sim1, sim2=sim2, use_color=use_color)
    with hidden_cursor(sys.stdout, force=hide):
        if wait_mode:
            display_frame(output.splitlines(), clear=not args.no_clear, center=True)
            _read_key()
            return 0
        print(output, flush=True)
        if args.hold > 0:
            time.sleep(args.hold)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
