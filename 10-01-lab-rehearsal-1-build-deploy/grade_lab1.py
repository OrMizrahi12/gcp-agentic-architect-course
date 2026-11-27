#!/usr/bin/env python3
"""Deterministic automated grader for Lesson L10.1 Part 2 Lab Rehearsal 1.

Grades starter or solution packages against all six requirements (R1..R6):
  python3 grade_lab1.py --target starter --allow-fail
  python3 grade_lab1.py --target solution --step all
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import asdict, dataclass
import importlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent

try:
    from google.adk.evaluation.eval_config import EvalConfig
    from google.adk.evaluation.eval_set import EvalSet
    from google.adk.plugins.base_plugin import BasePlugin

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib offline mode
    HAS_ADK = False
    EvalConfig = None  # type: ignore[assignment]
    EvalSet = None  # type: ignore[assignment]
    BasePlugin = None  # type: ignore[assignment]


@dataclass
class ReqResult:
    req_id: str
    title: str
    points: int
    max_points: int
    passed: bool
    detail: str


def _load_target_package(target_parent: Path) -> tuple[Any | None, str]:
    """Import kestrel_triage cleanly from target_parent without leaks."""
    for name in list(sys.modules):
        if name == "kestrel_triage" or name.startswith("kestrel_triage."):
            del sys.modules[name]
    parent_str = str(target_parent)
    sys.path.insert(0, parent_str)
    try:
        pkg = importlib.import_module("kestrel_triage")
        return pkg, ""
    except Exception as exc:  # noqa: BLE001
        return None, f"import error: {exc}"
    finally:
        if parent_str in sys.path:
            sys.path.remove(parent_str)


def _check_r1(pkg: Any, err: str) -> ReqResult:
    if pkg is None:
        return ReqResult("R1", "3-Stage Pipeline", 0, 20, False, err[:34])
    root = getattr(pkg, "root_agent", None)
    if root is None or type(root).__name__ != "SequentialAgent":
        return ReqResult(
            "R1", "3-Stage Pipeline", 0, 20, False, "root_agent missing"
        )
    subs = list(getattr(root, "sub_agents", []) or [])
    if len(subs) != 3:
        return ReqResult(
            "R1",
            "3-Stage Pipeline",
            0,
            20,
            False,
            f"expected 3 stages, got {len(subs)}",
        )
    expected = [
        ("intake_classifier", "gemini-3.5-flash-lite", "triage_ticket"),
        ("policy_resolver", "gemini-3.8-flash", "credit_decision"),
        ("customer_responder", "gemini-3.5-flash-lite", "final_reply"),
    ]
    for idx, (exp_name, exp_model, exp_key) in enumerate(expected):
        sub = subs[idx]
        if getattr(sub, "name", "") != exp_name:
            return ReqResult(
                "R1", "3-Stage Pipeline", 0, 20, False, f"bad stage {idx}"
            )
        if str(getattr(sub, "model", "")) != exp_model:
            return ReqResult(
                "R1",
                "3-Stage Pipeline",
                0,
                20,
                False,
                f"wrong model on {exp_name}",
            )
        if getattr(sub, "output_key", "") != exp_key:
            return ReqResult(
                "R1",
                "3-Stage Pipeline",
                0,
                20,
                False,
                f"missing output_key {exp_key}",
            )
    inst1 = str(getattr(subs[1], "instruction", ""))
    inst2 = str(getattr(subs[2], "instruction", ""))
    if "{triage_ticket}" not in inst1 or "{credit_decision}" not in inst2:
        return ReqResult(
            "R1", "3-Stage Pipeline", 0, 20, False, "state placeholders"
        )
    return ReqResult(
        "R1", "3-Stage Pipeline", 20, 20, True, "3 stages + tiered models"
    )


def _check_r2(pkg: Any, err: str) -> ReqResult:
    if pkg is None:
        return ReqResult("R2", "Tools & >$50 HITL", 0, 20, False, err[:34])
    try:
        tools_mod = importlib.import_module("kestrel_triage.tools")
        lookup = tools_mod.lookup_parcel
        pred = tools_mod.needs_credit_approval
        issue = tools_mod.issue_delay_credit
        built = tools_mod.build_triage_tools()
        ledger = getattr(tools_mod, "LEDGER", None)
        if ledger is not None:
            ledger.reset()
        r_ok = lookup("KC-91024")
        r_miss = lookup("KC-99999")
        if (
            r_ok.get("status") != "OK"
            or r_miss.get("status") != "NOT_FOUND"
        ):
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "lookup fail"
            )
        if not (
            pred("KC-91024", 35.0, "delay") is False
            and pred("KC-91024", 50.0, "delay") is False
            and pred("KC-91088", 50.01, "delay") is True
            and pred("KC-91088", 75.0, "delay") is True
        ):
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "HITL cap !=50"
            )
        c1 = issue("KC-91024", 35.0, "delay", "grade-k1")
        c2 = issue("KC-91024", 35.0, "delay", "grade-k1")
        if c1.get("status") != "EXECUTED" or c2.get("replayed") is not True:
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "not idempotent"
            )
        if len(built) < 2:
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "no FunctionTool"
            )
        by_name = {getattr(t, "name", ""): t for t in built}
        t_lookup = by_name.get("lookup_parcel")
        t_credit = by_name.get("issue_delay_credit")
        if t_lookup is None or t_credit is None:
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "bad tool names"
            )
        lookup_rc = getattr(
            t_lookup,
            "_require_confirmation",
            getattr(t_lookup, "require_confirmation", True),
        )
        if lookup_rc is not False:
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "lookup gated!"
            )
        rc = getattr(
            t_credit,
            "_require_confirmation",
            getattr(t_credit, "require_confirmation", False),
        )
        if not callable(rc) or rc("KC-91088", 75.0, "delay") is not True:
            return ReqResult(
                "R2", "Tools & >$50 HITL", 0, 20, False, "no credit HITL"
            )
    except Exception as exc:  # noqa: BLE001
        return ReqResult(
            "R2", "Tools & >$50 HITL", 0, 20, False, f"error: {exc}"[:34]
        )
    return ReqResult(
        "R2", "Tools & >$50 HITL", 20, 20, True, "HITL >$50 + idempotent"
    )


def _check_r3(pkg: Any, pkg_dir: Path, err: str) -> ReqResult:
    if pkg is None:
        return ReqResult("R3", "App & Hard Limit", 0, 15, False, err[:34])
    app = getattr(pkg, "app", None)
    build_rc = getattr(pkg, "build_run_config", None)
    if app is None or build_rc is None:
        return ReqResult(
            "R3", "App & Hard Limit", 0, 15, False, "app/RunConfig missing"
        )
    plugins = list(getattr(app, "plugins", []) or [])
    if not plugins:
        return ReqResult(
            "R3", "App & Hard Limit", 0, 15, False, "App(plugins) empty"
        )
    if HAS_ADK and BasePlugin is not None:
        if not isinstance(plugins[0], BasePlugin):
            return ReqResult(
                "R3", "App & Hard Limit", 0, 15, False, "not BasePlugin"
            )
    res_cfg = getattr(app, "resumability_config", None)
    if not getattr(res_cfg, "is_resumable", False):
        return ReqResult(
            "R3", "App & Hard Limit", 0, 15, False, "is_resumable != True"
        )
    rc = build_rc()
    if getattr(rc, "max_llm_calls", None) != 8:
        return ReqResult(
            "R3", "App & Hard Limit", 0, 15, False, "max_llm_calls != 8"
        )
    for py_file in pkg_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn_name = getattr(node.func, "id", "") or getattr(
                node.func, "attr", ""
            )
            if fn_name == "Runner" and any(
                kw.arg == "plugins" for kw in node.keywords
            ):
                return ReqResult(
                    "R3",
                    "App & Hard Limit",
                    0,
                    15,
                    False,
                    "deprecated Runner(plugins)",
                )
    return ReqResult(
        "R3", "App & Hard Limit", 15, 15, True, "App+Resumable+max_llm=8"
    )


def _check_r4(pkg_dir: Path) -> ReqResult:
    evalset_path = pkg_dir / "evals" / "triage.evalset.json"
    cfg_path = pkg_dir / "evals" / "test_config.json"
    if not evalset_path.is_file() or not cfg_path.is_file():
        return ReqResult(
            "R4", "EvalSet & Config", 0, 15, False, "eval files missing"
        )
    try:
        ev_text = evalset_path.read_text(encoding="utf-8")
        cfg_text = cfg_path.read_text(encoding="utf-8")
        ev_data = json.loads(ev_text)
        cfg_data = json.loads(cfg_text)
        cases = ev_data.get("eval_cases", [])
        if len(cases) < 3:
            return ReqResult(
                "R4",
                "EvalSet & Config",
                0,
                15,
                False,
                f"need >=3 cases (got {len(cases)})",
            )
        crit = cfg_data.get("criteria", {})
        traj = crit.get("tool_trajectory_avg_score", {})
        if (
            not isinstance(traj, dict)
            or traj.get("match_type") != "ANY_ORDER"
        ):
            return ReqResult(
                "R4",
                "EvalSet & Config",
                0,
                15,
                False,
                "match_type != ANY_ORDER",
            )
        if HAS_ADK and EvalSet is not None and EvalConfig is not None:
            EvalSet.model_validate_json(ev_text)
            EvalConfig.model_validate_json(cfg_text)
    except Exception as exc:  # noqa: BLE001
        return ReqResult(
            "R4", "EvalSet & Config", 0, 15, False, f"schema: {exc}"[:34]
        )
    return ReqResult(
        "R4", "EvalSet & Config", 15, 15, True, "3 cases + ANY_ORDER ok"
    )


def _check_r5(pkg_dir: Path) -> ReqResult:
    cfg_path = pkg_dir / ".agent_engine_config.json"
    req_path = pkg_dir / "requirements.txt"
    deploy_path = pkg_dir / "deploy.sh"
    if not (
        cfg_path.is_file() and req_path.is_file() and deploy_path.is_file()
    ):
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "deploy files missing"
        )
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("identity_type") != "AGENT_IDENTITY":
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "missing AGENT_IDENTITY"
        )
    if cfg.get("min_instances") != 0 or cfg.get("max_instances") != 5:
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "need min=0, max=5"
        )
    env_vars = cfg.get("env_vars") or {}
    if env_vars.get("GOOGLE_GENAI_USE_ENTERPRISE") != "TRUE":
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "missing USE_ENTERPRISE"
        )
    reqs = req_path.read_text(encoding="utf-8")
    if "google-adk[eval]==2.15.1" not in reqs:
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "unpinned ADK 2.15.1"
        )
    syn = subprocess.run(
        ["bash", "-n", str(deploy_path)], capture_output=True, text=True
    )
    if syn.returncode != 0:
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "deploy.sh bash -n fail"
        )
    deploy_lines = [
        ln
        for ln in deploy_path.read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("#")
    ]
    deploy_body = "\n".join(deploy_lines)
    if "--staging_bucket" in deploy_body:
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "deprecated staging flag"
        )
    if (
        "agents-cli deploy" not in deploy_body
        or "--agent-identity" not in deploy_body
        or "adk deploy agent_engine" not in deploy_body
    ):
        return ReqResult(
            "R5", "Deploy Config", 0, 15, False, "missing deploy commands"
        )
    return ReqResult(
        "R5", "Deploy Config", 15, 15, True, "AGENT_IDENTITY min=0 max=5"
    )


def _check_r6(pkg_dir: Path) -> ReqResult:
    deploy_path = pkg_dir / "deploy.sh"
    cleanup_path = pkg_dir / "cleanup.sh"
    if not deploy_path.is_file() or not cleanup_path.is_file():
        return ReqResult(
            "R6", "Smoke & Cleanup", 0, 15, False, "scripts missing"
        )
    syn = subprocess.run(
        ["bash", "-n", str(cleanup_path)], capture_output=True, text=True
    )
    if syn.returncode != 0:
        return ReqResult(
            "R6", "Smoke & Cleanup", 0, 15, False, "cleanup bash -n fail"
        )
    smoke = subprocess.run(
        ["bash", str(deploy_path), "--smoke"],
        capture_output=True,
        text=True,
    )
    if smoke.returncode != 0 or "SMOKE_OK" not in smoke.stdout:
        return ReqResult(
            "R6", "Smoke & Cleanup", 0, 15, False, "smoke check failed"
        )
    clean = subprocess.run(
        ["bash", str(cleanup_path), "--dry-run"],
        capture_output=True,
        text=True,
    )
    if clean.returncode != 0 or "$0.00/hr" not in clean.stdout:
        return ReqResult(
            "R6", "Smoke & Cleanup", 0, 15, False, "cleanup $0.00/hr fail"
        )
    return ReqResult(
        "R6", "Smoke & Cleanup", 15, 15, True, "smoke OK + $0.00/hr clean"
    )


def grade_target(target: str, step: str = "all") -> dict[str, Any]:
    """Grade 'starter' or 'solution' across selected requirements."""
    target_parent = LAB_ROOT / target
    pkg_dir = target_parent / "kestrel_triage"
    pkg, err = _load_target_package(target_parent)

    checks = {
        "r1": lambda: _check_r1(pkg, err),
        "r2": lambda: _check_r2(pkg, err),
        "r3": lambda: _check_r3(pkg, pkg_dir, err),
        "r4": lambda: _check_r4(pkg_dir),
        "r5": lambda: _check_r5(pkg_dir),
        "r6": lambda: _check_r6(pkg_dir),
    }
    selected = list(checks) if step == "all" else [step]
    results = [checks[k]() for k in selected]
    earned = sum(r.points for r in results)
    possible = sum(r.max_points for r in results)
    passed_count = sum(1 for r in results if r.passed)
    return {
        "target": target,
        "step": step,
        "runtime": "ADK 2.15.1" if HAS_ADK else "stdlib",
        "earned": earned,
        "possible": possible,
        "passed_count": passed_count,
        "total_count": len(results),
        "all_passed": earned == possible,
        "results": [asdict(r) for r in results],
    }


def format_report(report: dict[str, Any]) -> str:
    """Format a crisp <= 76-column exam-style scorecard."""
    bar = "=" * 74
    sep = "-" * 74
    lines = [
        bar,
        f"KESTREL LAB 1 GRADER | target={report['target']} | "
        f"runtime={report['runtime']}",
        bar,
        f"{'REQ':<4} {'AREA':<18} {'PTS':<6} {'STAT':<5} DETAIL",
        sep,
    ]
    for r in report["results"]:
        pts = f"{r['points']}/{r['max_points']}"
        stat = "PASS" if r["passed"] else "FAIL"
        row = (
            f"{r['req_id']:<4} {r['title']:<18} {pts:<6} "
            f"{stat:<5} {r['detail'][:36]}"
        )
        lines.append(row[:74])
    lines.append(sep)
    p = report["passed_count"]
    t = report["total_count"]
    e = report["earned"]
    m = report["possible"]
    if report["all_passed"]:
        verdict = f"RESULT: {p}/{t} REQUIREMENTS PASS -- {e}/{m} PASS"
    else:
        verdict = f"RESULT: {p}/{t} REQUIREMENTS PASS -- {e}/{m} FAIL"
    lines.append(verdict)
    lines.append(bar)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=("starter", "solution"),
        default="solution",
        help="Package directory to grade.",
    )
    parser.add_argument(
        "--step",
        choices=("all", "r1", "r2", "r3", "r4", "r5", "r6"),
        default="all",
        help="Grade all requirements or one requirement.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print JSON scorecard.",
    )
    parser.add_argument(
        "--allow-fail",
        action="store_true",
        help="Exit 0 even when score < 100 (for starter demos).",
    )
    args = parser.parse_args(argv)
    report = grade_target(args.target, args.step)
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(format_report(report))
    if report["all_passed"] or args.allow_fail:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
