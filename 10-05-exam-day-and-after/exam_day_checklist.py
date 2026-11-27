#!/usr/bin/env python3
"""Exam Day & Post-Exam Companion CLI for Lesson L10.5.

Zero-dependency Python stdlib CLI walking learners through all four stages
from T-7 pre-flight through Part 1, Part 2 hands-on labs, and active
certification renewal. Every rendered screen fits strictly inside <= 76
columns by <= 24 rows (zero terminal wraps on 22 pt displays, $0.00 cost),
with 24-bit Matrix ANSI styling, full-width edge-to-edge background strips,
fixed vertical card anchoring, and clean VT100 cursor hide/restore.

Usage:
  python3 exam_day_checklist.py --step timeline
  python3 exam_day_checklist.py --step checklist
  python3 exam_day_checklist.py --step part2
  python3 exam_day_checklist.py --step recert
  python3 exam_day_checklist.py --step all
  python3 exam_day_checklist.py --check-layout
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
from typing import Iterator, Sequence

MAX_COLS = 76
MAX_ROWS = 24
ANCHOR_ROWS = 23  # Fixed vertical card anchor so views never jump between steps

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

# 24-bit Matrix ANSI palette tuned for dark #101418 terminal
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[38;2;130;142;136m"
GREEN = "\x1b[38;2;32;248;108m"      # Matrix green accent #20F86C
AMBER = "\x1b[38;2;245;183;73m"      # Warning / key deadline highlight
CYAN = "\x1b[38;2;92;200;255m"       # Section & structural accent
RED = "\x1b[38;2;255;107;107m"       # Hard trap / expiry penalty alert
WHITE = "\x1b[38;2;242;245;243m"     # Primary crisp foreground text

# Full-width edge-to-edge background strips (span all 74 inner columns)
BG_HDR = "\x1b[48;2;20;36;28m"       # Header emerald-slate strip
BG_CARD = "\x1b[48;2;24;34;30m"      # Subtle dark emerald-slate section strip
BG_OK = "\x1b[48;2;16;52;32m"        # Verified green highlight strip
BG_WARN = "\x1b[48;2;46;34;16m"      # Amber caution / deadline strip
BG_ERR = "\x1b[48;2;52;22;24m"       # Crimson expiry penalty / NDA strip

# Official live-verified policy figures (re-checked 2026-11-26)
POLICIES: dict[str, object] = {
    "fee_usd": 200,
    "part1_questions": "50-60",
    "part1_hours": 2,
    "admin_buffer_min": 15,
    "reschedule_free_hours": 24,
    "system_test_hours": 24,
    "launch_early_min": 10,
    "launch_late_min": 20,
    "test_center_early_min": 15,
    "test_center_ids": 2,
    "accom_weeks": "2-4",
    "cm_sync_hours": 24,
    "official_result_business_days": "7-10",
    "retake_wait_days": (14, 60, 365),
    "retake_max_attempts": 4,
    "retake_window_years": 2,
    "part2_lab_count": 2,
    "part2_window_months": 2,
    "part2_est_hours": "< 5",
    "paa_validity_years": 1,
    "standard_prof_validity_years": 2,
    "standard_prof_renewal_days": 60,
    "post_expiry_grace_days": 30,
    "renewal_discount_pct": 50,
    "checked_date": "2026-11-26",
}


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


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


def _split_row(
    left: str,
    right: str,
    *,
    left_w: int = 34,
    left_color: str = WHITE,
    right_color: str = WHITE,
    use_color: bool = False,
    bg: str = "",
) -> str:
    """Render a two-column split row aligned on a center divider inside 72 cols."""
    inner = MAX_COLS - 4
    right_w = inner - left_w - 3
    if len(left) > left_w:
        raise ValueError(f"Left col exceeds {left_w} ({len(left)}): {left!r}")
    if len(right) > right_w:
        raise ValueError(f"Right col exceeds {right_w} ({len(right)}): {right!r}")
    l_pad = left + (" " * (left_w - len(left)))
    r_pad = right + (" " * (right_w - len(right)))
    if not use_color:
        return f"| {l_pad} | {r_pad} |"
    if bg:
        return (
            f"{GREEN}|{RESET}{bg} "
            f"{left_color}{l_pad}{RESET}{bg}"
            f"{DIM} | {RESET}{bg}"
            f"{right_color}{r_pad}{RESET}{bg} "
            f"{RESET}{GREEN}|{RESET}"
        )
    return (
        f"{GREEN}|{RESET} "
        f"{left_color}{l_pad}{RESET}"
        f"{DIM} | {RESET}"
        f"{right_color}{r_pad}{RESET} "
        f"{GREEN}|{RESET}"
    )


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
        return [_bar("=", False), f"| {title}{' ' * gap}{badge} |", _bar("=", False)]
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


def render_timeline(use_color: bool = False) -> str:
    """Hero 4-stage Exam Day to Certified timeline (76x22)."""
    lines = _header(
        "PAA EXAM DAY TO CERTIFIED · 4-STAGE JOURNEY",
        "VERIFIED 2026-11-26",
        use_color,
    )
    lines.extend(
        [
            _row(
                "STAGE 1 | T-7 TO T-0: REGISTER & PRE-FLIGHT ($200 + TAX, NO PREREQS)",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "        | * CM Connect SSO via Google Skills (same login email)",
                WHITE,
                use_color,
            ),
            _row(
                "        | * Exact Romanized legal name = gov photo ID; >=24h changes",
                WHITE,
                use_color,
            ),
            _row(
                "        | * Run Extra 60-Q exam simulations + >=24h OnVUE sys test",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "STAGE 2 | EXAM DAY: PART 1 MCQ & RESULT READING (PEARSON, 2 HOURS)",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "        | * 50-60 scenario Qs (+15m admin); zero breaks; strict NDA",
                WHITE,
                use_color,
            ),
            _row(
                "        | * Provisional screen (no photo!) -> official 7-10 bus days",
                WHITE,
                use_color,
            ),
            _row(
                "        | * Retry: Exam History diagnostics + 14d / 60d / 365d wait",
                AMBER,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "STAGE 3 | AFTER PASSING PART 1: PART 2 HANDS-ON LABS (2-MO WINDOW)",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "        | * Launch: CM Connect -> Schedule / Launch -> Lab Req",
                WHITE,
                use_color,
            ),
            _row(
                "        | * 2 distinct Google Skills labs (<5h est), SAME login",
                WHITE,
                use_color,
            ),
            _row(
                "        | * TRAP: Expired 2-mo window resets BOTH Part 1 & Part 2!",
                BOLD + RED,
                use_color,
                bg=BG_ERR,
            ),
            _bar("-", use_color),
            _row(
                "STAGE 4 | CERTIFIED: CREDLY BADGE & 1-YEAR ACTIVE RENEWAL CYCLE",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "        | * Claim OBI badge (Credly); keep personal+work emails set",
                WHITE,
                use_color,
            ),
            _row(
                "        | * PAA valid 1 yr + Google Skills CE (vs 2-yr / 60d prof)",
                GREEN,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines)


def render_checklist(use_color: bool = False) -> str:
    """Stage 1 & 2: T-7 Pre-Flight + Online (OnVUE) vs Test Center (76x23)."""
    lines = _header(
        "STAGE 1 · T-7 TO T-0 PRE-FLIGHT & MODALITY",
        "VERIFIED 2026-11-26",
        use_color,
    )
    lines.extend(
        [
            _row(
                "[1] T-7 TO T-2: ACCOUNT, ID & EXTRA SIMULATION DRY-RUN",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "    * CM Connect uses Google Skills SSO; set personal primary email",
                WHITE,
                use_color,
            ),
            _row(
                "    * Legal name (Romanized) MUST match valid gov photo ID exactly",
                AMBER,
                use_color,
            ),
            _row(
                "    * Run the Extra 60-Q full exam simulations at strict 2h pace",
                GREEN,
                use_color,
            ),
            _row(
                "    * Reschedule/cancel >=24h ahead (no late fee; no-show forfeits)",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _split_row(
                "[2] ONLINE-PROCTORED (ONVUE)",
                "[3] PEARSON TEST CENTER (ONSITE)",
                left_color=BOLD + CYAN,
                right_color=BOLD + GREEN,
                use_color=use_color,
                bg=BG_CARD,
            ),
            _split_row(
                "  * Sys test + app >=24h prior",
                "  * Arrive >=15m early; 2 IDs",
                left_color=WHITE,
                right_color=WHITE,
                use_color=use_color,
            ),
            _split_row(
                "  * 1 gov photo ID; 1 screen",
                "  * Gov photo ID + signed 2nd ID",
                left_color=WHITE,
                right_color=WHITE,
                use_color=use_color,
            ),
            _split_row(
                "  * Empty desk + room scan",
                "  * Personal items in locker",
                left_color=WHITE,
                right_color=WHITE,
                use_color=use_color,
            ),
            _split_row(
                "  * No paper/pens (Digital",
                "  * Managed PC & wired network",
                left_color=WHITE,
                right_color=BOLD + GREEN,
                use_color=use_color,
            ),
            _split_row(
                "    Whiteboard on screen)",
                "    (zero home Wi-Fi drop risk)",
                left_color=WHITE,
                right_color=GREEN,
                use_color=use_color,
            ),
            _split_row(
                "  * Launch -10m to +20m",
                "  * Same $200+tax fee; switch",
                left_color=WHITE,
                right_color=WHITE,
                use_color=use_color,
            ),
            _split_row(
                "    (check-in ~5-15m; no refund)",
                "    by canceling >=24h prior",
                left_color=AMBER,
                right_color=WHITE,
                use_color=use_color,
            ),
            _bar("-", use_color),
            _row(
                "[4] STRICT EXAM CONDUCT (BOTH MODALITIES)",
                BOLD + RED,
                use_color,
                bg=BG_ERR,
            ),
            _row(
                "    * Zero breaks (medical accom: request 2-4 wks BEFORE booking)",
                WHITE,
                use_color,
            ),
            _row(
                "    * No reading aloud, Print Screen, AI tools, or result photos",
                AMBER,
                use_color,
            ),
            _row(
                "    * NDA: never copy, memorize to share, or post exam content",
                RED,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines)


def render_part2(use_color: bool = False) -> str:
    """Stage 2 & 3: Reading Part 1 Results, Retakes & Part 2 Labs (76x22)."""
    lines = _header(
        "STAGE 2 & 3 · PART 1 RESULTS, RETAKES & PART 2",
        "2-MONTH CLOCK",
        use_color,
    )
    lines.extend(
        [
            _row(
                "[1] READING YOUR PART 1 RESULT (NO NUMERIC PASSING SCORE PUBLISHED)",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "    * Provisional Pass/Fail on screen (DO NOT photograph on cam!)",
                AMBER,
                use_color,
            ),
            _row(
                "    * Daily ingestion: allow 24h to show in CM Connect",
                WHITE,
                use_color,
            ),
            _row(
                "    * Official verified Pass/Fail: 7-10 business days in CM Connect",
                BOLD + GREEN,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "[2] IF RETRYING PART 1 (MAX 4 ATTEMPTS / 2 YRS; FEE EACH ATTEMPT)",
                BOLD + AMBER,
                use_color,
                bg=BG_WARN,
            ),
            _row(
                "    * Read section-level feedback under CM Connect -> Exam History",
                WHITE,
                use_color,
            ),
            _row(
                "    * Map low sections to modules: S1(13) S2(17) S3(33) S4(22) S5(15)",
                CYAN,
                use_color,
            ),
            _row(
                "    * Cooldowns: 14d (1st fail) | 60d (2nd fail) | 365d (3rd fail)",
                BOLD + AMBER,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "[3] PASS -> PART 2 HANDS-ON LABS (STRICT 2-MONTH ELIGIBILITY CLOCK)",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "    * Trigger: Lab Eligibility notice in CM Connect after Part 1",
                WHITE,
                use_color,
            ),
            _row(
                "    * Path: CM Connect -> Schedule / Launch -> PAA Lab Requirement",
                WHITE,
                use_color,
            ),
            _row(
                "    * CRITICAL: Sign in to Google Skills with SAME CM Connect login",
                BOLD + AMBER,
                use_color,
                bg=BG_WARN,
            ),
            _row(
                "    * Scope: 2 distinct scenario labs (beta est <5h total)",
                WHITE,
                use_color,
            ),
            _row(
                "    * EXPIRY PENALTY: Missed 2-mo window -> retake BOTH Part 1 & 2!",
                BOLD + RED,
                use_color,
                bg=BG_ERR,
            ),
            _row(
                "    * Habits: Book lab slot Week 1; verify every resource/output",
                GREEN,
                use_color,
            ),
            _row(
                "      against the lab brief BEFORE clicking End Lab.",
                GREEN,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines)


def render_recert(use_color: bool = False) -> str:
    """Stage 4: Credly Wallet, 1-Yr PAA Validity & Renewal Cycle (76x22)."""
    lines = _header(
        "STAGE 4 · CREDLY BADGE, 1-YEAR VALIDITY & CE",
        "ACTIVE RENEWAL",
        use_color,
    )
    lines.extend(
        [
            _row(
                "[1] CLAIM & VERIFY YOUR CREDENTIAL (CREDLY DIGITAL WALLET)",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "    * Claim from Credly's badge email + CM Connect benefits hub",
                WHITE,
                use_color,
            ),
            _row(
                "    * Open Badge (OBI) standard: real-time verification & LinkedIn",
                GREEN,
                use_color,
            ),
            _row(
                "    * Keep personal primary + recovery email set in CM Connect",
                WHITE,
                use_color,
            ),
            _row(
                "    * Partners: add Work email (Profile -> Professional Affiliation)",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "[2] VALIDITY & RENEWAL: PAA (1 YR) VS OTHER GCP PRO CERTS (2 YRS)",
                BOLD + AMBER,
                use_color,
                bg=BG_WARN,
            ),
            _row(
                "    * PAA validity: 1 YEAR (fast-moving agentic tooling) paired",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "      with a Google Skills Continuous Education (CE) path",
                GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "    * CE setup: Google Skills -> Certifications tile -> allow data",
                WHITE,
                use_color,
            ),
            _row(
                "      sharing with CM Connect -> click Renew before expiry",
                WHITE,
                use_color,
            ),
            _row(
                "    * Other GCP Prof certs: 2-yr validity, 60d pre-expiry exam",
                CYAN,
                use_color,
            ),
            _row(
                "      window, 30d post-inactive grace (keeps Series ID), 50% code",
                CYAN,
                use_color,
            ),
            _row(
                "    * RULE: NEVER retake the same exam before renewal window opens!",
                BOLD + RED,
                use_color,
                bg=BG_ERR,
            ),
            _bar("-", use_color),
            _row(
                "[3] STAY CURRENT AFTER PASSING",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "    * Track ADK, Agent Platform, Model Armor & Gateway releases",
                WHITE,
                use_color,
            ),
            _row(
                "    * Build one small real agentic workflow each quarter",
                WHITE,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines)


def render_all(use_color: bool = False) -> str:
    """Compact all-in-one 4-stage Exam Day dashboard (strictly <= 76x24)."""
    lines = _header(
        "PAA EXAM DAY & AFTER · MASTER COMPANION",
        "VERIFIED 2026-11-26",
        use_color,
    )
    lines.extend(
        [
            _row(
                "1. PRE-FLIGHT  | Fee $200+tax; CM Connect = Google Skills SSO",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "   (T-7 -> T-0)| Romanized legal name = photo ID; >=24h free change",
                WHITE,
                use_color,
            ),
            _row(
                "               | Extra 60-Q simulations dry-run; >=24h OnVUE test",
                WHITE,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "2. PART 1 DAY  | Pearson 2h (50-60 Qs, +15m admin); zero breaks/NDA",
                BOLD + CYAN,
                use_color,
                bg=BG_CARD,
            ),
            _row(
                "   (ONLINE VS  | OnVUE: 1 ID, 1 screen, empty desk, Digital Board",
                WHITE,
                use_color,
            ),
            _row(
                "    ONSITE)    | Center: >=15m early, 2 IDs, locker, wired network",
                GREEN,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "3. RESULTS &   | Provisional (no photo!) -> 7-10 bus days official",
                BOLD + AMBER,
                use_color,
                bg=BG_WARN,
            ),
            _row(
                "   RETAKES     | No numeric score; Exam History diagnostics on fail",
                WHITE,
                use_color,
            ),
            _row(
                "               | Cooldowns: 14d -> 60d -> 365d (max 4 in 2 years)",
                AMBER,
                use_color,
            ),
            _bar("-", use_color),
            _row(
                "4. PART 2 LABS | 2-MONTH window from Lab Eligibility notice!",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "   (GOOGLE     | CM Connect -> Schedule/Launch -> Lab Requirement",
                WHITE,
                use_color,
            ),
            _row(
                "    SKILLS)    | 2 distinct labs (<5h est), SAME login; expiry",
                WHITE,
                use_color,
            ),
            _row(
                "               | forces retaking BOTH Part 1 and Part 2!",
                BOLD + RED,
                use_color,
                bg=BG_ERR,
            ),
            _bar("-", use_color),
            _row(
                "5. ACTIVE CERT | Credly OBI badge; PAA valid 1 YR + Google Skills CE",
                BOLD + GREEN,
                use_color,
                bg=BG_OK,
            ),
            _row(
                "   & NEXT STEP | (vs 2-yr / 60d window on other GCP Prof certs)",
                CYAN,
                use_color,
            ),
            _row(
                "               | NEXT: Take the Extra full 60-Q exam simulations!",
                BOLD + WHITE,
                use_color,
            ),
            _bar("=", use_color),
        ]
    )
    return "\n".join(lines)


STEP_RENDERERS = {
    "timeline": render_timeline,
    "checklist": render_checklist,
    "part2": render_part2,
    "recert": render_recert,
    "all": render_all,
}


def check_all_layouts() -> tuple[int, int, int]:
    """Verify every rendered screen fits <= MAX_COLS x MAX_ROWS with 0 wraps."""
    max_w = 0
    max_h = 0
    errors: list[str] = []
    for name, fn in STEP_RENDERERS.items():
        for colored in (False, True):
            lines = fn(use_color=colored).splitlines()
            h = len(lines)
            max_h = max(max_h, h)
            if h > MAX_ROWS:
                errors.append(f"{name} (color={colored}): height {h} > {MAX_ROWS}")
            for idx, line in enumerate(lines, start=1):
                w = len(strip_ansi(line))
                max_w = max(max_w, w)
                if w > MAX_COLS:
                    errors.append(
                        f"{name} (color={colored}) L{idx}: width {w} > {MAX_COLS}"
                    )
    if errors:
        raise ValueError("Layout check failed:\n" + "\n".join(errors))
    return len(STEP_RENDERERS), max_w, max_h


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Google Cloud Professional Agentic Architect: "
            "Exam Day & Post-Exam Companion CLI."
        )
    )
    parser.add_argument(
        "--step",
        choices=tuple(STEP_RENDERERS.keys()),
        default="timeline",
        help="Stage view to display (timeline, checklist, part2, recert, all).",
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

    use_color = args.color or (sys.stdout.isatty() and not args.no_color)
    hide = args.hide_cursor or sys.stdout.isatty()
    wait_mode = (
        (args.wait or os.environ.get("CHECKLIST_WAIT") == "1")
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and args.step != "all"
    )

    with hidden_cursor(hide):
        output = STEP_RENDERERS[args.step](use_color=use_color)
        if wait_mode:
            display_frame(output.splitlines(), clear=not args.no_clear, center=True)
            _read_key()
            return 0
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
