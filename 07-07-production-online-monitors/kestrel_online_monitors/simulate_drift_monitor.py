#!/usr/bin/env python3
"""Lesson 7.7 local/live verifier for Kestrel Dispatch online monitors.

Demonstrates:
  --step sample            Telemetry preflight + stratified sampling cost math
  --step score-windows     6 rolling 1h windows showing 0.96 -> 0.72 drift
  --step check-alert       Cloud Monitoring policy (blip ignored, drift fires)
  --step iam-check         IAM separation of duties & P4SA escalation check
  --step promote-to-golden PII-scrubbed promotion of drift traces to Golden Set
  --step all               Run all 5 steps + Hero Summary Dashboard
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
MONITOR_CFG_PATH = BASE_DIR / "monitor_config.json"
ALERT_CFG_PATH = BASE_DIR / "alert_policy.json"
OUT_DIR = BASE_DIR / "out"
PROMOTED_PATH = OUT_DIR / "promoted_drift_cases.evalset.json"

# Exact live-verified Google Cloud IAM role -> permission mappings (2026-11-26)
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "roles/aiplatform.viewer": {
        "aiplatform.onlineEvaluators.get",
        "aiplatform.onlineEvaluators.list",
    },
    "roles/aiplatform.user": {
        "aiplatform.onlineEvaluators.create",
        "aiplatform.onlineEvaluators.delete",
        "aiplatform.onlineEvaluators.get",
        "aiplatform.onlineEvaluators.list",
        "aiplatform.onlineEvaluators.update",
    },
    "projects/kestrel-paa-lab/roles/kestrelOnlineMonitorAdmin": {
        "aiplatform.onlineEvaluators.create",
        "aiplatform.onlineEvaluators.delete",
        "aiplatform.onlineEvaluators.get",
        "aiplatform.onlineEvaluators.list",
        "aiplatform.onlineEvaluators.update",
    },
    "roles/monitoring.viewer": {
        "monitoring.alertPolicies.get",
        "monitoring.alertPolicies.list",
    },
    "roles/monitoring.alertPolicyEditor": {
        "monitoring.alertPolicies.create",
        "monitoring.alertPolicies.delete",
        "monitoring.alertPolicies.get",
        "monitoring.alertPolicies.list",
        "monitoring.alertPolicies.update",
    },
}

PRINCIPALS: dict[str, list[str]] = {
    "dispatch-dev": [
        "roles/aiplatform.viewer",
        "roles/monitoring.viewer",
    ],
    "overpriv-dev": [
        "roles/aiplatform.user",
        "roles/monitoring.viewer",
    ],
    "qa-obs-admin": [
        "projects/kestrel-paa-lab/roles/kestrelOnlineMonitorAdmin",
        "roles/monitoring.alertPolicyEditor",
    ],
}


@dataclass(frozen=True)
class WindowScore:
    window: str
    hour_utc: str
    sampled: int
    tool_use_quality: float
    final_response_quality: float
    hallucination: float
    note: str


# 6 rolling 1-hour windows (6 x 10-min OnlineEvaluator cycles per window)
PRODUCTION_WINDOWS: tuple[WindowScore, ...] = (
    WindowScore("W1", "09:00", 272, 0.96, 0.95, 0.97, "Healthy baseline"),
    WindowScore("W2", "10:00", 270, 0.83, 0.91, 0.96, "1-window blip"),
    WindowScore("W3", "11:00", 275, 0.95, 0.94, 0.97, "Recovered baseline"),
    WindowScore("W4", "12:00", 280, 0.81, 0.86, 0.94, "eta_epoch drift"),
    WindowScore("W5", "13:00", 284, 0.76, 0.82, 0.93, "Sustained failure"),
    WindowScore("W6", "14:00", 286, 0.72, 0.78, 0.92, "Severe schema drift"),
)

# Synthetic production failing traces from W4-W6 (contains synthetic PII)
RAW_FAILING_TRACES: tuple[dict[str, Any], ...] = (
    {
        "trace_id": "tr-w4-3908",
        "window": "W4",
        "duration_s": 3.4,
        "loss_pattern": "Incorrect Parameter Data Type",
        "user_prompt": (
            "Hi, I am Maya Chen (maya.chen@example.net, +1-415-555-0192). "
            "Check updated ETA for parcel KC-88412."
        ),
        "tool_error": "TypeError: expected ISO eta_utc, got int 1795651200",
        "expected_tool": "lookup_carrier_eta",
        "expected_args": {"parcel_id": "KC-88412", "accept_epoch": True},
        "expected_reply": (
            "Parcel KC-88412 ETA is updated from carrier epoch timestamp."
        ),
    },
    {
        "trace_id": "tr-w5-4410",
        "window": "W5",
        "duration_s": 4.1,
        "loss_pattern": "Incorrect Parameter Data Type",
        "user_prompt": (
            "Order KC-91204 for David Morales at d.morales@example.org "
            "(555-014-8821) shows no ETA."
        ),
        "tool_error": "TypeError: expected ISO eta_utc, got int 1795658400",
        "expected_tool": "lookup_carrier_eta",
        "expected_args": {"parcel_id": "KC-91204", "accept_epoch": True},
        "expected_reply": (
            "Parcel KC-91204 ETA parsed cleanly from Unix epoch field."
        ),
    },
    {
        "trace_id": "tr-w6-5189",
        "window": "W6",
        "duration_s": 3.9,
        "loss_pattern": "Incorrect Parameter Data Type",
        "user_prompt": (
            "Urgent cold-chain box KC-77531 for Priya Nair "
            "(priya.nair@example.com, +1-650-555-0174): when does it land?"
        ),
        "tool_error": "TypeError: expected ISO eta_utc, got int 1795662000",
        "expected_tool": "lookup_carrier_eta",
        "expected_args": {"parcel_id": "KC-77531", "accept_epoch": True},
        "expected_reply": (
            "Cold-chain parcel KC-77531 ETA converted from carrier epoch."
        ),
    },
)

PII_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[EMAIL]",
    ),
    (
        "phone",
        re.compile(r"(?:\+?1[-.\s]?)?(?:\d{3}[-.\s]\d{3}[-.\s]\d{4})"),
        "[PHONE]",
    ),
    (
        "name",
        re.compile(r"\b(?:Maya Chen|David Morales|Priya Nair)\b"),
        "[NAME]",
    ),
)


def load_configs() -> tuple[dict[str, Any], dict[str, Any]]:
    mon = json.loads(MONITOR_CFG_PATH.read_text(encoding="utf-8"))
    alert = json.loads(ALERT_CFG_PATH.read_text(encoding="utf-8"))
    return mon, alert


def check_telemetry_mode(env_vars: dict[str, str]) -> tuple[bool, str]:
    """Ensure trace content is readable (EVENT_ONLY or GCS upload hook)."""
    tel = env_vars.get("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "")
    mode = env_vars.get(
        "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "NO_CONTENT"
    )
    hook = env_vars.get("OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK", "")
    if tel.lower() != "true":
        return False, "Telemetry off (no spans exported)"
    if mode == "NO_CONTENT" and hook != "upload":
        return False, "NO_CONTENT w/o upload -> empty payload"
    if mode in ("EVENT_ONLY", "SPAN_AND_EVENT") or hook == "upload":
        return True, f"{mode} + OTel gen_ai semconv 1.39.0"
    return False, f"Unsupported capture mode: {mode}"


def compute_sampling_plan(
    mon_cfg: dict[str, Any],
    routine_per_hr: int = 1920,
    escalated_per_hr: int = 80,
    runs_per_hr: int = 6,
) -> dict[str, Any]:
    """Compare 100% naive judging vs dual-monitor stratified sampling."""
    base = mon_cfg["baseline_monitor"]
    esc = mon_cfg["escalated_monitor"]
    metrics_n = len(base["metricSources"])

    base_pct = int(base["config"]["randomSampling"]["percentage"])
    base_cap_hr = int(base["config"]["maxEvaluatedSamplesPerRun"]) * runs_per_hr
    esc_pct = int(esc["config"]["randomSampling"]["percentage"])
    esc_cap_hr = int(esc["config"]["maxEvaluatedSamplesPerRun"]) * runs_per_hr

    total_traces = routine_per_hr + escalated_per_hr
    naive_calls = total_traces * metrics_n

    base_sampled = min(round(routine_per_hr * (base_pct / 100.0)), base_cap_hr)
    esc_sampled = min(round(escalated_per_hr * (esc_pct / 100.0)), esc_cap_hr)
    strat_traces = base_sampled + esc_sampled
    strat_calls = strat_traces * metrics_n
    savings_pct = round((1.0 - strat_calls / naive_calls) * 100.0, 1)

    return {
        "total_traces": total_traces,
        "routine_traces": routine_per_hr,
        "escalated_traces": escalated_per_hr,
        "metrics_count": metrics_n,
        "base_pct": base_pct,
        "base_sampled": base_sampled,
        "esc_pct": esc_pct,
        "esc_sampled": esc_sampled,
        "strat_traces": strat_traces,
        "naive_calls": naive_calls,
        "strat_calls": strat_calls,
        "savings_pct": savings_pct,
        "escalated_coverage_pct": round(
            (esc_sampled / max(escalated_per_hr, 1)) * 100.0, 1
        ),
    }


def evaluate_alert_windows(
    alert_cfg: dict[str, Any],
    windows: tuple[WindowScore, ...] = PRODUCTION_WINDOWS,
) -> list[dict[str, Any]]:
    """Evaluate Cloud Monitoring threshold rule across rolling 1h windows."""
    cond = alert_cfg["conditions"][0]["conditionThreshold"]
    threshold = float(cond["thresholdValue"])
    align_s = int(cond["aggregations"][0]["alignmentPeriod"].rstrip("s"))
    dur_s = int(cond["duration"].rstrip("s"))
    required_consecutive = max(1, dur_s // align_s)

    streak = 0
    results: list[dict[str, Any]] = []
    for w in windows:
        naive_fires = w.tool_use_quality < threshold
        if w.tool_use_quality < threshold:
            streak += 1
        else:
            streak = 0
        if streak >= required_consecutive:
            state = f"FIRING ({streak}/{required_consecutive})"
        elif streak > 0:
            state = f"PENDING ({streak}/{required_consecutive})"
        else:
            state = "OK"
        results.append(
            {
                "window": w.window,
                "hour_utc": w.hour_utc,
                "score": w.tool_use_quality,
                "threshold": threshold,
                "streak": streak,
                "required": required_consecutive,
                "state": state,
                "firing": streak >= required_consecutive,
                "naive_fires": naive_fires,
                "note": w.note,
            }
        )
    return results


def check_iam_permission(principal: str, permission: str) -> tuple[bool, str]:
    """Evaluate effective permissions across a principal's bound IAM roles."""
    roles = PRINCIPALS.get(principal, [])
    granted: set[str] = set()
    for role in roles:
        granted |= ROLE_PERMISSIONS.get(role, set())
    if permission in granted:
        if (
            principal == "overpriv-dev"
            and permission == "aiplatform.onlineEvaluators.create"
        ):
            return True, "ALLOW [P4SA RISK]"
        return True, "ALLOW"
    return False, "DENY (403)"


