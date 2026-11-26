#!/usr/bin/env python3
"""Kestrel Couriers Dispatch — Deployment Runtime Selector Workbench (L8.1).

Stdlib-only Python 3.12 CLI evaluating Google Cloud's three agent deployment
runtimes for Exam Section 4.2:
  1. Agent Runtime (formerly Vertex AI Agent Engine)
  2. Cloud Run (Services, Jobs, Worker Pools, Instances)
  3. Google Kubernetes Engine (GKE — Autopilot & Standard)

Every screen is formatted to <= 76 columns wide and <= 24 rows high for
wrap-free 22 pt terminal capture on 1920x1080.

Subcommands:
  overview                    3-runtime scoreboard + 3-step decision rule
  limits                      Hard limits matrix (GPU, MCP, CPU, timeouts)
  costs                       Cost models, free tiers, and traffic shapes
  scenarios [--id 1..6]       6 Kestrel & enterprise scenarios (2 per runtime)
  traps                       5 named Section 4.2 runtime exam traps
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from dataclasses import dataclass
from typing import Sequence

MAX_COLS = 76
MAX_ROWS = 24


@dataclass(frozen=True)
class WorkloadSpec:
    """Structured constraints fed into the 3-step runtime decision engine."""

    # Step 1 — Hard limits that force GKE
    gpus_per_instance: int = 0
    needs_h100_b200_or_tpu: bool = False
    needs_gvisor_or_microvm_pods: bool = False
    needs_statefulsets_or_mesh: bool = False
    needs_hybrid_k8s_or_cud_scale: bool = False
    # Step 2 — Hard limits / shapes that force Cloud Run
    hosts_custom_mcp_server: bool = False
    needs_non_contract_http_or_lang: bool = False
    needs_batch_job_or_worker_pool: bool = False
    max_request_minutes: int = 2
    # Step 3 — Managed agent features & least ops (Agent Runtime)
    wants_least_ops_managed_agent: bool = False
    uses_agent_platform_suite: bool = False
    needs_cmek: bool = False
    # Guardrail trap check
    attempts_self_host_gemini: bool = False


@dataclass(frozen=True)
class DecisionResult:
    """Output of the 3-step runtime decision engine."""

    runtime: str
    step_hit: str
    reasons: tuple[str, ...]
    disqualified: tuple[str, ...]


def choose_runtime(spec: WorkloadSpec) -> DecisionResult:
    """Route a workload through the 3-Step Runtime Decision Tree.

    Step 1 (GKE hard triggers): >1 GPU/instance, H100/B200/TPU, gVisor/microVM
      sandbox pods, StatefulSets/Persistent Disks/Cloud Service Mesh, or
      hybrid K8s / steady-state CUD cluster scale.
    Step 2 (Cloud Run triggers): Custom MCP server hosting, single L4/RTX PRO
      6000 GPU (<=1 GPU), batch Jobs (>60m up to 7d) or queue Worker Pools,
      or custom non-contract container HTTP/WebSocket services.
    Step 3 (Agent Runtime default for managed agents): Turnkey ADK/LangGraph/
      CrewAI hosting with built-in Agent Identity, Sessions, Memory Bank,
      Code Execution, Registry, and least operational overhead.
    """
    if spec.attempts_self_host_gemini:
        raise ValueError(
            "Gemini models are API-only on Agent Platform and can NEVER "
            "be self-hosted on Cloud Run or GKE."
        )

    gke_reasons: list[str] = []
    if spec.gpus_per_instance > 1:
        gke_reasons.append(f"{spec.gpus_per_instance}x GPU/pod (>1 Cloud Run cap)")
    if spec.needs_h100_b200_or_tpu:
        gke_reasons.append("H100/B200/TPU hardware")
    if spec.needs_gvisor_or_microvm_pods:
        gke_reasons.append("gVisor Agent Sandbox pods")
    if spec.needs_statefulsets_or_mesh:
        gke_reasons.append("StatefulSets + PDs / Mesh")
    if spec.needs_hybrid_k8s_or_cud_scale:
        gke_reasons.append("Hybrid K8s + 24/7 CUDs/Spot")

    if gke_reasons:
        return DecisionResult(
            runtime="GKE",
            step_hit="Step 1 -> GKE Hard Triggers",
            reasons=tuple(gke_reasons),
            disqualified=(
                "Agent Runtime: 0 GPUs, no gVisor/K8s pods, no StatefulSets",
                "Cloud Run: max 1 GPU (L4/RTX6000), no H100/TPU, no PDs/mesh",
            ),
        )

    run_reasons: list[str] = []
    if spec.hosts_custom_mcp_server:
        run_reasons.append("Custom Streamable HTTP MCP")
    if spec.gpus_per_instance == 1:
        run_reasons.append("1x L4/RTX6000 ($0/hr idle)")
    if spec.needs_batch_job_or_worker_pool:
        run_reasons.append("Jobs (<=7d) or Worker Pools")
    if spec.needs_non_contract_http_or_lang:
        run_reasons.append("Custom container HTTP/WS")
    if spec.max_request_minutes > 15:
        run_reasons.append(f"{spec.max_request_minutes}m run (>15m AR cap)")

    if run_reasons:
        return DecisionResult(
            runtime="Cloud Run",
            step_hit="Step 2 -> Cloud Run Container/MCP/1-GPU",
            reasons=tuple(run_reasons),
            disqualified=(
                "Agent Runtime: no custom MCP hosting, 0 GPUs, 15m stream cap",
                "GKE: unnecessary cluster/YAML ops for serverless workload",
            ),
        )

    ar_reasons: list[str] = []
    if spec.wants_least_ops_managed_agent:
        ar_reasons.append("Least ops (zero K8s/YAML)")
    if spec.uses_agent_platform_suite:
        ar_reasons.append("Identity, Sessions, Memory")
    if spec.needs_cmek:
        ar_reasons.append("Single-region CMEK")
    if not ar_reasons:
        ar_reasons.append("Opinionated managed runtime for standard agents")

    return DecisionResult(
        runtime="Agent Runtime",
        step_hit="Step 3 -> Managed Agent Suite & Least Ops",
        reasons=tuple(ar_reasons),
        disqualified=(
            "Cloud Run: requires wiring external sessions & manual plumbing",
            "GKE: heavy cluster/manifest overhead violates least-ops goal",
        ),
    )


@dataclass(frozen=True)
class RuntimeScenario:
    idx: int
    title: str
    expected_runtime: str
    sub_variant: str
    spec: WorkloadSpec
    brief: str
    config_note: str
    eliminated: tuple[str, ...]


SCENARIOS: tuple[RuntimeScenario, ...] = (
    RuntimeScenario(
        idx=1,
        title="Kestrel Dispatch Core Support Desk",
        expected_runtime="Agent Runtime",
        sub_variant="Managed ADK (Python)",
        spec=WorkloadSpec(
            wants_least_ops_managed_agent=True,
            uses_agent_platform_suite=True,
        ),
        brief=(
            "Python ADK agent needing Agent Identity, Managed Sessions, "
            "Memory Bank, burst scaling, and least operational overhead."
        ),
        config_note="min_instances=1 (0.4s warm) or 0 ($0 idle); concurrency=36",
        eliminated=(
            "Cloud Run: manual session URI wiring + no turnkey agent console",
            "GKE: heavy cluster, YAML & RBAC ops violate least-ops goal",
        ),
    ),
    RuntimeScenario(
        idx=2,
        title="Kestrel EU Compliance Claims Triage",
        expected_runtime="Agent Runtime",
        sub_variant="Single Region + CMEK",
        spec=WorkloadSpec(
            wants_least_ops_managed_agent=True,
            uses_agent_platform_suite=True,
            needs_cmek=True,
        ),
        brief=(
            "Regulated ADK agent with CMEK residency, canary revisions, "
            "Code Execution sandbox, and Gemini Enterprise publishing."
        ),
        config_note="Deploy to single region (e.g. europe-west3); 950 rev cap",
        eliminated=(
            "Agent Runtime (multi-region eu): CMEK barred on multi-region!",
            "Cloud Run / GKE: no one-click Gemini Enterprise + managed evals",
        ),
    ),
    RuntimeScenario(
        idx=3,
        title="Kestrel Internal Customs MCP Server",
        expected_runtime="Cloud Run",
        sub_variant="Cloud Run Service",
        spec=WorkloadSpec(
            hosts_custom_mcp_server=True,
            needs_non_contract_http_or_lang=True,
        ),
        brief=(
            "Stateless Streamable HTTP MCP server wrapping internal API "
            "with --ingress=internal, IAM auth, and $0/hr idle scaling."
        ),
        config_note="--ingress=internal --no-allow-unauthenticated --min=0",
        eliminated=(
            "Agent Runtime: cannot host custom MCP servers (hard limit!)",
            "Cloud Run Jobs: batch only, cannot expose HTTP MCP endpoints",
            "GKE: cluster fee & ops overkill for sporadic internal HTTP",
        ),
    ),
    RuntimeScenario(
        idx=4,
        title="Kestrel Gemma 4 Triage & Nightly Eval",
        expected_runtime="Cloud Run",
        sub_variant="1x L4 Service + Job",
        spec=WorkloadSpec(
            gpus_per_instance=1,
            needs_batch_job_or_worker_pool=True,
            max_request_minutes=180,
        ),
        brief=(
            "Self-host Gemma 4 on 1x L4 GPU scaling to $0/hr idle PLUS "
            "a 3-hour nightly batch evaluation run with zero cluster ops."
        ),
        config_note="Service: 1x L4 (--no-gpu-zonal-redundancy); Job: <=7d",
        eliminated=(
            "Agent Runtime: 0 GPU support + 15-min streaming timeout cap",
            "Cloud Run Service alone: 60-min HTTP cap kills 3-hr batch!",
            "GKE: unneeded cluster overhead for 1x L4 + nightly batch",
        ),
    ),
    RuntimeScenario(
        idx=5,
        title="Untrusted Code + 70B Open Model Pool",
        expected_runtime="GKE",
        sub_variant="Autopilot/Std + gVisor",
        spec=WorkloadSpec(
            gpus_per_instance=4,
            needs_h100_b200_or_tpu=True,
            needs_gvisor_or_microvm_pods=True,
        ),
        brief=(
            "Serve a 70B open model across 4x H100 GPUs (tensor parallel) "
            "and run untrusted code in gVisor Agent Sandbox warm pools."
        ),
        config_note="GKE GPU node pool (4x H100) + gVisor SandboxWarmPool",
        eliminated=(
            "Agent Runtime: 0 GPUs, no gVisor pods, no custom NetworkPolicy",
            "Cloud Run: max 1 GPU/instance (L4/RTX6000), no H100/TPU/pods",
        ),
    ),
    RuntimeScenario(
        idx=6,
        title="24/7 Stateful Fleet + Mesh + Hybrid K8s",
        expected_runtime="GKE",
        sub_variant="Standard / Autopilot",
        spec=WorkloadSpec(
            needs_statefulsets_or_mesh=True,
            needs_hybrid_k8s_or_cud_scale=True,
        ),
        brief=(
            "High-volume 24/7 fleet needing StatefulSets + Persistent "
            "Disks, Cloud Service Mesh sidecars, CUDs/Spot & K8s portability."
        ),
        config_note="GKE + Workload Identity + StatefulSets + Compute CUDs",
        eliminated=(
            "Agent Runtime: no StatefulSets, no custom service mesh/sidecars",
            "Cloud Run: ephemeral disk only (GCS FUSE/NFS), no full mesh",
        ),
    ),
)


@dataclass(frozen=True)
class ExamTrap:
    idx: int
    name: str
    trap_detail: str
    fix_detail: str


TRAPS: tuple[ExamTrap, ...] = (
    ExamTrap(
        idx=1,
        name="Hosting a Custom MCP Server on Agent Runtime",
        trap_detail="Agent Runtime calls MCP tools; it CANNOT host MCP servers.",
        fix_detail="Host custom Streamable HTTP MCP on Cloud Run Service or GKE.",
    ),
    ExamTrap(
        idx=2,
        name="Self-Hosting Gemini on Cloud Run or GKE",
        trap_detail="Gemini is API-only on Agent Platform (NEVER self-hosted).",
        fix_detail="Use Cloud Run (1 GPU) or GKE (multi-GPU/TPU) for open models.",
    ),
    ExamTrap(
        idx=3,
        name="Cloud Run ADK Without Session URI or >60m HTTP",
        trap_detail="No --session_service_uri -> InMemory lost; HTTP caps at 60m.",
        fix_detail="Pass agentengine://<id> or Cloud SQL; use Jobs (<=7d) >60m.",
    ),
    ExamTrap(
        idx=4,
        name="GKE for Least Ops or Cloud Run for Multi-GPU",
        trap_detail="GKE adds cluster ops; Cloud Run caps at 1 GPU (L4/RTX6000).",
        fix_detail="Simple ADK + least ops -> Agent Runtime; >1 GPU/H100 -> GKE.",
    ),
    ExamTrap(
        idx=5,
        name="Outdated Agent Runtime Myths (Python/CMEK/Idle)",
        trap_detail="AR runs Dockerfiles via contract; CMEK fails multi-region!",
        fix_detail="AR still has 0 GPUs, 32MiB cap, 15m stream; idle isn't billed.",
    ),
)


def _rule(char: str = "-") -> str:
    return char * 74


def _assert_bounds(lines: list[str], screen: str) -> str:
    if len(lines) > MAX_ROWS:
        raise ValueError(f"{screen}: {len(lines)} rows > {MAX_ROWS}")
    for i, ln in enumerate(lines, 1):
        if len(ln) > MAX_COLS:
            raise ValueError(f"{screen} L{i}: {len(ln)} cols > {MAX_COLS}: {ln!r}")
    return "\n".join(lines)


def render_overview() -> str:
    lines = [
        "KESTREL DISPATCH :: DEPLOYMENT RUNTIME SCOREBOARD (EXAM SECTION 4.2)",
        _rule("="),
        "Runtime        | Best For                       | Hard Ceiling / Ops",
        _rule("-"),
        "Agent Runtime  | Turnkey ADK/LangGraph + Suite  | 0 GPU, no MCP host",
        "(Agent Engine) | Identity, Sessions, Memory     | 15m stream, 32 MiB",
        "Cloud Run      | Custom MCP, any lang/container | Max 1 GPU (L4/6000)",
        "Svc/Job/Pool   | 1x GPU open model, $0/hr idle  | 60m HTTP / 7d Job",
        "GKE            | >1 GPU, H100/B200/TPU, gVisor  | Highest ops surface",
        "Autopilot/Std  | StatefulSets, Mesh, 24/7 CUDs  | $0.10/h (1st free)",
        _rule("-"),
        "3-STEP DECISION TREE (STOP AT FIRST MATCH):",
        "  1. >1 GPU, H100/TPU, gVisor pods, StatefulSets, Mesh?  -> GKE",
        "  2. Custom MCP host, 1x GPU, Jobs/Pools, custom HTTP?   -> Cloud Run",
        "  3. Managed agent suite + least operational overhead?   -> Agent RT",
        _rule("-"),
        "GEMINI RULE: Gemini is API-only (NEVER self-hosted on Run or GKE).",
        "SHARED SUITE: Cloud Run & GKE can still call Managed Sessions/Memory.",
    ]
    return _assert_bounds(lines, "overview")


def render_limits() -> str:
    lines = [
        "HARD LIMITS MATRIX :: VERIFIED LIVE 2026-11-26 (SECTION 4.2)",
        _rule("="),
        "Limit / Spec       | Agent Runtime     | Cloud Run        | GKE",
        _rule("-"),
        "GPU / Accelerator  | NONE (CPU/RAM)    | Max 1 (L4/6000)  | Multi/TPU",
        "Custom MCP Server  | NOT supported     | Services (HTTP)  | Yes (K8s)",
        "CPU / RAM per inst | 1-8 vCPU, 1-32GiB | 8 vCPU, 32 GiB*  | Node size",
        "Max Timeout        | 15m strm / 10m bi | 60m Svc / 7d Job | Unbounded",
        "HTTP Payload Cap   | 32 MiB (~24 B64)  | 32MiB H1 / unl H2| Custom",
        "Persistent Storage | Sessions/Mem Bank | Ephem/GCS/NFS    | PDs/State",
        "Containers / Lang  | 6 srcs (Contract) | Any OCI image    | Any OCI",
        "VPC-SC / Scaling   | 0-75 / 100 VPC-SC | internal=404 pre | NetPolicy",
        "CMEK Residency     | Single region only| Regional CMEK    | Regional",
        "Sandbox Isolation  | Code Exec Sandbox | Run Sandbox      | gVisor/VM",
        _rule("-"),
        "*Cloud Run RTX PRO 6000 full GPU requires >=20 vCPU & 80 GiB RAM.",
        "ADK on Cloud Run without --session_service_uri -> InMemory (lost!).",
        "Agent Runtime VPC-SC/PSC-I caps max_instances at 100 (vs 1,000).",
    ]
    return _assert_bounds(lines, "limits")


def render_costs() -> str:
    lines = [
        "COST MODELS & TRAFFIC SHAPES :: US-CENTRAL1 VERIFIED 2026-11-26",
        _rule("="),
        "Runtime       | Active Compute / RAM      | Idle & Free Tier",
        _rule("-"),
        "Agent Runtime | $0.085/vCPU-h             | Idle turns NOT billed",
        "              | $0.009/GiB-h              | min=0 -> $0/hr idle",
        "              | $0.30/GiB-mo Sess/Mem     | +1 vCPU-h / 3M R, 1M W",
        _rule("-"),
        "Cloud Run     | Req: $0.086/vCPU-h, .009G | min=0 -> $0/hr idle",
        "(Services)    | Inst: $0.065/vCPU-h       | Free: 180k vCPU-s/mo",
        "(GPU / Pools) | L4 $0.672/h (non-zonal)   | +360k GiB-s, 2M reqs",
        "              | RTX6000 $1.315/h; CUDs ok | WorkerPool $0.0405/h",
        _rule("-"),
        "GKE           | Autopilot: $0.0445/vCPU-h | Mgmt: $0.10/cluster-h",
        "(Autopilot/   |   $0.0049/GiB-h (per-Pod) | Free Tier: $74.40/mo",
        " Standard)    | Spot: 60-91% off + CUDs   | (1 Autopilot/zonal)",
        _rule("-"),
        "TRAFFIC RULE: Spiky / idle -> Agent Runtime or Cloud Run ($0 idle).",
        "Steady 24/7 high-volume or multi-GPU -> GKE + CUDs / Spot wins TCO.",
    ]
    return _assert_bounds(lines, "costs")


def render_scenarios_all() -> str:
    lines = [
        "KESTREL & ENTERPRISE SCENARIOS :: 6 CASES (2 PER RUNTIME)",
        _rule("="),
        "ID | Scenario                              | Verdict       | Step",
        _rule("-"),
    ]
    for sc in SCENARIOS:
        res = choose_runtime(sc.spec)
        assert res.runtime == sc.expected_runtime
        step_short = res.step_hit.split("->")[0].strip()
        lines.append(
            f"[{sc.idx}] {sc.title:<37s} | {res.runtime:<13s} | {step_short}"
        )
    lines.extend(
        [
            _rule("-"),
            "COVERAGE: [1,2] Agent Runtime | [3,4] Cloud Run | [5,6] GKE",
            "Run `python3 runtime_selector.py scenarios --id N` for trace.",
        ]
    )
    return _assert_bounds(lines, "scenarios")


def render_scenario_detail(scenario_id: int) -> str:
    match = [sc for sc in SCENARIOS if sc.idx == scenario_id]
    if not match:
        raise ValueError(f"Scenario ID must be 1..{len(SCENARIOS)}, got {scenario_id}")
    sc = match[0]
    res = choose_runtime(sc.spec)
    assert res.runtime == sc.expected_runtime

    wrapped_brief = textwrap.wrap(sc.brief, width=65)
    brief_lines = [
        f"BRIEF  : {wrapped_brief[0]}",
        *(f"         {ln}" for ln in wrapped_brief[1:]),
    ]

    step1 = "YES -> GKE" if res.runtime == "GKE" else "NO"
    step2 = (
        "SKIP"
        if res.runtime == "GKE"
        else ("YES -> Cloud Run" if res.runtime == "Cloud Run" else "NO")
    )
    step3 = "YES -> Agent Runtime" if res.runtime == "Agent Runtime" else "SKIP"

    why_wrapped = textwrap.wrap("; ".join(res.reasons), width=65)
    why_lines = [
        f"WHY    : {why_wrapped[0]}",
        *(f"         {ln}" for ln in why_wrapped[1:]),
    ]

    lines = [
        f"SCENARIO [{sc.idx}/6] :: {sc.title.upper()}",
        _rule("="),
        *brief_lines,
        _rule("-"),
        f"STEP 1 (Multi-GPU / H100-TPU / gVisor / StatefulSets) : {step1}",
        f"STEP 2 (Custom MCP / 1x GPU / Jobs-Pools / Custom HTTP): {step2}",
        f"STEP 3 (Managed Agent Suite + Least Ops Overhead)     : {step3}",
        _rule("-"),
        f"VERDICT: {res.runtime} ({sc.sub_variant})",
        *why_lines,
        f"CONFIG : {sc.config_note}",
        _rule("-"),
        "ELIMINATED DISTRACTORS:",
    ]
    for elim in sc.eliminated:
        lines.append(f"  x {elim}")
    return _assert_bounds(lines, f"scenario_{scenario_id}")


def render_traps() -> str:
    lines = [
        "FIVE NAMED EXAM TRAPS :: SECTION 4.2 RUNTIME SELECTION",
        _rule("="),
    ]
    for tr in TRAPS:
        lines.append(f"TRAP {tr.idx}: {tr.name}")
        lines.append(f"  x {tr.trap_detail}")
        lines.append(f"  + {tr.fix_detail}")
    lines.append(_rule("-"))
    lines.append("EXAM HABIT: Disqualify hard limits FIRST (GPU, MCP, Timeout, CMEK).")
    return _assert_bounds(lines, "traps")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Kestrel Dispatch Runtime Selector (L8.1)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("overview", help="3-runtime scoreboard and 3-step tree")
    sub.add_parser("limits", help="Hard limits comparison matrix")
    sub.add_parser("costs", help="Cost models, free tiers, and traffic shapes")
    sc = sub.add_parser("scenarios", help="6 exam scenarios (2 per runtime)")
    sc.add_argument("--id", type=int, choices=range(1, 7), help="Show one scenario")
    sub.add_parser("traps", help="5 named Section 4.2 exam traps")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "overview":
        print(render_overview())
    elif args.cmd == "limits":
        print(render_limits())
    elif args.cmd == "costs":
        print(render_costs())
    elif args.cmd == "scenarios":
        if args.id is None:
            print(render_scenarios_all())
        else:
            print(render_scenario_detail(args.id))
    elif args.cmd == "traps":
        print(render_traps())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
