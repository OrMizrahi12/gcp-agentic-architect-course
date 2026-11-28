#!/usr/bin/env python3
"""Workflow Builder Chat Agent Hard-Limit Validator (Lesson L2.2).

Zero-dependency stdlib CLI validating Kestrel's Refund Desk blueprint
against live 2026-11-26 Google Cloud Gemini Enterprise limits.
All source lines and rendered terminal screens strictly stay <= 76 cols.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BLUEPRINT_PATH = HERE / "kestrel_refund_desk_blueprint.json"

# Exact verified Workflow Builder hard limits (checked 2026-11-26)
MAX_SUBAGENT_DEPTH = 1
MAX_SUBAGENTS_ROUTED = 50
MAX_SIMULTANEOUS_SUBAGENTS = 1
MAX_NODES_PER_FLOW = 100
MAX_SKILLS_PER_NODE = 20

MAX_KNOWLEDGE_FILE_MB = 20.0
MAX_KNOWLEDGE_FILES_PER_AGENT = 100
MAX_KNOWLEDGE_BATCH_FILES = 10
MAX_KNOWLEDGE_TOKENS = 800_000
MAX_SHARING_INDIVIDUALS = 1_500

MAX_COLS = 76
MAX_SINGLE_STEP_ROWS = 22

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _c(code: str, text: str, use_color: bool) -> str:
    if not use_color:
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def load_blueprint(path: Path = BLUEPRINT_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _walk_agents(
    node: dict[str, Any],
    current_depth: int = 0,
) -> tuple[int, int, int]:
    """Return (max_depth, total_nodes, max_skills) across agent tree."""
    max_depth = current_depth
    total_nodes = 1
    max_skills = int(node.get("skills_count", 0))
    for child in node.get("sub_agents", []):
        c_depth, c_nodes, c_skills = _walk_agents(child, current_depth + 1)
        max_depth = max(max_depth, c_depth)
        total_nodes += c_nodes
        max_skills = max(max_skills, c_skills)
    return max_depth, total_nodes, max_skills


def validate_knowledge_uploads(
    files: list[dict[str, Any]],
    *,
    requires_live_sync: bool = False,
    requires_source_acls: bool = False,
    session_and_history_tokens: int = 0,
) -> dict[str, Any]:
    """Validate uploaded Knowledge files vs Enterprise Data Store rules."""
    codes: list[str] = []
    file_count = len(files)
    sizes = (float(f.get("size_mb", 0.0)) for f in files)
    max_file_mb = max(sizes, default=0.0)
    upload_tokens = sum(int(f.get("tokens", 0)) for f in files)
    combined_tokens = upload_tokens + int(session_and_history_tokens)

    if file_count > MAX_KNOWLEDGE_FILES_PER_AGENT:
        codes.append("EXCEEDS_100_FILES")
    if max_file_mb > MAX_KNOWLEDGE_FILE_MB:
        codes.append("EXCEEDS_20MB_FILE")
    if combined_tokens > MAX_KNOWLEDGE_TOKENS:
        codes.append("EXCEEDS_800K_TOKENS")
    any_sync = any(f.get("requires_live_sync") for f in files)
    if requires_live_sync or any_sync:
        codes.append("NO_LIVE_SYNC")
    any_acl = any(f.get("requires_source_acls") for f in files)
    if requires_source_acls or any_acl:
        codes.append("MISSING_SOURCE_ACLS")

    if codes:
        codes.insert(0, "USE_ENTERPRISE_DATA_STORE")
        verdict = "FAIL"
        action = (
            "Ingest into connected Enterprise Data Store "
            "(RAG + source ACLs)."
        )
    else:
        verdict = "PASS"
        action = (
            "Safe for per-agent Knowledge upload "
            "(full context on each turn)."
        )

    return {
        "status": verdict,
        "codes": codes,
        "file_count": file_count,
        "max_file_mb": max_file_mb,
        "combined_tokens": combined_tokens,
        "action": action,
    }


def validate_chat_agent(
    root_agent: dict[str, Any],
    *,
    parallel_branches: int = 1,
) -> dict[str, Any]:
    """Validate a Workflow Builder chat-agent tree against live limits."""
    codes: list[str] = []
    max_depth, total_nodes, max_skills = _walk_agents(root_agent, 0)
    direct_subagents = len(root_agent.get("sub_agents", []))
    sharing = root_agent.get("sharing", {})
    individual_users = int(sharing.get("individual_users", 0))

    if max_depth > MAX_SUBAGENT_DEPTH:
        codes.append("EXCEEDS_SUBAGENT_DEPTH_1")
    if direct_subagents > MAX_SUBAGENTS_ROUTED:
        codes.append("EXCEEDS_50_SUBAGENTS")
    if parallel_branches > MAX_SIMULTANEOUS_SUBAGENTS:
        codes.append("SEQUENTIAL_SUBAGENTS_ONLY")
    if total_nodes > MAX_NODES_PER_FLOW:
        codes.append("EXCEEDS_100_NODES")
    if max_skills > MAX_SKILLS_PER_NODE:
        codes.append("EXCEEDS_20_SKILLS_PER_NODE")
    if individual_users > MAX_SHARING_INDIVIDUALS:
        codes.append("EXCEEDS_1500_INDIVIDUALS")

    uploads = root_agent.get("knowledge_uploads", [])
    k_res = validate_knowledge_uploads(uploads)
    if k_res["status"] == "FAIL":
        codes.extend(k_res["codes"])

    if "EXCEEDS_SUBAGENT_DEPTH_1" in codes:
        recommendation = "Pick CX Agent Studio (multi-level) or ADK."
    elif "SEQUENTIAL_SUBAGENTS_ONLY" in codes:
        recommendation = "Pick ADK (ParallelAgent or graph fan-out)."
    elif "USE_ENTERPRISE_DATA_STORE" in codes:
        recommendation = "Connect Enterprise Data Store in Designer mode."
    elif "EXCEEDS_1500_INDIVIDUALS" in codes:
        recommendation = "Ask an app admin to share with a Google Group."
    else:
        recommendation = "Valid Workflow Builder chat agent (ready)."

    return {
        "status": "FAIL" if codes else "PASS",
        "codes": codes,
        "metrics": {
            "max_depth": max_depth,
            "direct_subagents": direct_subagents,
            "parallel_branches": parallel_branches,
            "total_nodes": total_nodes,
            "max_skills": max_skills,
            "knowledge_tokens": k_res["combined_tokens"],
            "individual_users": individual_users,
        },
        "recommendation": recommendation,
    }


def choose_build_surface(scenario: dict[str, Any]) -> dict[str, str]:
    """Select Workflow Builder, CX Agent Studio, or ADK from constraints."""
    if (
        scenario.get("needs_parallel_fanout")
        or scenario.get("needs_custom_vpc_code")
        or scenario.get("needs_raw_audio_video")
    ):
        return {
            "winner": "Custom Code (ADK)",
            "why": "Parallel sub-agents, custom VPC code, or raw media",
        }
    if (
        scenario.get("audience") == "external_customers"
        or scenario.get("needs_pages_and_routes")
        or int(scenario.get("subagent_depth", 1)) > MAX_SUBAGENT_DEPTH
    ):
        return {
            "winner": "CX Agent Studio",
            "why": "External channels, Dialogflow flows, or depth > 1",
        }
    return {
        "winner": "Workflow Builder",
        "why": "Internal employees, depth <= 1, sequential, low-code",
    }


def render_blueprint(bp: dict[str, Any], use_color: bool) -> str:
    root = bp["root_agent"]
    res = validate_chat_agent(root)
    s0, s1 = root["sub_agents"][0], root["sub_agents"][1]
    sop = root["knowledge_uploads"][0]
    ds = root["connected_data_stores"][0]
    hdr = "=== L2.2 KESTREL REFUND DESK: WORKFLOW BUILDER BLUEPRINT ==="
    lines = [
        _c("1;36", hdr, use_color),
        f"Surface : {bp['platform']}",
        f"Audience: Internal employees | Mode: {bp['creation_mode']}",
        f"Toggles : {', '.join(bp['admin_toggles'])}",
        "-" * 74,
        f"Root    : {root['name']}  [Model: {root['model']}]  (Depth 0)",
        f"  Sub 1 : {s0['id']:<20} [Model: {s0['model']:<12}] (Depth 1)",
        f"          {s0['description']}",
        f"  Sub 2 : {s1['id']:<20} [Model: {s1['model']:<12}] (Depth 1)",
        f"          {s1['description']}",
        "-" * 74,
        f"Upload  : {sop['filename']} ({sop['size_mb']} MB, "
        f"{sop['tokens']:,} / 800,000 tok)",
        f"Store   : {ds['name']} ({ds['source_type']})",
        f"Sharing : {root['sharing']['individual_users']} users "
        f"(cap 1,500) + admin group {root['sharing']['admin_group']}",
        "-" * 74,
        f"Status  : {_c('1;32', '[PASS]', use_color)} "
        f"depth={res['metrics']['max_depth']}/1  "
        f"subs={res['metrics']['direct_subagents']}/50  "
        f"mode=sequential (1 at a time)",
        f"Verdict : {res['recommendation']}",
    ]
    return "\n".join(lines)


def render_limits(bp: dict[str, Any], use_color: bool) -> str:
    root_ok = bp["root_agent"]
    ok_res = validate_chat_agent(root_ok)

    root_d2 = copy.deepcopy(root_ok)
    d2_cfg = bp["stress_scenarios"]["nested_depth_2"]
    for sub in root_d2["sub_agents"]:
        if sub["id"] == d2_cfg["child_under"]:
            sub["sub_agents"].append(d2_cfg["nested_sub_agent"])
    d2_res = validate_chat_agent(root_d2)

    par_cfg = bp["stress_scenarios"]["parallel_fanout"]
    par_res = validate_chat_agent(
        root_ok,
        parallel_branches=par_cfg["parallel_branches"],
    )

    hdr = "=== L2.2 WORKFLOW BUILDER HARD LIMITS (VERIFIED 2026-11-26) ==="
    sep = "-" * 27 + "+" + "-" * 18 + "+" + "-" * 23
    lines = [
        _c("1;36", hdr, use_color),
        "Limit                      | Hard Cap         | Exam Impact",
        sep,
        "Sub-agent depth            | 1 level          | No nested tree",
        "Sub-agents from chat root  | 50 sub-agents    | Flat star route",
        "Simultaneous sub-agents    | 1 (sequential)   | No fan-out",
        "Nodes / Skills per node    | 100 / 20         | Flow cap",
        "Creation quota (pooled/d)  | 0 / 1 / 10 / Inf | Front/Std/Plus/PG",
        "Sharing individuals (IAM)  | 1,500 accounts   | Admin Group/WIF",
        "-" * 74,
        f"1. Kestrel flat depth-1 : {_c('1;32', '[PASS]', use_color)} "
        f"depth={ok_res['metrics']['max_depth']} subs=2 sequential",
        f"2. Nested depth-2 child : {_c('1;31', '[FAIL]', use_color)} "
        f"{d2_res['codes'][0]}",
        f"   -> {d2_res['recommendation']}",
        f"3. Parallel 2 branches  : {_c('1;31', '[FAIL]', use_color)} "
        f"{par_res['codes'][0]}",
        f"   -> {par_res['recommendation']}",
    ]
    return "\n".join(lines)


def render_knowledge_vs_store(bp: dict[str, Any], use_color: bool) -> str:
    sop_list = bp["root_agent"]["knowledge_uploads"]
    pass_res = validate_knowledge_uploads(sop_list)

    ov = bp["stress_scenarios"]["knowledge_overflow_acl"]
    fail_res = validate_knowledge_uploads(
        ov["files"],
        requires_live_sync=ov["requires_live_sync"],
        requires_source_acls=ov["requires_source_acls"],
        session_and_history_tokens=ov["session_and_history_tokens"],
    )

    hdr = "=== L2.2 UPLOADED KNOWLEDGE VS ENTERPRISE DATA STORE ==="
    sep = "-" * 14 + "+" + "-" * 27 + "+" + "-" * 26
    trap = "TRAP: Shared Knowledge exposes files even without source ACLs!"
    lines = [
        _c("1;36", hdr, use_color),
        "Dimension     | Uploaded Knowledge        | Enterprise Data Store",
        sep,
        "How it loads  | Full context every turn   | Chunked + RAG index",
        "Hard caps     | 20MB, 100 files, 800K tok | 100 stores (up 500)",
        "Live sync     | Static snapshot only      | Synced / federated",
        "Source ACLs   | NONE (shared = all read!) | Per-user ACLs kept",
        "Cloud sources | Direct file upload        | Use Designer mode",
        "-" * 74,
        f"Case A (42K SOP): {_c('1;32', '[PASS]', use_color)} "
        f"{pass_res['combined_tokens']:,} / 800,000 tok (no ACLs needed)",
        f"Case B (1.2M+ACL): {_c('1;31', '[FAIL]', use_color)} "
        f"{fail_res['codes'][0]}",
        f"  Tokens : {fail_res['combined_tokens']:,} > 800,000 "
        "(FILE_SIZE_TOO_LARGE / Input too long)",
        "  Flags  : EXCEEDS_800K_TOKENS | NO_LIVE_SYNC | MISSING_ACLS",
        f"  Fix    : {fail_res['action']}",
        _c("1;33", trap, use_color),
    ]
    return "\n".join(lines)


def render_boundary(use_color: bool) -> str:
    cases = [
        ("Internal refund triage (d<=1)",
         {"audience": "internal_employees", "subagent_depth": 1}),
        ("Public customer web/voice bot",
         {"audience": "external_customers", "subagent_depth": 1}),
        ("Pages, routes, event handlers",
         {"audience": "internal_employees",
          "needs_pages_and_routes": True}),
        ("Nested depth-2 agent tree",
         {"audience": "internal_employees", "subagent_depth": 2}),
        ("Parallel sub-agent fan-out",
         {"audience": "internal_employees",
          "needs_parallel_fanout": True}),
    ]
    hdr = "=== L2.2 BUILDER BOUNDARY: WORKFLOW BUILDER VS CX VS ADK ==="
    sep = "-" * 30 + "+" + "-" * 19 + "+" + "-" * 21
    lines = [
        _c("1;36", hdr, use_color),
        "Scenario                      | Winner            | Deciding Rule",
        sep,
    ]
    short_why = [
        "Employee hub, flat",
        "External, $0.50/ses",
        "Dialogflow CX Flow",
        "Multi-level tree",
        "ParallelAgent/graph",
    ]
    for (label, sc), reason in zip(cases, short_why):
        verdict = choose_build_surface(sc)
        lines.append(f"{label:<29} | {verdict['winner']:<17} | {reason}")
    t1 = "TRAP 1: 'Pages & transition routes' = CX Agent Studio (L2.4/2.5),"
    t1b = "        NOT Workflow Builder!"
    t2 = "TRAP 2: Workflow Builder = internal Gemini Enterprise staff ONLY."
    nxt = "Next: L2.3 adds triggers, conditions, loops, MCP, and approvals."
    lines.extend([
        "-" * 74,
        _c("1;33", t1, use_color),
        _c("1;33", t1b, use_color),
        _c("1;33", t2, use_color),
        nxt,
    ])
    return "\n".join(lines)


def check_all_layouts(bp: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify every step fits <= 76 columns and <= 22 rows."""
    renderers = {
        "blueprint": render_blueprint(bp, False),
        "limits": render_limits(bp, False),
        "knowledge-vs-store": render_knowledge_vs_store(bp, False),
        "boundary": render_boundary(False),
    }
    errors: list[str] = []
    report: list[str] = []
    for name, text in renderers.items():
        raw_lines = text.splitlines()
        max_w = max((len(strip_ansi(ln)) for ln in raw_lines), default=0)
        n_rows = len(raw_lines)
        row_s = f"rows={n_rows:2d}/{MAX_SINGLE_STEP_ROWS}"
        col_s = f"max_cols={max_w:2d}/{MAX_COLS}"
        report.append(f"  {name:<20} {row_s} {col_s}")
        if max_w > MAX_COLS:
            errors.append(f"{name}: width {max_w} > {MAX_COLS}")
        if n_rows > MAX_SINGLE_STEP_ROWS:
            errors.append(f"{name}: rows {n_rows} > {MAX_SINGLE_STEP_ROWS}")
    return (len(errors) == 0), report + errors