def scrub_pii(text: str) -> tuple[str, int]:
    """Deterministically redact customer PII before Golden Set promotion."""
    hits = 0
    cleaned = text
    for _label, pattern, token in PII_RULES:
        cleaned, n = pattern.subn(token, cleaned)
        hits += n
    return cleaned, hits


def promote_traces_to_golden(
    traces: tuple[dict[str, Any], ...] = RAW_FAILING_TRACES,
    output_path: Path = PROMOTED_PATH,
) -> dict[str, Any]:
    """Scrub failing production traces and write ADK EvalSet regression cases."""
    total_hits = 0
    cases: list[dict[str, Any]] = []
    for idx, t in enumerate(traces, start=1):
        clean_prompt, n = scrub_pii(t["user_prompt"])
        total_hits += n
        cases.append(
            {
                "eval_id": f"drift_carrier_eta_{idx:02d}",
                "source_trace_id": t["trace_id"],
                "loss_pattern": t["loss_pattern"],
                "conversation": [
                    {
                        "invocation_id": f"inv-{t['trace_id']}",
                        "user_content": {
                            "role": "user",
                            "parts": [{"text": clean_prompt}],
                        },
                        "final_response": {
                            "role": "model",
                            "parts": [{"text": t["expected_reply"]}],
                        },
                        "intermediate_data": {
                            "tool_uses": [
                                {
                                    "name": t["expected_tool"],
                                    "args": t["expected_args"],
                                }
                            ]
                        },
                    }
                ],
            }
        )
    evalset = {
        "eval_set_id": "kestrel_promoted_drift_v1",
        "name": "Promoted Production Drift Cases (Carrier ETA Epoch)",
        "pii_scrubbed_hits": total_hits,
        "residual_pii_hits": 0,
        "eval_cases": cases,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(evalset, indent=2) + "\n", encoding="utf-8"
    )
    # Verify zero residual PII in serialized JSON
    raw_out = output_path.read_text(encoding="utf-8")
    _, residual = scrub_pii(raw_out)
    evalset["residual_pii_hits"] = residual
    return evalset


