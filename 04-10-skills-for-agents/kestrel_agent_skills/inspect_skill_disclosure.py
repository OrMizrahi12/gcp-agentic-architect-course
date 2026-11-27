#!/usr/bin/env python3
"""Inspect ADK SkillToolset L1 -> L2 -> L3 progressive disclosure.

Modes:
  --inspect-levels  Offline token/byte breakdown across L1, L2, and L3
                    (zero API calls, works with or without google-adk).
  --live            Run a live ADK Runner refund turn against Gemini and
                    trace L1 metadata, L2 load_skill, and L3 resource loads.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import textwrap
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
SKILLS_DIR = BASE_DIR / "skills"
WIDTH = 74
DEFAULT_PROMPT = (
    "Parcel KC-88412 arrived late due to a hub sorting failure and the "
    "customer is asking for a refund under our SLA exceptions. Check "
    "the parcel and return the exact exception code and approved cap."
)


def parse_skill_folder_stdlib(skill_dir: Path) -> dict[str, Any]:
    """Parse an Agent Skills folder using stdlib only."""
    skill_md = skill_dir / "SKILL.md"
    raw = skill_md.read_text(encoding="utf-8")
    match = re.match(
        r"\A---[ \t]*\r?\n(.*?)^---[ \t]*\r?$(.*)\Z",
        raw,
        re.DOTALL | re.MULTILINE,
    )
    if not match:
        raise ValueError(f"Invalid YAML frontmatter in {skill_md}")
    fm_text, body = match.group(1), match.group(2).strip()
    fm = _parse_simple_yaml(fm_text)

    refs: dict[str, str] = {}
    ref_dir = skill_dir / "references"
    if ref_dir.is_dir():
        for p in sorted(ref_dir.rglob("*")):
            if p.is_file():
                rel = p.relative_to(ref_dir).as_posix()
                refs[rel] = p.read_text(encoding="utf-8")

    return {
        "dir_name": skill_dir.name,
        "name": fm.get("name", ""),
        "description": fm.get("description", ""),
        "license": fm.get("license", ""),
        "instructions": body,
        "references": refs,
    }


def _parse_simple_yaml(text: str) -> dict[str, str]:
    """Minimal YAML parser for single-line and folded (>-, >) scalars."""
    data: dict[str, str] = {}
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if not line.strip() or line.lstrip().startswith("#"):
            idx += 1
            continue
        if ":" in line and not line.startswith(" "):
            key, val = line.split(":", 1)
            key = key.strip()
            val = val.strip()
            if val in (">-", ">", "|-", "|"):
                buf: list[str] = []
                idx += 1
                while idx < len(lines) and (
                    lines[idx].startswith("  ") or not lines[idx].strip()
                ):
                    if lines[idx].strip():
                        buf.append(lines[idx].strip())
                    idx += 1
                data[key] = " ".join(buf)
                continue
            data[key] = val.strip("\"'")
        idx += 1
    return data


def format_l1_xml(skills: list[dict[str, Any]]) -> str:
    """Match google.adk.skills.prompt.format_skills_as_xml output."""
    lines = ["<available_skills>"]
    for s in skills:
        lines.extend([
            "<skill>",
            "<name>",
            str(s["name"]),
            "</name>",
            "<description>",
            str(s["description"]),
            "</description>",
            "</skill>",
        ])
    lines.append("</available_skills>")
    return "\n".join(lines)


def est_tokens(char_count: int) -> int:
    """Rough 4-chars-per-token estimate for context budget sizing."""
    return max(1, math.ceil(char_count / 4)) if char_count else 0


def collect_level_metrics(skills_dir: Path = SKILLS_DIR) -> dict[str, Any]:
    """Compute exact L1, L2, and L3 byte/token metrics for local skills."""
    skills: list[dict[str, Any]] = []
    for sub in sorted(skills_dir.iterdir()):
        if sub.is_dir() and (sub / "SKILL.md").is_file():
            skills.append(parse_skill_folder_stdlib(sub))

    l1_xml = format_l1_xml(skills)
    l1_chars = len(l1_xml)

    per_skill: list[dict[str, Any]] = []
    total_l2 = 0
    total_l3 = 0
    for s in skills:
        l2_chars = len(s["instructions"])
        l3_chars = sum(len(v) for v in s["references"].values())
        total_l2 += l2_chars
        total_l3 += l3_chars
        per_skill.append({
            "name": s["name"],
            "l1_chars": len(s["name"]) + len(s["description"]),
            "l2_chars": l2_chars,
            "l3_chars": l3_chars,
            "ref_files": sorted(s["references"].keys()),
        })

    monolithic_chars = l1_chars + total_l2 + total_l3
    refund = next(
        (x for x in per_skill if x["name"] == "kestrel-refund-triage"),
        per_skill[0],
    )
    refund_turn_chars = l1_chars + refund["l2_chars"] + refund["l3_chars"]
    saved_turn1_pct = round(
        (1.0 - (l1_chars / monolithic_chars)) * 100.0, 1
    )
    saved_refund_pct = round(
        (1.0 - (refund_turn_chars / monolithic_chars)) * 100.0, 1
    )

    return {
        "skill_count": len(skills),
        "l1_xml_chars": l1_chars,
        "l1_est_tokens": est_tokens(l1_chars),
        "total_l2_chars": total_l2,
        "total_l3_chars": total_l3,
        "monolithic_chars": monolithic_chars,
        "monolithic_est_tokens": est_tokens(monolithic_chars),
        "refund_turn_chars": refund_turn_chars,
        "refund_turn_est_tokens": est_tokens(refund_turn_chars),
        "saved_turn1_pct": saved_turn1_pct,
        "saved_refund_pct": saved_refund_pct,
        "skills": per_skill,
    }


def print_offline_levels() -> dict[str, Any]:
    """Print crisp <= 76 char offline progressive disclosure breakdown."""
    m = collect_level_metrics()
    bar = "=" * WIDTH
    print(bar)
    print("KESTREL DISPATCH — ADK SkillToolset PROGRESSIVE DISCLOSURE")
    print(bar)
    hdr = (
        f"{'Skill':<25} {'L2 (SKILL.md)':>14} "
        f"{'L3 (refs/)':>12} {'Refs'}"
    )
    print(hdr)
    print("-" * WIDTH)
    for item in m["skills"]:
        refs = ", ".join(item["ref_files"]) or "(none)"
        print(
            f"{item['name']:<25} {item['l2_chars']:>11} ch "
            f"{item['l3_chars']:>9} ch {refs}"
        )
    print("-" * WIDTH)
    print(
        f"Monolithic prompt (all L1+L2+L3): "
        f"{m['monolithic_chars']:>5} ch (~{m['monolithic_est_tokens']} tok)"
    )
    print(
        f"L1 EAGER catalog (turn 1 only)  : "
        f"{m['l1_xml_chars']:>5} ch (~{m['l1_est_tokens']} tok) "
        f"[-{m['saved_turn1_pct']}%]"
    )
    print(
        f"Refund turn (L1 + refund L2+L3) : "
        f"{m['refund_turn_chars']:>5} ch "
        f"(~{m['refund_turn_est_tokens']} tok) "
        f"[-{m['saved_refund_pct']}%]"
    )
    print(
        "Hazmat skill L2 on refund turn  :     0 ch "
        "(UNLOADED — stays at L1!)"
    )
    print("-" * WIDTH)
    print("ADK 2.15.1 SkillToolset tools by configuration:")
    print("  EAGER local : load_skill, load_skill_resource")
    print("  LAZY default: + list_skills (saves L1 on large catalogs)")
    print("  + Registry  : + search_skills (GCPSkillRegistry -> cache)")
    print("  + Executor  : + run_skill_script (only if scripts/ exists)")
    print(bar)
    return m


async def run_live_turn(
    prompt_text: str,
    json_out: Path | None = None,
) -> dict[str, Any]:
    """Run one live ADK Runner turn and log L1 -> L2 -> L3 events."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    from kestrel_skill_agent.agent import root_agent

    metrics = collect_level_metrics()
    session_service = InMemorySessionService()
    app_name = "kestrel_dispatch_skills_app"
    user_id = "kestrel_agent_ops"
    session_id = "sess_l410_skills_01"

    await session_service.create_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
    )
    runner = Runner(
        agent=root_agent,
        app_name=app_name,
        session_service=session_service,
    )

    bar = "=" * WIDTH
    print(bar)
    print("LIVE ADK RUNNER TRACE — L1 -> L2 -> L3 SKILL DISCLOSURE")
    print(bar)
    print(
        f"[L1] EAGER XML catalog: {metrics['skill_count']} skills, "
        f"{metrics['l1_xml_chars']} ch (~{metrics['l1_est_tokens']} tok)"
    )

    loaded_skills: list[str] = []
    loaded_resources: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    final_answer = ""

    content = types.Content(
        role="user",
        parts=[types.Part.from_text(text=prompt_text)],
    )
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=content,
    ):
        for fc in event.get_function_calls() or []:
            args = dict(fc.args or {})
            tool_calls.append({"name": fc.name, "args": args})
            if fc.name == "load_skill":
                sk = str(args.get("skill_name", ""))
                loaded_skills.append(sk)
                print(f"[L2] CALL load_skill(skill_name={sk!r})")
            elif fc.name == "load_skill_resource":
                sk = str(args.get("skill_name", ""))
                fp = str(args.get("file_path", ""))
                loaded_resources.append(f"{sk}:{fp}")
                print(f"[L3] CALL load_skill_resource({sk!r}, {fp!r})")
            else:
                arg_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
                print(f"[TOOL] CALL {fc.name}({arg_str})")

        for fr in event.get_function_responses() or []:
            resp = fr.response if isinstance(fr.response, dict) else {}
            if fr.name == "load_skill":
                inst_len = len(str(resp.get("instructions", "")))
                print(
                    f"[L2] RETURNED {inst_len} ch of SKILL.md instructions"
                )
            elif fr.name == "load_skill_resource":
                res_len = len(str(resp.get("content", "")))
                fpath = resp.get("file_path")
                print(f"[L3] RETURNED {res_len} ch from {fpath}")
            elif fr.name == "lookup_parcel":
                cause = resp.get("cause", "unknown")
                fee = resp.get("shipping_fee_usd", 0)
                print(f"[TOOL] PARCEL cause={cause}, fee=${fee}")

        if event.is_final_response() and event.content:
            texts = [
                p.text for p in (event.content.parts or []) if p.text
            ]
            final_answer = "\n".join(texts).strip()

    hazmat_loaded = "kestrel-hazmat-routing" in loaded_skills
    print("-" * WIDTH)
    print(f"[PROOF] L2 skills loaded : {loaded_skills}")
    print(f"[PROOF] L3 files loaded  : {loaded_resources}")
    hazmat_status = (
        "YES" if hazmat_loaded else "NO (0 bytes loaded — stayed at L1!)"
    )
    print(f"[PROOF] hazmat loaded?   : {hazmat_status}")
    print("-" * WIDTH)
    print("[ANSWER]")
    for para in final_answer.splitlines():
        if not para.strip():
            continue
        for line in textwrap.wrap(para, width=WIDTH):
            print(f"  {line}")
    print(bar)

    result = {
        "prompt": prompt_text,
        "l1_xml_chars": metrics["l1_xml_chars"],
        "monolithic_chars": metrics["monolithic_chars"],
        "loaded_skills": loaded_skills,
        "loaded_resources": loaded_resources,
        "hazmat_loaded": hazmat_loaded,
        "tool_calls": tool_calls,
        "final_answer": final_answer,
    }
    if json_out is not None:
        json_out.write_text(
            json.dumps(result, indent=2) + "\n",
            encoding="utf-8",
        )
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect ADK SkillToolset L1/L2/L3 disclosure."
    )
    parser.add_argument(
        "--inspect-levels",
        action="store_true",
        help="Run offline L1/L2/L3 size breakdown with zero API calls.",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="Prompt for the live ADK Runner turn.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to save JSON trace summary.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.inspect_levels:
        print_offline_levels()
        return 0
    asyncio.run(run_live_turn(args.prompt, json_out=args.json_out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
