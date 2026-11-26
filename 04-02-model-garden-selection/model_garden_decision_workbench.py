#!/usr/bin/env python3
"""Kestrel Couriers Model Garden Decision Workbench (Lesson L4.2).

Stdlib-only CLI for comparing Google Cloud Model Garden deployment options:
  1. First-party Google managed models (Gemini pay-per-token / PT)
  2. Partner & open models as a service (MaaS via Agent Platform)
  3. Self-deployed open models (Dedicated Endpoint, Cloud Run GPU, GKE)
  4. Small vs Large model routing (SLM triage -> LLM specialist cascade)

Pricing constants verified live on 2026-11-26 from Google Cloud official pages:
  - https://cloud.google.com/model-garden/pricing
  - https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
  - https://cloud.google.com/run/pricing
  - https://platform.claude.com/docs/en/about-claude/models/overview

Every output screen is formatted strictly <= 76 columns and <= 24 lines
for crisp, wrap-free 22 pt terminal display.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Sequence

HOURS_PER_MONTH = 730.0
MAX_COLS = 76
MAX_ROWS = 24

# Verified 2026-11-26 official USD rates (per 1M tokens, Global endpoint unless noted)
RATES_PER_MTOK: dict[str, tuple[float, float]] = {
    "gemma_4_26b_maas": (0.15, 0.60),       # Open model MaaS (gemma-4-26b-a4b-it-maas)
    "gemini_31_flash_lite": (0.25, 1.50),   # First-party small/lite
    "gemini_35_flash_lite": (0.30, 2.50),   # First-party small/lite agentic
    "gemini_4_hydrogen": (1.50, 7.50),      # First-party balanced speed
    "gemini_4_carbon_std": (4.00, 20.00),   # First-party frontier (standard Dec 2026+)
    "gemini_4_neon": (3.00, 15.00),         # First-party frontier low-latency
    "claude_haiku_55": (0.10, 0.50),        # Partner MaaS small/fast
    "claude_sonnet_55": (2.00, 10.00),      # Partner MaaS mid-tier (+10% us/eu)
}

# Verified 2026-11-26 Iowa (us-central1) dedicated endpoint & Cloud Run GPU rates
G2_STANDARD_4_ONDEMAND_HR = 0.81293   # 1x NVIDIA L4 on Agent Platform endpoint
G2_STANDARD_4_CUD1Y_HR = 0.731637     # 1x NVIDIA L4 with 1-yr Flex Savings / CUD
CLOUD_RUN_L4_PER_SEC = 0.0001867      # NVIDIA L4 non-zonal, scales to zero


@dataclass(frozen=True)
class BreakevenResult:
    requests_per_month: int
    in_tokens: int
    out_tokens: int
    gemma_maas_mo: float
    flash_lite_mo: float
    claude_sonnet_mo: float
    gemini_neon_mo: float
    l4_single_24x7_mo: float
    l4_ha_cud1y_mo: float
    cloud_run_l4_mo: float
    crossover_single_vs_flash_lite: int
    crossover_ha_vs_flash_lite: int


@dataclass(frozen=True)
class RoutingResult:
    requests_per_month: int
    slm_share: float
    frontier_only_mo: float
    routed_cascade_mo: float
    savings_pct: float
    frontier_avg_ms: int
    routed_avg_ms: int


@dataclass(frozen=True)
class ScenarioVerdict:
    id: int
    name: str
    workload: str
    ops_axis: str
    security_axis: str
    traffic_axis: str
    size_axis: str
    verdict: str
    why: str


KESTREL_SCENARIOS: tuple[ScenarioVerdict, ...] = (
    ScenarioVerdict(
        id=1,
        name="Dispatch Public Parcel Triage",
        workload="50K-500K spiky req/mo; standard support + escalations",
        ops_axis="Least ops overhead (serverless, zero GPU management)",
        security_axis="VPC-SC + Model Armor + native ADK Sessions/Memory",
        traffic_axis="Variable & bursty -> pay-per-token MaaS wins cleanly",
        size_axis="Small (3.5 Flash-Lite) -> Large (4 Neon) cascade",
        verdict="MANAGED GEMINI (First-Party MaaS + Small->Large Routing)",
        why="Zero idle GPU, native ADK/VPC-SC/CMEK, ~73% routing cut.",
    ),
    ScenarioVerdict(
        id=2,
        name="Partner Audit Desk on Claude (EU)",
        workload="120K req/mo; team standardized on Claude prompts in EU",
        ops_axis="Zero GPU ops; unified Cloud Billing & GCP IAM",
        security_axis="Google sole-processor VPC-SC + EU data residency",
        traffic_axis="Pay-per-token (+10% EU); 24-48h Marketplace approval",
        size_axis="Claude Haiku 5.5 triage + Claude Sonnet 5.5 audit",
        verdict="PARTNER MAAS (Google-Managed Agent Platform, eu endpoint)",
        why="Keeps GCP VPC-SC/IAM boundary; avoids vendor-managed gap.",
    ),
    ScenarioVerdict(
        id=3,
        name="Customs Manifest LoRA Extractor",
        workload="2.5M steady req/mo; fine-tuned LoRA on proprietary data",
        ops_axis="Platform team owns vLLM serving & autoscaling",
        security_axis="Custom weights + Private Service Connect in own VPC",
        traffic_axis="High sustained load -> 2x L4 CUD beats pay-per-token",
        size_axis="Small fine-tuned open model (Gemma 4 / Llama 8B LoRA)",
        verdict="SELF-DEPLOYED OPEN MODEL (Private Endpoint / GKE + vLLM)",
        why="Custom weights + private VPC + lower TCO at 2.5M req/mo.",
    ),
    ScenarioVerdict(
        id=4,
        name="Nightly Spiky Open-Weight Tagging",
        workload="80K bursty req/mo; open weights mandated, minimal ops",
        ops_axis="Minimal ops; no 24/7 GPU cluster to babysit",
        security_axis="Standard open -> Open MaaS; custom -> Cloud Run GPU",
        traffic_axis="Idle 22 hrs/day -> scale-to-zero avoids $593/mo idle",
        size_axis="Small open model (Gemma 4 26B MaaS or Cloud Run L4)",
        verdict="OPEN MODEL MAAS (standard) OR CLOUD RUN GPU (custom)",
        why="Open weights with $0 idle GPU tax & zero cluster ops.",
    ),
)


def token_cost_mo(model_key: str, requests_per_month: int, in_tokens: int, out_tokens: int) -> float:
    in_rate, out_rate = RATES_PER_MTOK[model_key]
    in_mtok = (requests_per_month * in_tokens) / 1_000_000.0
    out_mtok = (requests_per_month * out_tokens) / 1_000_000.0
    return round(in_mtok * in_rate + out_mtok * out_rate, 2)


def compute_breakeven(
    requests_per_month: int = 50_000,
    in_tokens: int = 800,
    out_tokens: int = 200,
    gpu_active_sec_per_req: float = 0.15,
) -> BreakevenResult:
    gemma_mo = token_cost_mo("gemma_4_26b_maas", requests_per_month, in_tokens, out_tokens)
    flash_mo = token_cost_mo("gemini_35_flash_lite", requests_per_month, in_tokens, out_tokens)
    claude_mo = token_cost_mo("claude_sonnet_55", requests_per_month, in_tokens, out_tokens)
    neon_mo = token_cost_mo("gemini_4_neon", requests_per_month, in_tokens, out_tokens)

    l4_single_mo = round(G2_STANDARD_4_ONDEMAND_HR * HOURS_PER_MONTH, 2)
    l4_ha_mo = round(2.0 * G2_STANDARD_4_CUD1Y_HR * HOURS_PER_MONTH, 2)
    cloud_run_mo = round(requests_per_month * gpu_active_sec_per_req * CLOUD_RUN_L4_PER_SEC, 2)

    flash_per_req = (
        (in_tokens * RATES_PER_MTOK["gemini_35_flash_lite"][0])
        + (out_tokens * RATES_PER_MTOK["gemini_35_flash_lite"][1])
    ) / 1_000_000.0
    cross_single = int(round(l4_single_mo / flash_per_req))
    cross_ha = int(round(l4_ha_mo / flash_per_req))

    return BreakevenResult(
        requests_per_month=requests_per_month,
        in_tokens=in_tokens,
        out_tokens=out_tokens,
        gemma_maas_mo=gemma_mo,
        flash_lite_mo=flash_mo,
        claude_sonnet_mo=claude_mo,
        gemini_neon_mo=neon_mo,
        l4_single_24x7_mo=l4_single_mo,
        l4_ha_cud1y_mo=l4_ha_mo,
        cloud_run_l4_mo=cloud_run_mo,
        crossover_single_vs_flash_lite=cross_single,
        crossover_ha_vs_flash_lite=cross_ha,
    )


def compute_routing(
    requests_per_month: int = 500_000,
    slm_share: float = 0.85,
    in_tokens: int = 800,
    out_tokens: int = 200,
) -> RoutingResult:
    slm_reqs = int(round(requests_per_month * slm_share))
    llm_reqs = requests_per_month - slm_reqs
    frontier_only = token_cost_mo("gemini_4_neon", requests_per_month, in_tokens, out_tokens)
    routed = round(
        token_cost_mo("gemini_35_flash_lite", slm_reqs, in_tokens, out_tokens)
        + token_cost_mo("gemini_4_neon", llm_reqs, in_tokens, out_tokens),
        2,
    )
    savings_pct = round(((frontier_only - routed) / frontier_only) * 100.0, 1) if frontier_only else 0.0
    frontier_ms = 1800
    routed_ms = int(round(slm_share * 165 + (1.0 - slm_share) * 1800))
    return RoutingResult(
        requests_per_month=requests_per_month,
        slm_share=slm_share,
        frontier_only_mo=frontier_only,
        routed_cascade_mo=routed,
        savings_pct=savings_pct,
        frontier_avg_ms=frontier_ms,
        routed_avg_ms=routed_ms,
    )


def render_overview() -> str:
    low = compute_breakeven(50_000)
    high = compute_breakeven(2_500_000)
    route = compute_routing(500_000, 0.85)
    lines = [
        "=== KESTREL DISPATCH :: MODEL GARDEN ARCHITECTURE SUMMARY ===",
        "Pricing verified 2026-11-26 (us-central1 / Global MaaS, 800in/200out)",
        "",
        "1. BREAK-EVEN ECONOMICS (Pay-per-Token MaaS vs 24/7 Self-Deployed L4)",
        f"   50K req/mo  (Spiky)  : Flash-Lite ${low.flash_lite_mo:6.2f} | 1x L4 24/7 ${low.l4_single_24x7_mo:7.2f}",
        f"   2.5M req/mo (Steady) : Flash-Lite ${high.flash_lite_mo:6.2f} | 2x L4 CUD  ${high.l4_ha_cud1y_mo:7.2f}",
        f"   Crossover vs Flash-Lite: ~{round(low.crossover_single_vs_flash_lite/1000)}K/mo (1x L4) | ~{low.crossover_ha_vs_flash_lite/1e6:.2f}M/mo (2x HA)",
        "",
        "2. SMALL -> LARGE MODEL ROUTING (500K Dispatch req/mo, 85% / 15%)",
        f"   All Gemini 4 Neon    : ${route.frontier_only_mo:8.2f}/mo  (~{route.frontier_avg_ms} ms avg)",
        f"   85% Lite + 15% Neon  : ${route.routed_cascade_mo:8.2f}/mo  (~{route.routed_avg_ms} ms avg, -{route.savings_pct:.1f}%)",
        "",
        "3. FOUR KESTREL SCENARIO VERDICTS",
        "   [1] Public Triage (spiky, VPC-SC)  -> Managed Gemini + SLM->LLM",
        "   [2] EU Audit Desk (Claude, IAM)    -> Partner MaaS (Agent Platform)",
        "   [3] Customs LoRA (2.5M, priv VPC)  -> Self-Deployed Open (PSC/GKE)",
        "   [4] Nightly Open Tagging (bursty)  -> Open MaaS or Cloud Run GPU",
        "====================================================================",
    ]
    return "\n".join(lines)


def render_breakeven(requests_per_month: int, in_tokens: int = 800, out_tokens: int = 200) -> str:
    r = compute_breakeven(requests_per_month, in_tokens, out_tokens)
    ratio_1 = r.l4_single_24x7_mo / r.flash_lite_mo if r.flash_lite_mo else 0.0
    ratio_2 = r.l4_ha_cud1y_mo / r.flash_lite_mo if r.flash_lite_mo else 0.0
    if r.l4_ha_cud1y_mo < r.flash_lite_mo:
        verdict = "VERDICT: Self-deployed 2x L4 HA CUD wins on sustained volume TCO."
    elif r.l4_single_24x7_mo < r.flash_lite_mo:
        verdict = "VERDICT: 1x L4 beats Flash-Lite; add HA (2x) above ~1.44M req/mo."
    else:
        verdict = "VERDICT: Pay-per-token MaaS wins cleanly; 24/7 GPU wastes idle $$."

    tag_1 = f"{ratio_1:.1f}x vs Lite" if ratio_1 >= 1.0 else f"-{(1-ratio_1)*100:.0f}% vs Lite"
    tag_2 = f"{ratio_2:.1f}x vs Lite" if ratio_2 >= 1.0 else f"-{(1-ratio_2)*100:.0f}% vs Lite"

    lines = [
        f"=== MODEL GARDEN BREAK-EVEN :: {requests_per_month:,} REQ/MO ===",
        f"Prompt profile: {in_tokens} input + {out_tokens} output tokens/req (us-central1)",
        "",
        "Deployment Option                     Monthly USD   Idle Cost / Note",
        "------------------------------------------------------------------------",
        f"Gemma 4 26B (Open Model MaaS)       ${r.gemma_maas_mo:10.2f}   $0 idle ($0.15/$0.60)",
        f"Gemini 3.5 Flash-Lite (Managed)     ${r.flash_lite_mo:10.2f}   $0 idle ($0.30/$2.50)",
        f"Claude Sonnet 5.5 (Partner MaaS)    ${r.claude_sonnet_mo:10.2f}   $0 idle (+10% us/eu)",
        f"Gemini 4 Neon (Managed Frontier)    ${r.gemini_neon_mo:10.2f}   $0 idle ($3.00/$15)",
        f"Cloud Run GPU L4 (scale-to-zero)    ${r.cloud_run_l4_mo:10.2f}   $0 idle (active GPU)",
        f"1x L4 Dedicated Endpoint (24/7)     ${r.l4_single_24x7_mo:10.2f}   24/7 ({tag_1})",
        f"2x L4 HA Endpoint (1-yr CUD 24/7)   ${r.l4_ha_cud1y_mo:10.2f}   24/7 ({tag_2})",
        "------------------------------------------------------------------------",
        f"Crossover vs Flash-Lite: {r.crossover_single_vs_flash_lite:,} req/mo (1x L4) | "
        f"{r.crossover_ha_vs_flash_lite:,} (2x HA)",
        verdict,
    ]
    return "\n".join(lines)


def render_routing(requests_per_month: int = 500_000, slm_share: float = 0.85) -> str:
    r = compute_routing(requests_per_month, slm_share)
    slm_pct = int(round(slm_share * 100))
    llm_pct = 100 - slm_pct
    lines = [
        f"=== SMALL vs LARGE MODEL ROUTING :: {requests_per_month:,} REQ/MO ===",
        "Architecture Center pattern: SLM for routine steps -> LLM for reasoning",
        "",
        "Strategy                          Monthly USD   Avg Lat   Delta",
        "------------------------------------------------------------------------",
        f"Single Frontier (Gemini 4 Neon)   ${r.frontier_only_mo:10.2f}   {r.frontier_avg_ms:4d} ms   baseline",
        f"Cascade ({slm_pct}% Lite + {llm_pct}% Neon)     ${r.routed_cascade_mo:10.2f}   {r.routed_avg_ms:4d} ms   -{r.savings_pct:.1f}% cost",
        "------------------------------------------------------------------------",
        "SMALL / LITE (Gemini 3.5 Flash-Lite, Claude Haiku 5.5, Gemma 4):",
        "  - Intent routing, JSON extraction, PII scrubbing, sub-200ms steps",
        "LARGE / FRONTIER (Gemini 4 Neon/Carbon, Claude Sonnet/Opus 5.5):",
        "  - Multi-step planning, policy adjudication, nuanced code & synthesis",
        "ADK pattern: AgentTool tiering or RoutedLlm (experimental)",
    ]
    return "\n".join(lines)


def render_scenarios(scenario_id: int | None = None) -> str:
    if scenario_id is not None:
        matches = [s for s in KESTREL_SCENARIOS if s.id == scenario_id]
        if not matches:
            raise ValueError(f"Unknown scenario id: {scenario_id}")
        s = matches[0]
        lines = [
            f"=== KESTREL SCENARIO {s.id} / 4 :: {s.name.upper()} ===",
            f"Workload : {s.workload}",
            "",
            "4-AXIS EVALUATION:",
            f"  1. Ops Overhead : {s.ops_axis}",
            f"  2. Security/VPC : {s.security_axis}",
            f"  3. Traffic/Cost : {s.traffic_axis}",
            f"  4. Model Size   : {s.size_axis}",
            "",
            f"DECISION : {s.verdict}",
            f"REASON   : {s.why}",
        ]
        return "\n".join(lines)

    lines = [
        "=== KESTREL COURIERS :: 4-SCENARIO MODEL GARDEN MATRIX ===",
        "",
    ]
    for s in KESTREL_SCENARIOS:
        lines.append(f"[{s.id}] {s.name}")
        lines.append(f"    Axes   : {s.ops_axis[:62]}")
        lines.append(f"    Pick   : {s.verdict}")
        lines.append(f"    Why    : {s.why}")
    return "\n".join(lines)


def render_traps() -> str:
    lines = [
        "=== SECTION 3.1 NAMED EXAM TRAPS :: MODEL GARDEN SELECTION ===",
        "",
        "TRAP 1: 'Self-deploy open weights to save money' on spiky traffic",
        "  -> 24/7 L4 GPU costs ~$593/mo vs ~$37/mo Flash-Lite at 50K req/mo.",
        "  -> Pick MaaS (or Cloud Run GPU scale-to-zero) for low/bursty load.",
        "",
        "TRAP 2: Self-deploying just for VPC-SC + least operational overhead",
        "  -> Managed Gemini & Google-managed Partner MaaS support VPC-SC",
        "     with zero GPU ops. Self-deploy only for custom weights/private VPC.",
        "",
        "TRAP 3: Assuming Partner MaaS works in any region or on Free Trial",
        "  -> Claude 5+ is global/us/eu (+10% non-global), needs 24-48h",
        "     Marketplace entitlement, and $300 Free Trial excludes MaaS.",
        "",
        "TRAP 4: Running one frontier LLM on every sub-agent step (or Gemini",
        "  on Cloud Run/GKE) -> Route simple steps to SLM; Gemini is API-only!",
    ]
    return "\n".join(lines)


def check_layout(text: str) -> tuple[int, int]:
    rows = text.splitlines()
    max_w = max((len(r) for r in rows), default=0)
    return max_w, len(rows)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Kestrel Couriers Model Garden Decision Workbench")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("overview", help="Executive summary of break-even, routing, and 4 scenarios")

    be = sub.add_parser("breakeven", help="Compare MaaS vs self-deployed GPU monthly cost")
    be.add_argument("--requests", type=int, default=50_000, help="Monthly requests (default 50000)")
    be.add_argument("--in-tokens", type=int, default=800, help="Avg input tokens/req (default 800)")
    be.add_argument("--out-tokens", type=int, default=200, help="Avg output tokens/req (default 200)")

    rt = sub.add_parser("routing", help="Compare frontier-only vs Small->Large model routing")
    rt.add_argument("--requests", type=int, default=500_000, help="Monthly requests (default 500000)")
    rt.add_argument("--slm-share", type=float, default=0.85, help="Fraction routed to SLM (default 0.85)")

    sc = sub.add_parser("scenarios", help="Evaluate the 4 Kestrel Couriers scenarios")
    sc.add_argument("--id", type=int, choices=[1, 2, 3, 4], default=None, help="Single scenario 1-4")

    sub.add_parser("traps", help="Show the 4 named Section 3.1 exam traps")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "overview":
        out = render_overview()
    elif args.cmd == "breakeven":
        out = render_breakeven(args.requests, args.in_tokens, args.out_tokens)
    elif args.cmd == "routing":
        out = render_routing(args.requests, args.slm_share)
    elif args.cmd == "scenarios":
        out = render_scenarios(args.id)
    elif args.cmd == "traps":
        out = render_traps()
    else:
        return 2
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