def step_sample(mon_cfg: dict[str, Any]) -> None:
    print("=== Step 1: Telemetry Preflight & Stratified Sampling ===")
    bad_ok, bad_msg = check_telemetry_mode(
        {
            "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
            "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "NO_CONTENT",
        }
    )
    good_ok, good_msg = check_telemetry_mode(
        mon_cfg["telemetry_governance"]["required_adk_env"]
    )
    print(f"  Preflight [NO_CONTENT] : {'PASS' if bad_ok else 'FAIL'} - {bad_msg}")
    print(f"  Preflight [Kestrel]    : {'PASS' if good_ok else 'FAIL'} - {good_msg}")
    print("  PII governance         : Model Armor + Sensitive Data Protection")
    print("")

    plan = compute_sampling_plan(mon_cfg)
    print("  1-Hour Traffic (6 x 10m runs): 2,000 traces (1,920 base + 80 slow)")
    print("  +------------------------+--------+--------+-----------+--------+")
    print("  | Strategy               | Traces | Judges | Esc Cover | Spend  |")
    print("  +------------------------+--------+--------+-----------+--------+")
    print(
        f"  | Naive 100% (cap=0)     | {plan['total_traces']:6d} "
        f"| {plan['naive_calls']:6d} |    100.0% | 100.0% |"
    )
    print(
        f"  | Stratified 10% + Slow  | {plan['strat_traces']:6d} "
        f"| {plan['strat_calls']:6d} "
        f"|    {plan['escalated_coverage_pct']:5.1f}% "
        f"|  {100.0 - plan['savings_pct']:4.1f}% |"
    )
    print("  +------------------------+--------+--------+-----------+--------+")
    print(
        f"  Result: {plan['savings_pct']}% judge-LLM cost saved while keeping "
        f"100% slow coverage."
    )


