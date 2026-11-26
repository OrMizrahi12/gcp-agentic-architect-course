#!/usr/bin/env python3
"""Interactive terminal exam drill runner for Lesson L5.11:
Google Cloud Certified Professional Agentic Architect — Section 3.2
(Enterprise Knowledge, Retrieval, Agent Identity, MCP, Connectors & Registry).

Designed for a maximized 22 pt DejaVu Sans Mono terminal at 1920x1080:
- Hard width ceiling: <= 76 visible columns (0 wrapped lines).
- Hard height ceiling: <= 24 rows per screen frame (0 scrolling/clipping).
- High-contrast dark palette tuned for widescreen terminal and mobile legibility.

Modes:
  Interactive (default):
      python3 work/section3_2_drill.py
      Keys: Enter/Space = next | b = back | 1-5 = Q | s = scorecard | q = quit

  Automated preview + strict layout check:
      python3 work/section3_2_drill.py --check-layout
      python3 work/section3_2_drill.py --auto-preview --delay 0.05 --check-layout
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
        guide="3.2",
        trap_tag="TRAP 1: AGENT RETRIEVAL VS VS 1.0, RAG & MEMORY",
        title="Hybrid Retrieval & Reranking",
        scenario=(
            "Meridian Retail needs exact SKU matching AND semantic paraphrase "
            "search over structured product JSON with auto-embeddings, native "
            "RRF + reranking, and zero serving-VM management."
        ),
        constraint=(
            "JSON + exact SKU/semantic hybrid (RRF + rerank) + auto-embed + 0 VMs"
        ),
        options=(
            Option(
                "A",
                "RAG Engine Serverless (us-central1) with RagManagedVertexVS.",
                "TRAP 1: Serverless VS 2.0 lacks sparse/hybrid fields & no CMEK.",
            ),
            Option(
                "B",
                "Vector Search 1.0 (MatchingEngineIndex) on e2-standard-2 VMs.",
                "Always-on VMs (~$68+/mo/node) & bare IDs only (needs payload DB).",
            ),
            Option(
                "C",
                "Agent Retrieval (Collection, gemini-embedding-2, RRF+Ranker).",
                "",
            ),
            Option(
                "D",
                "Load the 200K product JSON catalog into Memory Bank scopes.",
                "Memory Bank stores evolving user facts only, NEVER doc catalogs.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Unified JSON+vectors, auto-L2 MRL, RRF+VertexRanker (enable Discovery Engine API)."
        ),
        doc_ref="docs.cloud.google.com/.../vector-search-2 & .../embeddings",
    ),
    DrillQuestion(
        number=2,
        guide="3.2",
        trap_tag="TRAP 2: ACID SQL JOINS, AGENT SEARCH & SINGLE-TOOL",
        title="Relational ACID vs Agent Search",
        scenario=(
            "Kestrel Dispatch searches packaging specs in its existing Cloud SQL "
            "PostgreSQL DB and must filter live stock > 0 and tenant rows in "
            "one atomic ACID query alongside two function tools."
        ),
        constraint=(
            "Single-SQL ACID join (stock > 0 + tenant) in PG + multi-tool ADK"
        ),
        options=(
            Option(
                "A",
                "Cloud SQL pgvector (or AlloyDB ScaNN) single-SQL join + tool.",
                "",
            ),
            Option(
                "B",
                "Sync rows periodically into Agent Search (Vertex AI Search).",
                "TRAP 2: Agent Search fits SharePoint/Confluence ACLs, not ACID.",
            ),
            Option(
                "C",
                "Attach VertexAiRagRetrieval directly beside the two ADK tools.",
                "Decouples stock ACID & hits single-tool limit (wrap AgentTool).",
            ),
            Option(
                "D",
                "Store live warehouse inventory SKUs inside Memory Bank scopes.",
                "Memory Bank is for evolving per-user facts, not live inventory.",
            ),
        ),
        elim_order=("B", "C", "D"),
        correct="A",
        correct_why=(
            "pgvector/AlloyDB ScaNN joins vectors + stock > 0 atomically; Agent Search = SaaS ACLs."
        ),
        doc_ref="docs.cloud.google.com/sql/.../vector-embeddings & adk.dev/...",
    ),
    DrillQuestion(
        number=3,
        guide="3.2",
        trap_tag="TRAP 3: REDEPLOY NEW ID, PREFIX & LEGACY GCS ROLES",
        title="Agent Identity & Redeploy 403",
        scenario=(
            "Kestrel deletes and redeploys its Dispatch Agent Runtime instance "
            "(Agent Identity on) with the same name in an orgless project. It "
            "instantly gets 403 reading its GCS policy bucket."
        ),
        constraint=(
            "Delete+redeploy minted new ID (orgless OK) -> 403 until rebound"
        ),
        options=(
            Option(
                "A",
                "Blame the missing Org and revert to the shared Service Account.",
                "Agent Identity works orgless (proj-NUM); only PAB needs an Org.",
            ),
            Option(
                "B",
                "Bind objectViewer to principal://<new effectiveIdentity>; prune.",
                "",
            ),
            Option(
                "C",
                "Bind --member=\"<spec.effectiveIdentity>\" without principal://.",
                "TRAP 3: spec.effectiveIdentity omits principal:// -> IAM fails.",
            ),
            Option(
                "D",
                "Grant roles/storage.legacyBucketReader to the new agent ID.",
                "Legacy GCS bucket roles are rejected for Agent Identities.",
            ),
        ),
        elim_order=("A", "C", "D"),
        correct="B",
        correct_why=(
            "Delete+redeploy mints a new ID (PATCH keeps it); prepend principal:// & remove orphan."
        ),
        doc_ref="docs.cloud.google.com/.../scale/runtime/agent-identity",
    ),
    DrillQuestion(
        number=4,
        guide="3.2",
        trap_tag="TRAP 4: TOOLBOX $1 SQL, OIDC ID TOKEN & INGRESS",
        title="MCP Toolbox vs Custom Cloud Run",
        scenario=(
            "Kestrel's 20-replica ADK fleet needs curated, SQLi-safe Cloud SQL "
            "order queries (pooled + OIDC user params) AND an internal custom "
            "Customs MCP API hosted privately."
        ),
        constraint=(
            "Curated $1 SQL + DB pool + private stateless custom MCP + OIDC ID"
        ),
        options=(
            Option(
                "A",
                "Managed Cloud SQL MCP + host the custom MCP on Agent Runtime.",
                "TRAP 4: Managed MCP = raw SQL/admin; Agent Runtime != custom MCP.",
            ),
            Option(
                "B",
                "Stateful SSE Cloud Run Job + OAuth2 access token auth header.",
                "Services only (not Jobs), stateless HTTP; access token -> 401.",
            ),
            Option(
                "C",
                "MCP Toolbox ($1 SQL/OIDC) + stateless Cloud Run MCP + ID token.",
                "",
            ),
            Option(
                "D",
                "Cloud Run --ingress=internal + laptop proxy + allowedMCPServices.",
                "Internal=404 (proxy fails outside VPC); org policy deprecated.",
            ),
        ),
        elim_order=("A", "B", "D"),
        correct="C",
        correct_why=(
            "Toolbox pools $1 SQL+OIDC; Cloud Run Service uses fastmcp stateless HTTP + OIDC ID token."
        ),
        doc_ref="mcp-toolbox.dev & docs.cloud.google.com/run/docs/host-mcp-servers",
    ),
    DrillQuestion(
        number=5,
        guide="3.2",
        trap_tag="TRAP 5: CONNECTOR ROLE, APIGEE & GLOBAL REGISTRY",
        title="SaaS, Apigee & Agent Registry",
        scenario=(
            "Helios Freight needs managed OAuth for Salesforce and SAP, central "
            "per-tool MCP quotas and spike arrest, and one central catalog to "
            "resolve MCP servers & A2A agents dynamically."
        ),
        constraint=(
            "Prebuilt SaaS OAuth + per-tool quotas + 1 catalog (no hardcoding)"
        ),
        options=(
            Option(
                "A",
                "ApplicationIntegrationToolset (.integrationInvoker) + Skill Reg.",
                "TRAP 5: Needs .integrationEditor (403); Skill Reg = SKILL.md ZIP.",
            ),
            Option(
                "B",
                "Query us-central1 Registry for GCP MCPs + grant registry .admin.",
                "GCP MCPs live in global only; agents get .viewer + invoke role.",
            ),
            Option(
                "C",
                "Put SaaS creds in OpenAPIToolset; rely on MCP alone for quotas.",
                "MCP is a protocol, not an API mgmt gateway (no central quotas).",
            ),
            Option(
                "D",
                "Integration Connectors + Apigee MCP Proxy/Hub + Agent Registry.",
                "",
            ),
        ),
        elim_order=("A", "B", "C"),
        correct="D",
        correct_why=(
            "Connectors (.integrationEditor) + Apigee <ParsePayload> + $0 Registry (.viewer+invoke)."
        ),
        doc_ref="docs.cloud.google.com/agent-registry & .../apigee-mcp-overview",
    ),
)

FIVE_TRAPS: tuple[tuple[str, str], ...] = (
    ("Trap 1", "Agent Retrieval != VS 1.0 VMs; RAG Serverless lacks sparse/CMEK"),
    ("Trap 2", "SQL pgvector = ACID joins; Agent Search = ACLs; RAG = 1-tool cap"),
    ("Trap 3", "Redeploy = new Agent ID (403); prepend principal://; no legacy"),
    ("Trap 4", "Toolbox pools $1 SQL; Cloud Run MCP = OIDC ID (access -> 401)"),
    ("Trap 5", "Connectors .integrationEditor; Apigee quotas; Registry global"),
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
    """Final completed scorecard frame (also used as L5.11 final_result)."""
    lines: list[str] = []
    lines.append(box_top("SECTION 3.2 EXAM DRILL · SCORECARD", "5 / 5 VERIFIED"))
    lines.append(
        box_row(
            f"{BOLD}{GREEN}RESULT: 5 / 5 ORIGINAL SECTION 3.2 SCENARIOS SOLVED BY ELIMINATION{RESET}",
            bg=BG_OK,
        )
    )
    lines.append(
        box_row(
            f"{WHITE}Verified key: Q1=C · Q2=A · Q3=B · Q4=C · Q5=D (Checked 2026-11-26){RESET}"
        )
    )
    lines.append(box_mid("THREE-PILLAR SECTION 3.2 ELIMINATION GRID"))
    lines.append(
        box_row(
            f"{CYAN}P1 Knowledge/Retrieval | P2 Identity/IAM | P3 MCP/Connectors/Registry{RESET}"
        )
    )
    lines.append(
        box_row(
            f"{CYAN}Lock the deciding pillar first -> eliminate traps before SDK syntax{RESET}"
        )
    )
    lines.append(box_mid("FIVE NAMED SECTION 3.2 EXAM TRAPS"))
    for label, summary in FIVE_TRAPS:
        lines.append(box_row(f"{BOLD}{AMBER}{label}:{RESET} {WHITE}{summary}{RESET}"))
    lines.append(box_mid("STUDENT KIT CHEATSHEET"))
    lines.append(
        box_row(
            f"{GREEN}Saved:{RESET} {WHITE}work/section3-2-elimination-sheet.md{RESET} {MUTED}(grid + rubric){RESET}"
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
        description="Section 3.2 Interactive Exam Drill Runner (L5.11)"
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
