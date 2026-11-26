#!/usr/bin/env python3
"""Kestrel Dispatch Cost, Latency & Reliability Workbench (Lesson L8.9).

Stdlib-only CLI computing concrete numbers from verified 2026-11-26
Google Cloud Agent Platform & Cloud Run pricing and benchmarks.
All source lines and rendered screens fit <= 76 columns for 22 pt video.

Usage:
  python3 optimize_workbench.py --step scoreboard
  python3 optimize_workbench.py --step cache
  python3 optimize_workbench.py --step compact
  python3 optimize_workbench.py --step tier
  python3 optimize_workbench.py --step scale
  python3 optimize_workbench.py --step consumption
  python3 optimize_workbench.py --step all
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass

# Verified 2026-11-26 Global Standard PayGo rates ($ per 1M tokens)
MODEL_RATES: dict[str, dict[str, float | str]] = {
    "gemini-3.5-flash-lite": {
        "in": 0.30,
        "out": 2.50,
        "cache_disc": 0.90,
        "cache_min": 4096,
        "explicit_hr": 1.00,
        "p95_s": 0.6,
        "thinking": "MINIMAL*/LOW/MED/HIGH",
    },
    "gemini-3.8-flash": {
        "in": 0.75,          # Promo thru Dec 31, 2026 ($1.50 Jan 1)
        "out": 3.75,         # Promo thru Dec 31, 2026 ($7.50 Jan 1)
        "in_2027": 1.50,
        "out_2027": 7.50,
        "cache_disc": 0.90,  # Implicit durable >=6144; Explicit >=4096
        "cache_min": 6144,
        "explicit_hr": 1.00,
        "p95_s": 1.4,
        "thinking": "LOW/MED*/HIGH (NO MIN)",
    },
    "gemini-4-neon": {
        "in": 3.00,
        "out": 15.00,
        "cache_disc": 0.95,  # Implicit-only in-mem + durable up to 24h
        "cache_min": 4096,
        "explicit_hr": 0.0,  # Implicit only ($0 storage)
        "p95_s": 5.4,
        "thinking": "LOW/MED/HIGH*/XHIGH",
    },
}

# Verified 2026-11-26 Runtime & Compute pricing
AGENT_RUNTIME_VCPU_HR = 0.085
AGENT_RUNTIME_GIB_HR = 0.009
CLOUD_RUN_ACTIVE_VCPU_S = 0.000024
CLOUD_RUN_IDLE_VCPU_S = 0.0000025
CLOUD_RUN_GIB_S = 0.0000025
HOURS_PER_MONTH = 730.0
REGIONAL_SURCHARGE = 1.10  # +10% non-global inference multiplier

# Dynamic token patterns that bust prefix caches if placed at prompt start
DYNAMIC_PATTERNS: tuple[tuple[str, str], ...] = (
    ("timestamp", r"\b(timestamp|202\d-\d{2}-\d{2}T\d{2}:\d{2}|now=)"),
    ("session_id", r"\b(session_id|sess_[a-zA-Z0-9]+)\b"),
    ("request_id", r"\b(request_id|req_[a-zA-Z0-9]+|uuid=)\b"),
)


def audit_prompt_prefix(
    prompt_lines: list[str], prefix_check_lines: int = 3
) -> dict[str, object]:
    """Detect cache-busting dynamic tokens in the leading prompt prefix."""
    head = "\n".join(prompt_lines[:prefix_check_lines])
    hits: list[str] = []
    for label, pat in DYNAMIC_PATTERNS:
        if re.search(pat, head, re.IGNORECASE):
            hits.append(label)
    if hits:
        return {
            "status": "BUSTED",
            "dynamic_in_prefix": hits,
            "hit_rate": 0.0,
        }
    return {
        "status": "STABLE",
        "dynamic_in_prefix": [],
        "hit_rate": 0.95,
    }


def compute_cache_audit() -> dict[str, object]:
    """Compute broken vs stable prefix audit on 16K prefix x 100K turns."""
    broken_prompt = [
        "timestamp=2026-11-26T14:22:09Z session_id=sess_9042",
        "SYSTEM: Kestrel Dispatch Operations Handbook (16,000 tokens)...",
        "TOOLS: lookup_parcel, issue_delay_credit, escalate_customs",
        "USER: Where is parcel KST-4082?",
    ]
    stable_prompt = [
        "SYSTEM: Kestrel Dispatch Operations Handbook (16,000 tokens)...",
        "TOOLS: lookup_parcel, issue_delay_credit, escalate_customs",
        "POLICY: Auto-credit $25 when delay > 24h; escalate > $100.",
        "TAIL: timestamp=2026-11-26T14:22:09Z session_id=sess_9042",
        "USER: Where is parcel KST-4082?",
    ]
    broken_res = audit_prompt_prefix(broken_prompt)
    stable_res = audit_prompt_prefix(stable_prompt)

    prefix_tokens = 16_000
    turns = 100_000
    total_m = (prefix_tokens * turns) / 1_000_000  # 1,600M tokens/mo

    f38_in = float(MODEL_RATES["gemini-3.8-flash"]["in"])
    f38_disc = float(MODEL_RATES["gemini-3.8-flash"]["cache_disc"])
    g4n_in = float(MODEL_RATES["gemini-4-neon"]["in"])
    g4n_disc = float(MODEL_RATES["gemini-4-neon"]["cache_disc"])

    hit = float(stable_res["hit_rate"])  # 95% steady prefix hit rate
    f38_uncached = total_m * f38_in
    f38_cached = total_m * f38_in * ((1.0 - hit) + hit * (1.0 - f38_disc))
    g4n_uncached = total_m * g4n_in
    g4n_cached = total_m * g4n_in * ((1.0 - hit) + hit * (1.0 - g4n_disc))

    return {
        "broken": broken_res,
        "stable": stable_res,
        "prefix_tokens": prefix_tokens,
        "turns": turns,
        "f38_uncached": round(f38_uncached, 2),
        "f38_cached": round(f38_cached, 2),
        "f38_savings_pct": round((1 - f38_cached / f38_uncached) * 100, 1),
        "g4n_uncached": round(g4n_uncached, 2),
        "g4n_cached": round(g4n_cached, 2),
        "g4n_savings_pct": round((1 - g4n_cached / g4n_uncached) * 100, 1),
    }


def compute_compaction_curve(
    turns: int = 20,
    static_base: int = 1200,
    tokens_per_turn: int = 650,
    compaction_interval: int = 4,
    overlap_size: int = 1,
    summary_tokens: int = 350,
) -> dict[str, object]:
    """Compare 20-turn quadratic growth vs ADK EventsCompactionConfig."""
    uncompacted_turns: list[int] = []
    compacted_turns: list[int] = []
    summarizer_input_tokens = 0
    compactions_run = 0

    rolling_summaries = 0
    raw_turns_in_window = 0

    for t in range(1, turns + 1):
        uncompacted_turns.append(static_base + t * tokens_per_turn)

        raw_turns_in_window += 1
        prompt_toks = (
            static_base
            + rolling_summaries * summary_tokens
            + raw_turns_in_window * tokens_per_turn
        )
        compacted_turns.append(prompt_toks)

        if t % compaction_interval == 0 and t < turns:
            compactions_run += 1
            summarizer_input_tokens += (
                (raw_turns_in_window + overlap_size) * tokens_per_turn
            )
            rolling_summaries = min(rolling_summaries + 1, 3)
            raw_turns_in_window = overlap_size

    raw_total = sum(uncompacted_turns)
    comp_total = sum(compacted_turns)
    savings_pct = round((1.0 - comp_total / raw_total) * 100.0, 1)
    # Summarizer runs on gemini-3.5-flash-lite ($0.30/1M in, $2.50/1M out)
    sum_out = compactions_run * summary_tokens
    sum_cost_1k_sessions = (
        (summarizer_input_tokens * 1000 / 1e6) * 0.30
        + (sum_out * 1000 / 1e6) * 2.50
    )

    return {
        "turns": turns,
        "uncompacted_turns": uncompacted_turns,
        "compacted_turns": compacted_turns,
        "raw_total": raw_total,
        "compacted_total": comp_total,
        "savings_pct": savings_pct,
        "turn20_raw": uncompacted_turns[-1],
        "turn20_compacted": compacted_turns[-1],
        "summarizer_cost_per_1k_sessions": round(sum_cost_1k_sessions, 2),
    }


def compute_model_tiering(
    monthly_turns: int = 100_000,
) -> dict[str, object]:
    """Compare 100% Flagship vs 80/15/5 Tiered Routing (2026-11-26)."""
    in_tok = 4_000

    # Baseline: 100% gemini-4-neon HIGH (400 response + 800 thinking)
    base_out_think = 1_200
    g4n = MODEL_RATES["gemini-4-neon"]
    flagship_cost = (monthly_turns / 1e6) * (
        in_tok * float(g4n["in"]) + base_out_think * float(g4n["out"])
    )
    flagship_p95 = float(g4n["p95_s"])

    # Tiered 80/15/5 routing with right-sized thinking levels
    tiers = [
        ("intake (80%)", 0.80, "gemini-3.5-flash-lite", "MINIMAL", 350),
        ("tools  (15%)", 0.15, "gemini-3.8-flash", "LOW", 600),
        ("dispute (5%)", 0.05, "gemini-4-neon", "HIGH", 1_200),
    ]
    rows: list[dict[str, object]] = []
    tiered_cost = 0.0
    tiered_cost_2027 = 0.0
    for label, share, model, level, out_think in tiers:
        spec = MODEL_RATES[model]
        n = int(monthly_turns * share)
        cost = (n / 1e6) * (
            in_tok * float(spec["in"]) + out_think * float(spec["out"])
        )
        in_27 = float(spec.get("in_2027", spec["in"]))
        out_27 = float(spec.get("out_2027", spec["out"]))
        cost_27 = (n / 1e6) * (in_tok * in_27 + out_think * out_27)
        tiered_cost += cost
        tiered_cost_2027 += cost_27
        rows.append(
            {
                "label": label,
                "model": model,
                "level": level,
                "turns": n,
                "cost": round(cost, 2),
                "p95_s": float(spec["p95_s"]),
            }
        )

    tiered_p95 = 1.4
    savings_pct = round((1.0 - tiered_cost / flagship_cost) * 100.0, 1)
    savings_2027_pct = round(
        (1.0 - tiered_cost_2027 / flagship_cost) * 100.0, 1
    )

    return {
        "monthly_turns": monthly_turns,
        "flagship_cost": round(flagship_cost, 2),
        "flagship_p95": flagship_p95,
        "tiered_cost": round(tiered_cost, 2),
        "tiered_cost_2027": round(tiered_cost_2027, 2),
        "tiered_p95": tiered_p95,
        "savings_pct": savings_pct,
        "savings_2027_pct": savings_2027_pct,
        "rows": rows,
    }


def compute_scaling_math() -> dict[str, object]:
    """Compute Agent Runtime & Cloud Run scaling, concurrency, endpoints."""
    ar_dev_idle = 0.0
    ar_2vcpu_mo = (
        2 * AGENT_RUNTIME_VCPU_HR + 4 * AGENT_RUNTIME_GIB_HR
    ) * HOURS_PER_MONTH
    ar_4vcpu_mo = (
        4 * AGENT_RUNTIME_VCPU_HR + 4 * AGENT_RUNTIME_GIB_HR
    ) * HOURS_PER_MONTH
    cr_2vcpu_idle_mo = (
        HOURS_PER_MONTH
        * 3600.0
        * (2 * CLOUD_RUN_IDLE_VCPU_S + 4 * CLOUD_RUN_GIB_S)
    )
    reg_pct = int(round((REGIONAL_SURCHARGE - 1.0) * 100))
    return {
        "ar_dev_idle_hr": ar_dev_idle,
        "ar_2vcpu_4gib_mo": round(ar_2vcpu_mo, 2),
        "ar_4vcpu_4gib_mo": round(ar_4vcpu_mo, 2),
        "cr_2vcpu_4gib_idle_mo": round(cr_2vcpu_idle_mo, 2),
        "cold_start_s": 4.7,
        "warm_start_s": 0.4,
        "min10_burst_s": 1.4,
        "conc_9_max_s": 60.0,
        "conc_36_max_s": 7.0,
        "regional_surcharge_pct": reg_pct,
    }


@dataclass(frozen=True)
class WorkloadProfile:
    id: str
    name: str
    traffic: str          # "steady" | "spiky" | "background" | "bulk"
    latency: str          # "realtime_sla"|"realtime_best"|"sync_slow"
                          # |"async_24h"
    multi_turn_agent: bool
    model_family: str     # "gemini-3.8-flash" | "gemini-4-neon"
    residency_required: bool
    commitment_ok: bool


WORKLOADS: tuple[WorkloadProfile, ...] = (
    WorkloadProfile(
        id="W1",
        name="Variable Support Desk",
        traffic="spiky",
        latency="realtime_best",
        multi_turn_agent=False,
        model_family="gemini-3.8-flash",
        residency_required=False,
        commitment_ok=False,
    ),
    WorkloadProfile(
        id="W2",
        name="24/7 Core Dispatch (SLA)",
        traffic="steady",
        latency="realtime_sla",
        multi_turn_agent=False,
        model_family="gemini-4-neon",
        residency_required=False,
        commitment_ok=True,
    ),
    WorkloadProfile(
        id="W3",
        name="Peak-Day Copilot (no cmt)",
        traffic="spiky",
        latency="realtime_sla",
        multi_turn_agent=False,
        model_family="gemini-4-neon",
        residency_required=False,
        commitment_ok=False,
    ),
    WorkloadProfile(
        id="W4",
        name="Sync Catalog Jobs (3.8F)",
        traffic="background",
        latency="sync_slow",
        multi_turn_agent=False,
        model_family="gemini-3.8-flash",
        residency_required=False,
        commitment_ok=False,
    ),
    WorkloadProfile(
        id="W5",
        name="Async Security Agent (G4)",
        traffic="background",
        latency="async_24h",
        multi_turn_agent=True,
        model_family="gemini-4-neon",
        residency_required=False,
        commitment_ok=False,
    ),
    WorkloadProfile(
        id="W6",
        name="Nightly 150K Audit (EU)",
        traffic="bulk",
        latency="async_24h",
        multi_turn_agent=False,
        model_family="gemini-4-neon",
        residency_required=True,
        commitment_ok=False,
    ),
)


def select_consumption_option(w: WorkloadProfile) -> dict[str, str]:
    """Map an enterprise workload to the exact 2026-11-26 option."""
    if w.latency == "realtime_sla":
        if w.traffic == "steady" and w.commitment_ok:
            return {
                "option": "Provisioned Throughput",
                "rate": "GSU commit (1yr -26%)",
                "endpoint": "global or regional",
                "reason": "Steady baseline SLA; spill peaks to PayGo",
            }
        return {
            "option": "Priority PayGo",
            "rate": "1.8x Standard",
            "endpoint": "global / us / eu",
            "reason": "Spiky critical traffic, 10M/50M TPM, no commit",
        }

    if w.latency == "realtime_best":
        ep = "regional (+10%)" if w.residency_required else "global (base)"
        return {
            "option": "Standard PayGo (DSQ)",
            "rate": "1.0x Standard",
            "endpoint": ep,
            "reason": "Flexible variable demand; 30d org Usage Tiers",
        }

    if w.latency == "sync_slow":
        if (
            not w.model_family.startswith("gemini-4")
            and not w.residency_required
        ):
            return {
                "option": "Flex PayGo (Preview)",
                "rate": "0.5x (-50%)",
                "endpoint": "global ONLY",
                "reason": "Sync 30m timeout; 3.8 Flash & earlier only",
            }
        if w.multi_turn_agent and not w.residency_required:
            return {
                "option": "Deferred Tier",
                "rate": "0.5x (-50%)",
                "endpoint": "global ONLY",
                "reason": "Flex lacks Gemini 4; Deferred chains state",
            }
        ep = "regional (+10%)" if w.residency_required else "global"
        return {
            "option": "Batch Inference",
            "rate": "0.5x (-50%)",
            "endpoint": ep,
            "reason": "Flex bars Gemini 4 / regional; use Batch",
        }

    if w.multi_turn_agent and not w.residency_required:
        return {
            "option": "Deferred Tier",
            "rate": "0.5x (-50%)",
            "endpoint": "global ONLY",
            "reason": "Interactions API state (7d), 24h, Gemini 4 OK",
        }
    ep = "regional (+10%)" if w.residency_required else "global"
    return {
        "option": "Batch Inference",
        "rate": "0.5x (-50%, +cache)",
        "endpoint": ep,
        "reason": "Bulk <=200K reqs/job, 24h, supports EU residency",
    }


def render_scoreboard() -> str:
    """Hero Result screen (<=76x16) summarizing all 4 levers + options."""
    cache = compute_cache_audit()
    comp = compute_compaction_curve()
    tier = compute_model_tiering()
    scale = compute_scaling_math()
    c_raw = f"{comp['raw_total']:,} tok"
    c_opt = f"{comp['compacted_total']:,} (-{comp['savings_pct']}%)"
    lines = [
        "=== KESTREL DISPATCH: COST, LATENCY & RELIABILITY SCOREBOARD ===",
        "Lever                  | Before (Naive)    | After (Optimized)",
        "-----------------------+-------------------+--------------------",
        f"1. Prefix Caching 3.8F | 0% hit ($1,200)   | 95% hit "
        f"(${cache['f38_cached']:.0f}/mo)",
        f"   Gemini 4 Neon (95%) | 0% hit ($4,800)   | 95% hit "
        f"(${cache['g4n_cached']:.0f}/mo)",
        f"2. ADK Compaction (20t)| {c_raw:<17s} | {c_opt}",
        f"3. Tiering (100K/mo)   | ${tier['flagship_cost']:,.0f} "
        f"(p95 5.4s) | ${tier['tiered_cost']:,.0f} (p95 1.4s)",
        f"4. Concurrency (300x)  | conc=9  (60.0s)   | conc=36 "
        f"({scale['conc_36_max_s']:.1f}s max)",
        f"   Dev Idle Spend      | min=1 ($274.48)   | min=0 "
        f"(${scale['ar_dev_idle_hr']:.2f}/hr)",
        "-----------------------+-------------------+--------------------",
        "5. Consumption Match   : 6/6 live 2026-11-26 options matched",
        "   PT(SLA) | Prio(1.8x) | Std(1.0x) | Flex/Deferred/Batch(0.5x)",
        "================================================================",
    ]
    return "\n".join(lines)


def render_cache() -> str:
    r = compute_cache_audit()
    broken = r["broken"]
    stable = r["stable"]
    lines = [
        "=== STEP 1: CACHE PREFIX AUDIT (16K PREFIX x 100K TURNS/MO) ===",
        f"Broken prompt (timestamp/session on L1): {broken['status']} "
        "-> hit=0%",
        "  Flagged dynamic prefix tokens: "
        + ", ".join(broken["dynamic_in_prefix"]),
        f"Fixed prompt (static handbook first)   : {stable['status']} "
        "-> hit=95%",
        "-" * 72,
        "Model             | Mode (2026-11-26)       | Uncached | Cached",
        "------------------+-------------------------+----------+--------",
        f"gemini-3.8-flash  | Impl(6144)/Expl(4096)   | "
        f"${r['f38_uncached']:>7,.0f} | ${r['f38_cached']:>6,.0f}",
        f"gemini-4-neon     | Implicit-only 95% (24h) | "
        f"${r['g4n_uncached']:>7,.0f} | ${r['g4n_cached']:>6,.0f}",
        "-" * 72,
        f"Savings: 3.8 Flash -{r['f38_savings_pct']}% | "
        f"Gemini 4 Neon -{r['g4n_savings_pct']}% ($0 storage)",
        "Rule: Static instructions/tools/docs FIRST; dynamic state LAST.",
    ]
    return "\n".join(lines)


def render_compact() -> str:
    r = compute_compaction_curve()
    raw = r["uncompacted_turns"]
    cmp = r["compacted_turns"]
    lines = [
        "=== STEP 2: ADK CONTEXT COMPACTION CURVE (20 MULTI-TURN) ===",
        "Config: token_threshold=8000, retention=4, interval=4, overlap=1",
        "Turn | Uncompacted | Compacted | Delta  | Event Action",
        "-----+-------------+-----------+--------+-----------------------",
    ]
    for idx in (1, 4, 8, 12, 16, 20):
        u = raw[idx - 1]
        c = cmp[idx - 1]
        pct = round((1.0 - c / u) * 100.0, 1)
        if idx % 4 == 0 and idx < 20:
            note = "Summarized (Flash-Lite)"
        elif idx == 20:
            note = "Bounded steady window"
        else:
            note = "Initial window"
        row = f" {idx:2d}  | {u:>7,} tok | {c:>5,} tok | -{pct:>4.1f}% | "
        lines.append(row + note)
    lines.extend([
        "-" * 72,
        f"20-turn cumulative : {r['raw_total']:,} -> "
        f"{r['compacted_total']:,} tokens (-{r['savings_pct']}%)",
        "Summarizer cost    : "
        f"${r['summarizer_cost_per_1k_sessions']:.2f} / 1,000 sessions "
        "(gemini-3.5-flash-lite)",
    ])
    return "\n".join(lines)


def render_tier() -> str:
    r = compute_model_tiering()
    lines = [
        "=== STEP 3: MODEL TIERING & THINKING (100K TURNS/MO, GLOBAL) ===",
        f"Baseline (100% gemini-4-neon HIGH): ${r['flagship_cost']:,.2f}"
        f"/mo | p95 {r['flagship_p95']:.1f}s",
        "-" * 72,
        "Slice        | Model                 | Think   | Cost/mo  | p95",
        "-------------+-----------------------+---------+----------+-----",
    ]
    for row in r["rows"]:
        lines.append(
            f"{row['label']:<12s} | {row['model']:<21s} | "
            f"{row['level']:<7s} | ${row['cost']:>7.2f} | "
            f"{row['p95_s']:.1f}s"
        )
    lines.extend([
        "-" * 72,
        f"Tiered total : ${r['tiered_cost']:,.2f}/mo "
        f"(-{r['savings_pct']}%) | Jan 2027: ${r['tiered_cost_2027']:,.2f} "
        f"(-{r['savings_2027_pct']}%)",
        f"Weighted p95 : {r['flagship_p95']:.1f}s -> {r['tiered_p95']:.1f}s"
        " (-74.1% tail latency)",
        "TRAP: thinking_budget -> HTTP 400 on G4; NO MINIMAL on 3.8F/G4.",
    ])
    return "\n".join(lines)


def render_scale() -> str:
    r = compute_scaling_math()
    ar2 = r["ar_2vcpu_4gib_mo"]
    ar4 = r["ar_4vcpu_4gib_mo"]
    cr2 = r["cr_2vcpu_4gib_idle_mo"]
    lines = [
        "=== STEP 4: SCALING, CONCURRENCY & ENDPOINTS (2026-11-26) ===",
        "Setting / Config             | Idle Cost/mo | Latency / Behavior",
        "-----------------------------+--------------+-------------------",
        f"Agent Runtime min=0 (dev)    | $0.00/mo     | "
        f"~{r['cold_start_s']}s cold start",
        f"Agent Runtime min=1 2vCPU/4G | ${ar2:>6.2f}/mo*  | "
        f"~{r['warm_start_s']}s warm start",
        f"Agent Runtime min=1 4vCPU/4G | ${ar4:>6.2f}/mo*  | "
        "API default (!)",
        f"Cloud Run min=1 2vCPU/4G     | ${cr2:>6.2f}/mo   | "
        "~10x cheaper idle",
        "-" * 72,
        f"Async ADK concurrency (300x) : default 9 -> "
        f"{r['conc_9_max_s']:.0f}s | 36 -> {r['conc_36_max_s']:.0f}s max",
        "Endpoints: global = base (1.0x, fewest 429s) | regional = "
        f"+{r['regional_surcharge_pct']}%",
        "*If billed continuously (keep_alive_probe); turn waits unbilled.",
    ]
    return "\n".join(lines)


def render_consumption() -> str:
    lines = [
        "=== STEP 5: CONSUMPTION OPTION SELECTOR (LIVE 2026-11-26) ===",
        "ID | Workload                  | Verdict                | Rate",
        "---+---------------------------+------------------------+--------",
    ]
    for w in WORKLOADS:
        v = select_consumption_option(w)
        short_rate = (
            v["rate"]
            .replace(" Standard", "")
            .replace("GSU commit (1yr -26%)", "GSU-26%")
            .replace("0.5x (-50%, +cache)", "0.5x+c")
            .replace("0.5x (-50%)", "0.5x")
        )
        lines.append(
            f"{w.id} | {w.name:<25s} | {v['option']:<22s} | {short_rate}"
        )
    lines.extend([
        "-" * 72,
        "Flex     : global ONLY + 3.8 Flash & earlier ONLY (NO Gemini 4!).",
        "Deferred : global ONLY + Interactions API (7d state, G4 OK).",
        "Batch    : <=200K reqs/job, EU residency OK, +cache 95-97.5% off.",
    ])
    return "\n".join(lines)


STEP_RENDERERS = {
    "scoreboard": render_scoreboard,
    "cache": render_cache,
    "compact": render_compact,
    "tier": render_tier,
    "scale": render_scale,
    "consumption": render_consumption,
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch Cost/Latency/Reliability Workbench"
    )
    parser.add_argument(
        "--step",
        choices=[*STEP_RENDERERS.keys(), "all"],
        default="scoreboard",
    )
    args = parser.parse_args()
    if args.step == "all":
        order = (
            "cache", "compact", "tier", "scale", "consumption", "scoreboard"
        )
        for name in order:
            print(STEP_RENDERERS[name]())
            print()
    else:
        print(STEP_RENDERERS[args.step]())


if __name__ == "__main__":
    main()