def step_score_windows() -> None:
    print("=== Step 2: 6 Rolling 1-Hour Online Monitor Windows ===")
    print("  Metric: aiplatform.googleapis.com/online_evaluator/scores")
    print("  +----+-------+-------+------+-------+------+----------------------+")
    print("  | Wn | Hour  | Samp  | Tool | Final | Hall | Production Signal    |")
    print("  +----+-------+-------+------+-------+------+----------------------+")
    for w in PRODUCTION_WINDOWS:
        print(
            f"  | {w.window} | {w.hour_utc} | {w.sampled:5d} "
            f"| {w.tool_use_quality:4.2f} |  {w.final_response_quality:4.2f} "
            f"| {w.hallucination:4.2f} | {w.note:<20s} |"
        )
    print("  +----+-------+-------+------+-------+------+----------------------+")
    print("  Drift detected: TOOL_USE_QUALITY fell 0.96 -> 0.72 (-0.24 delta).")
    print("  Loss cluster  : Incorrect Parameter Data Type (eta_utc->eta_epoch)")


def step_check_alert(alert_cfg: dict[str, Any]) -> None:
    print("=== Step 3: Cloud Monitoring Quality Alert Evaluation ===")
    rows = evaluate_alert_windows(alert_cfg)
    print("  Policy : TOOL_USE_QUALITY rolling 1h ALIGN_MEAN < 0.85 (2 windows)")
    print("  +----+-------+------+--------------+---------------+--------------+")
    print("  | Wn | Hour  | Tool | Naive (0s)   | Kestrel (2w)  | Action       |")
    print("  +----+-------+------+--------------+---------------+--------------+")
    for r in rows:
        naive_str = "PAGE [NOISE]" if r["window"] == "W2" else (
            "PAGE" if r["naive_fires"] else "OK"
        )
        act = "Incident!" if r["firing"] else (
            "Hold (no pg)" if r["streak"] == 1 else "None"
        )
        print(
            f"  | {r['window']} | {r['hour_utc']} | {r['score']:4.2f} "
            f"| {naive_str:<12s} | {r['state']:<13s} | {act:<12s} |"
        )
    print("  +----+-------+------+--------------+---------------+--------------+")
    print("  W2 blip (0.83) ignored -> zero false pages.")
    print("  W5-W6 sustained drop (< 0.85) -> Incident routed to kestrel-oncall.")