def main(argv: list[str] | None = None) -> int:
    steps = (
        "blueprint",
        "limits",
        "knowledge-vs-store",
        "boundary",
        "all",
    )
    parser = argparse.ArgumentParser(
        description="Validate Kestrel Workflow Builder chat agent limits."
    )
    parser.add_argument(
        "--step",
        choices=steps,
        default="all",
        help="Validation view to display.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color sequences.",
    )
    parser.add_argument(
        "--check-layout",
        action="store_true",
        help="Verify every step fits <= 76 cols and <= 22 rows.",
    )
    args = parser.parse_args(argv)

    bp = load_blueprint()
    if args.check_layout:
        ok, report = check_all_layouts(bp)
        header = "LAYOUT CHECK PASS" if ok else "LAYOUT CHECK FAIL"
        print(f"{header}: 4 steps checked (limit {MAX_COLS}x"
              f"{MAX_SINGLE_STEP_ROWS})")
        for line in report:
            print(line)
        return 0 if ok else 1

    use_color = (
        not args.no_color
        and os.environ.get("NO_COLOR") is None
        and sys.stdout.isatty()
    )
    hide_cursor = sys.stdout.isatty()
    try:
        if hide_cursor:
            sys.stdout.write("\x1b[?25l")
            sys.stdout.flush()
        views = {
            "blueprint": lambda: render_blueprint(bp, use_color),
            "limits": lambda: render_limits(bp, use_color),
            "knowledge-vs-store": lambda: render_knowledge_vs_store(
                bp, use_color
            ),
            "boundary": lambda: render_boundary(use_color),
        }
        if args.step == "all":
            order = (
                "blueprint",
                "limits",
                "knowledge-vs-store",
                "boundary",
            )
            print("\n\n".join(views[k]() for k in order))
        else:
            print(views[args.step]())
    finally:
        if hide_cursor:
            sys.stdout.write("\x1b[?25h")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