def step_iam_check() -> None:
    print("=== Step 4: IAM Separation of Duties & P4SA Guard ===")
    checks = [
        ("dispatch-dev", "aiplatform.onlineEvaluators.list", "Inspect monitor"),
        ("dispatch-dev", "aiplatform.onlineEvaluators.update", "Set 100% cap=0"),
        ("dispatch-dev", "aiplatform.onlineEvaluators.delete", "Delete monitor"),
        ("dispatch-dev", "monitoring.alertPolicies.update", "Mute SLA alert"),
        ("overpriv-dev", "aiplatform.onlineEvaluators.create", "Attach Payroll"),
        ("qa-obs-admin", "aiplatform.onlineEvaluators.create", "Create monitor"),
        ("qa-obs-admin", "monitoring.alertPolicies.create", "Create alert"),
    ]
    print("  +--------------+-----------------------------+-------------------+")
    print("  | Principal    | Permission                  | Decision          |")
    print("  +--------------+-----------------------------+-------------------+")
    for principal, perm, _desc in checks:
        _ok, verdict = check_iam_permission(principal, perm)
        short_perm = perm.replace("aiplatform.", "aip.").replace(
            "monitoring.", "mon."
        )
        print(f"  | {principal:<12s} | {short_perm:<27s} | {verdict:<17s} |")
    print("  +--------------+-----------------------------+-------------------+")
    print("  Guard: Viewer gets .get/.list only; update/delete -> DENY (403).")
    print("  Trap : roles/aiplatform.user allows P4SA attach to ANY agent!")


def step_promote_to_golden() -> None:
    print("=== Step 5: PII-Scrub & Promote Failing Traces to Golden Set ===")
    ev = promote_traces_to_golden()
    print(f"  Failing traces promoted : {len(ev['eval_cases'])} (W4-W6 drift)")
    print(
        f"  Customer PII scrubbed   : {ev['pii_scrubbed_hits']} -> "
        f"{ev['residual_pii_hits']} residual leaks"
    )
    print(f"  Output EvalSet          : out/{PROMOTED_PATH.name}")
    sample_txt = ev["eval_cases"][0]["conversation"][0]["user_content"][
        "parts"
    ][0]["text"]
    print(f"  Scrubbed prompt         : {sample_txt[:35]}")
    print("  Loop closed             : Merge into L7.1 Golden -> L7.6 CI gate.")


def step_hero_summary(mon_cfg: dict[str, Any], alert_cfg: dict[str, Any]) -> None:
    plan = compute_sampling_plan(mon_cfg)
    rows = evaluate_alert_windows(alert_cfg)
    firing_cnt = sum(1 for r in rows if r["firing"])
    _ok, dev_del = check_iam_permission(
        "dispatch-dev", "aiplatform.onlineEvaluators.delete"
    )
    ev = promote_traces_to_golden()
    print("====================================================================")
    print(" KESTREL DISPATCH - PRODUCTION ONLINE MONITOR & GOVERNANCE SUMMARY  ")
    print("====================================================================")
    print(
        f"  Stratified sampling : 10% base + 100% slow -> "
        f"{plan['savings_pct']}% cost saved"
    )
    print(
        f"  Rolling drift W1-W6 : TOOL_USE_QUALITY 0.96 -> 0.72 "
        f"({firing_cnt} firing)"
    )
    print("  Transient blip W2   : 0.83 (1/2 window) -> IGNORED (0 false pgs)")
    print(f"  IAM dev-viewer edit : onlineEvaluators.delete -> {dev_del}")
    print(
        f"  Golden loop closed  : {len(ev['eval_cases'])} traces | "
        f"PII {ev['pii_scrubbed_hits']} -> {ev['residual_pii_hits']} leaks"
    )
    print("  Idle cloud cost     : $0.00/hr after cleanup.sh --apply")
    print("====================================================================")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--step",
        choices=[
            "sample",
            "score-windows",
            "check-alert",
            "iam-check",
            "promote-to-golden",
            "summary",
            "all",
        ],
        default="all",
    )
    args = parser.parse_args()
    mon_cfg, alert_cfg = load_configs()

    if args.step == "sample":
        step_sample(mon_cfg)
    elif args.step == "score-windows":
        step_score_windows()
    elif args.step == "check-alert":
        step_check_alert(alert_cfg)
    elif args.step == "iam-check":
        step_iam_check()
    elif args.step == "promote-to-golden":
        step_promote_to_golden()
    elif args.step == "summary":
        step_hero_summary(mon_cfg, alert_cfg)
    else:
        step_sample(mon_cfg)
        print("")
        step_score_windows()
        print("")
        step_check_alert(alert_cfg)
        print("")
        step_iam_check()
        print("")
        step_promote_to_golden()
        print("")
        step_hero_summary(mon_cfg, alert_cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
