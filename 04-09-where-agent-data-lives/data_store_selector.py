#!/usr/bin/env python3
"""Kestrel Couriers Dispatch — Agent Data Store Selector Workbench (Lesson L4.9).

Stdlib-only Python 3.12 CLI mapping Kestrel Dispatch's 7 agentic data workloads
across Google Cloud's 5 core storage services (Firestore, Cloud SQL, Memorystore,
BigQuery, Cloud Storage) plus Agent Platform Managed Sessions & Memory Bank and
the AlloyDB / Spanner scale-up boundary.

Every screen is strictly formatted to <= 76 columns wide and <= 24 rows high
for wrap-free display in standard 80x24 terminals.

Subcommands:
  overview                     7-workload architecture summary + runtime bridge
  matrix                       5 GCP stores + Managed S&MB + AlloyDB/Spanner
  kestrel-map [--bridge | --workload 1..7]
                               Detailed 7-workload map, runtime bridge, or dive
  scenarios [--id 1..5]        5 exam-style constraint scenarios & verdicts
  traps                        5 named Section 3.1 / 3.2 exam traps
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Sequence

MAX_COLS = 76
MAX_ROWS = 24


@dataclass(frozen=True)
class Workload:
    idx: int
    name: str
    pattern: str
    service: str
    adk_hook: str
    why: str
    avoid: str
    limit_note: str


@dataclass(frozen=True)
class Scenario:
    idx: int
    title: str
    runtime: str
    constraint: str
    verdict: str
    hook: str
    why: str
    eliminated: tuple[str, ...]


@dataclass(frozen=True)
class ExamTrap:
    idx: int
    name: str
    wrong_move: str
    right_move: str


KESTREL_WORKLOADS: tuple[Workload, ...] = (
    Workload(
        idx=1,
        name="Short-term session",
        pattern="Turn events + state",
        service="Agent Platform Sessions",
        adk_hook="VertexAiSessionService",
        why="Zero schema ops, 365d TTL, CMEK/VPC-SC, any GCP runtime.",
        avoid="InMemorySessionSvc (lost on recycle) or BigQuery (OLAP).",
        limit_note="100 writes/m, 300 appends/m; Cloud SQL alt on VPC/GKE.",
    ),
    Workload(
        idx=2,
        name="Customer memory",
        pattern="Cross-session facts",
        service="Memory Bank",
        adk_hook="VertexAiMemoryBankService",
        why="LLM extracts + consolidates facts; Preload/LoadMemoryTool.",
        avoid="Session state alone (per-thread) or static RAG corpus.",
        limit_note="Exact scope dict; no default TTL; $0.30/GiB-mo storage.",
    ),
    Workload(
        idx=3,
        name="Rate limit & cache",
        pattern="Sub-ms quota + ETA",
        service="Memorystore (Valkey/Redis)",
        adk_hook="TTL keys / adk-redis",
        why="Sub-ms RAM counters, tool & prompt cache, short locks.",
        avoid="Cloud SQL (locks) or Memorystore as sole financial ledger.",
        limit_note="Volatile RAM; Valkey 7.2-9.1 or Redis Cluster shards.",
    ),
    Workload(
        idx=4,
        name="Orders & refunds",
        pattern="Multi-row ACID ledger",
        service="Cloud SQL (PostgreSQL)",
        adk_hook="DatabaseSessionService / MCP",
        why="FKs, multi-row ACID, SELECT FOR UPDATE, pgvector.",
        avoid="Firestore (no SQL joins), Memorystore (RAM), BigQuery.",
        limit_note="Step up: AlloyDB (HTAP/ScaNN) or Spanner (global 99.999%).",
    ),
    Workload(
        idx=5,
        name="Ticket meta & UI",
        pattern="Flexible JSON + sync",
        service="Firestore (Native)",
        adk_hook="find_nearest + listeners",
        why="Serverless scale-to-zero, live UI sync, TTL, 2048d KNN.",
        avoid="Cloud SQL (schema churn, no UI sync); FS Session = Java.",
        limit_note="1 MiB Native doc cap (16 MiB Ent MongoDB); 99.999% MR.",
    ),
    Workload(
        idx=6,
        name="LLM logs & evals",
        pattern="Append telemetry + BI",
        service="BigQuery",
        adk_hook="BigQueryAgentAnalytics",
        why="Async Storage Write API (28 events, v_llm_response).",
        avoid="Cloud SQL (OLTP locks) or BigQuery as live session DB.",
        limit_note="--bq-analytics; BigQueryToolset WriteMode.BLOCKED.",
    ),
    Workload(
        idx=7,
        name="Damage photos/PDF",
        pattern="4 MB binary evidence",
        service="Cloud Storage (GCS)",
        adk_hook="GcsArtifactService",
        why="Immutable versioned blobs, 11-9s dur, Lifecycle + WORM.",
        avoid="Session state blobs (bloat) or Firestore (1 MiB cap!).",
        limit_note="user: spans sessions; Bucket & Object Retention Lock.",
    ),
)

SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        idx=1,
        title="Cloud Run Stateless Desk + Zero DB Ops",
        runtime="Cloud Run",
        constraint="Scale-to-zero; persistent sessions + user facts; least ops",
        verdict="Agent Platform Sessions + Memory Bank",
        hook="agentengine://<id> (--session & --memory_service_uri)",
        why="Zero schema/VM ops from Cloud Run; survives container recycle.",
        eliminated=(
            "InMemorySessionService: Cloud Run default without URI -> lost!",
            "Memorystore alone: volatile RAM; no LLM fact consolidation.",
            "BigQuery: O(seconds) OLAP latency; wrong for live turn state.",
        ),
    ),
    Scenario(
        idx=2,
        title="Refund ACID Ledger + Existing PG in VPC",
        runtime="GKE / Cloud Run",
        constraint="Atomic orders + refund ledger + idempotency + row locks",
        verdict="Cloud SQL for PostgreSQL (+ AlloyDB / Spanner boundary)",
        hook="postgresql+asyncpg:// (DatabaseSessionSvc) & MCP Toolbox",
        why="Multi-row ACID, foreign keys, SELECT FOR UPDATE, pgvector.",
        eliminated=(
            "Firestore: document store; not for multi-table SQL joins.",
            "Memorystore: RAM eviction risk; NEVER sole financial SoR.",
            "BigQuery: append-oriented warehouse; poor single-row updates.",
        ),
    ),
    Scenario(
        idx=3,
        title="Sub-ms Per-Tenant Rate Limit & Tool Cache",
        runtime="Agent Runtime / Cloud Run",
        constraint="100 calls/min quota + 60s carrier ETA cache under 1 ms",
        verdict="Memorystore (Valkey or Redis Cluster)",
        hook="Private IP + IAM + TLS; atomic INCR/EXPIRE & cache",
        why="Sub-millisecond in-memory ops with exact TTL auto-expiry.",
        eliminated=(
            "BigQuery: seconds-level query latency breaks hot path.",
            "Cloud Storage: immutable objects; slow for 60s counters.",
            "Cloud SQL: unnecessary disk/lock load for disposable keys.",
        ),
    ),
    Scenario(
        idx=4,
        title="4 MB Damage Photos (7-Yr WORM) + 50M LLM Events",
        runtime="Agent Runtime",
        constraint="4 MB photos/PDFs (7-yr WORM) + 90-day token/latency BI",
        verdict="Cloud Storage (GCS) + BigQuery",
        hook="GcsArtifactSvc + WORM Lock; BigQueryAgentAnalyticsPlugin",
        why="GCS offloads blobs with WORM; BQ streams 28 events async.",
        eliminated=(
            "Firestore: 1 MiB Native doc cap hard-rejects 4 MB photos!",
            "Cloud SQL: multi-MB blobs + 50M scans crush OLTP locks.",
            "Memorystore: volatile RAM cannot satisfy 7-yr WORM lock.",
        ),
    ),
    Scenario(
        idx=5,
        title="Evolving Carrier Tickets + Live UI + Vector Lookup",
        runtime="Cloud Run",
        constraint="Dynamic JSON per carrier, live UI sync, 30d TTL, 768d vec",
        verdict="Firestore (Native mode)",
        hook="Live listeners + TTL (~24h) + find_nearest (<=2048d)",
        why="Serverless scale-to-zero, strong reads, live UI & KNN.",
        eliminated=(
            "Cloud SQL: schema migrations, VM ops, no live browser sync.",
            "BigQuery: analytical latency; no live document listeners.",
            "Cloud Storage: no indexed JSON queries or sub-10ms reads.",
        ),
    ),
)

EXAM_TRAPS: tuple[ExamTrap, ...] = (
    ExamTrap(
        idx=1,
        name="BigQuery as Live OLTP Session Store",
        wrong_move="Store live turn state or single-row updates in BigQuery.",
        right_move="O(secs) OLAP! Use Sessions/Cloud SQL/Firestore; BQ=analytics.",
    ),
    ExamTrap(
        idx=2,
        name="Memorystore as Sole Durable Ledger",
        wrong_move="Keep financial refunds or audit records only in Valkey/Redis.",
        right_move="RAM evicts/volatile! Cache & limits only; ACID in Cloud SQL.",
    ),
    ExamTrap(
        idx=3,
        name="Blobs in Session State or Firestore",
        wrong_move="Put 4 MB photos in session JSON or Firestore docs (1 MiB!).",
        right_move="Offload blobs to GCS via ADK GcsArtifactService (versioned).",
    ),
    ExamTrap(
        idx=4,
        name="Cloud Run / GKE Default InMemory Fallback",
        wrong_move="Omit --session_service_uri (or assume Python FirestoreSess).",
        right_move="Pass agentengine:// or asyncpg://; FirestoreSess=Java only.",
    ),
    ExamTrap(
        idx=5,
        name="Ignoring Cloud SQL Scale-Up Boundary",
        wrong_move="Force global multi-region writes or HTAP ScaNN onto Cloud SQL.",
        right_move="AlloyDB = PG HTAP/ScaNN vectors; Spanner = global 99.999% SQL.",
    ),
)


def _rule(char: str = "-") -> str:
    return char * 74


def render_overview() -> str:
    lines = [
        _rule("="),
        " KESTREL DISPATCH :: AGENT DATA ARCHITECTURE OVERVIEW (L4.9)",
        _rule("="),
        " #  WORKLOAD              PRIMARY GCP STORE            ADK / CLI HOOK",
        _rule("-"),
        " 1  Short-term session    Agent Platform Sessions      VertexAiSessionSvc",
        " 2  Long-term memory      Memory Bank                  VertexAiMemoryBank",
        " 3  Rate limit & cache    Memorystore (Valkey/Redis)   Fast TTL / adk-redis",
        " 4  Orders & refunds      Cloud SQL (PostgreSQL)       DatabaseSession/MCP",
        " 5  Ticket meta & UI      Firestore (Native)           find_nearest/listen",
        " 6  LLM logs & evals      BigQuery (+ Agent Plugin)    v_llm_response/BQ",
        " 7  Damage photos / PDF   Cloud Storage (GCS)          GcsArtifactService",
        _rule("-"),
        " RUNTIME-TO-STORAGE BRIDGE:",
        "   Agent Runtime : Managed Sessions + Memory Bank + GCS + BQ + Tools",
        "   Cloud Run     : Managed S&MB (least ops) OR Cloud SQL / Firestore",
        "   GKE           : Managed/SQL/Firestore/Memorystore (+ PVs if K8s)",
        _rule("-"),
        " RULE: Separate hot cache, ACID ledger, binary blobs, and analytics.",
        " SCALE: Cloud SQL -> AlloyDB (HTAP/ScaNN) | Spanner (global 99.999%)",
        _rule("="),
    ]
    return "\n".join(lines)


def render_matrix() -> str:
    lines = [
        _rule("="),
        " GOOGLE CLOUD AGENT DATA STORES :: CAPABILITY & LIMIT MATRIX",
        _rule("="),
        " SERVICE        MODEL / LATENCY    KEY LIMITS & STRENGTHS",
        _rule("-"),
        " Firestore      NoSQL JSON / ms    Serverless, 1 MiB Native (16M Ent),",
        "                99.999% multi-reg  live UI sync, TTL (~24h), 2048d KNN",
        " Cloud SQL      ACID SQL / ms      PG/MySQL/SQLS, FKs, FOR UPDATE,",
        "                Regional HA VM     pgvector 0.8.5, DatabaseSessionSvc",
        " Memorystore    In-Memory / <1 ms  Valkey/Redis Cluster; rate limits,",
        "                Volatile RAM       tool/prompt cache; NOT sole ledger!",
        " BigQuery       OLAP Col / ~secs   Petabyte SQL, Storage Write API,",
        "                Serverless         28 events, v_llm_response, BQML",
        " Cloud Storage  Object / 10-50ms   Immutable blobs, 11-9s durability,",
        "                GcsArtifactSvc     Lifecycle, Bucket/Object WORM Lock",
        " Managed S&MB   Agent State / ms   Sessions (365d TTL) + Memory Bank",
        "                Zero schema ops    (LLM consolidate); any GCP runtime",
        _rule("-"),
        " SCALE-UP BOUNDARY:  AlloyDB = PG HTAP + ScaNN high-QPS vectors",
        "                     Spanner = Global multi-region ACID (99.999% SLA)",
        " ADK NOTE: FirestoreSessionService = Java only; adk-redis = community",
        _rule("="),
    ]
    return "\n".join(lines)


def render_kestrel_map() -> str:
    lines = [
        _rule("="),
        " KESTREL DISPATCH :: 7 WORKLOADS -> SERVICE & REASONING",
        _rule("="),
        " #  WORKLOAD             PRIMARY STORE              KEY REASON",
        _rule("-"),
        " 1  Short-term session   Agent Platform Sessions    Zero ops, 365d TTL",
        " 2  Customer memory      Memory Bank                LLM consolidate+vec",
        " 3  Rate limit & cache   Memorystore Valkey/Redis   <1 ms RAM counters",
        " 4  Orders & refunds     Cloud SQL (PostgreSQL)     Multi-row ACID lock",
        " 5  Ticket meta & UI     Firestore (Native)         Live UI + 2048d KNN",
        " 6  LLM logs & evals     BigQuery (+ BQ Plugin)     Async 28 events SQL",
        " 7  Damage photos/PDF    Cloud Storage (GCS)        GcsArtifactService",
        _rule("-"),
        " MANAGED MCP ENDPOINTS (verified 2026-11-26):",
        "   BigQuery  : bigquery.googleapis.com/mcp   GCS : storage.../mcp",
        "   Cloud SQL : sqladmin.googleapis.com/mcp   FS  : firestore.../mcp",
        "   Valkey    : memorystore.googleapis.com/mcp (Redis: redis.../mcp)",
        _rule("-"),
        " TIP: Run `kestrel-map --bridge` for Agent Runtime vs Cloud Run vs GKE",
        "      or  `kestrel-map --workload 7` for the photo/telemetry proof.",
        _rule("="),
    ]
    return "\n".join(lines)


def render_runtime_bridge() -> str:
    lines = [
        _rule("="),
        " RUNTIME-TO-STORAGE DECISION BRIDGE (AGENT RUNTIME / RUN / GKE)",
        _rule("="),
        " [1] AGENT RUNTIME (Managed-First Default)",
        "   Sessions/Memory : Auto-wired Agent Platform Sessions + Memory Bank",
        "   Files/Analytics : GcsArtifactService (GCS) + BQ Agent Analytics",
        "   Business/Cache  : Cloud SQL / Firestore / Memorystore via tools",
        _rule("-"),
        " [2] CLOUD RUN (Stateless Containers — Scale-to-Zero)",
        "   CAUTION: Omitting --session_service_uri falls back to InMemory!",
        "   Least Ops       : --session_service_uri=agentengine://<id> + MB",
        "   Existing SQL/VPC: DatabaseSessionService (postgresql+asyncpg://)",
        "   UI Sync / Cache : Firestore (docs/UI) + Memorystore (sub-ms cache)",
        _rule("-"),
        " [3] GKE (Ephemeral Pods — Full Cluster & VPC Control)",
        "   Default Pattern : Same external stores (Managed S&MB, SQL, FS, MS)",
        "   K8s-Native Only : StatefulSets / Persistent Volumes if required",
        _rule("-"),
        " AGENTS CLI: --session-type in_memory|cloud_sql|agent_platform_sessions",
        "             --memory-bank   --bq-analytics  (scaffolds BQ plugin)",
        _rule("="),
    ]
    return "\n".join(lines)


def render_workload_detail(idx: int) -> str:
    matches = [w for w in KESTREL_WORKLOADS if w.idx == idx]
    if not matches:
        raise ValueError(f"Unknown workload id: {idx} (expected 1..{len(KESTREL_WORKLOADS)})")
    w = matches[0]
    lines = [
        _rule("="),
        f" KESTREL WORKLOAD #{w.idx} :: {w.name.upper()}",
        _rule("="),
        f" PATTERN   : {w.pattern}",
        f" WINNER    : {w.service}",
        f" ADK HOOK  : {w.adk_hook}",
        _rule("-"),
        f" WHY       : {w.why}",
        f" AVOID     : {w.avoid}",
        f" LIMITS    : {w.limit_note}",
        _rule("-"),
    ]
    if w.idx == 7:
        lines.extend([
            " ARCHITECT DECISION PROOF (4 MB DAMAGE PHOTO + 50M EVENTS):",
            "   Firestore Native doc limit : 1 MiB (4 MB upload HARD FAILS!)",
            "   Session state inline blob  : Re-sent/loaded on every turn",
            "   Cloud SQL blobs + logs     : Inflates backups & OLTP locks",
            "   GCS GcsArtifactService     : Versioned gs:// URI in state",
            "   BigQuery Analytics Plugin  : Async Storage Write API (0 block)",
            "   Compliance + Cost          : Bucket/Object Lock + Lifecycle",
        ])
    else:
        lines.extend([
            " RUNTIME FIT:",
            "   Agent Runtime : Wire via native service or governed tool/MCP",
            "   Cloud Run/GKE : Pass explicit URI/client over private VPC/IAM",
        ])
    lines.append(_rule("="))
    return "\n".join(lines)


def render_scenarios(scenario_id: int | None = None) -> str:
    if scenario_id is None:
        lines = [
            _rule("="),
            " EXAM SCENARIO EVALUATOR :: 5 SECTION 3.1 / 3.2 WORKLOADS",
            _rule("="),
        ]
        for s in SCENARIOS:
            lines.append(f" [{s.idx}] {s.title}  ({s.runtime})")
            lines.append(f"     Need    : {s.constraint}")
            lines.append(f"     Verdict : {s.verdict}")
        lines.extend([
            _rule("-"),
            " Inspect any verdict + eliminated distractors: `scenarios --id 1..5`",
            _rule("="),
        ])
        return "\n".join(lines)

    matches = [s for s in SCENARIOS if s.idx == scenario_id]
    if not matches:
        raise ValueError(f"Unknown scenario id: {scenario_id} (expected 1..{len(SCENARIOS)})")
    s = matches[0]
    lines = [
        _rule("="),
        f" SCENARIO [{s.idx}] :: {s.title.upper()}",
        _rule("="),
        f" RUNTIME    : {s.runtime}",
        f" CONSTRAINT : {s.constraint}",
        _rule("-"),
        f" VERDICT    : {s.verdict}",
        f" ADK / GCP  : {s.hook}",
        f" REASON     : {s.why}",
        _rule("-"),
        " ELIMINATED DISTRACTORS:",
    ]
    for e in s.eliminated:
        lines.append(f"   x {e}")
    lines.append(_rule("="))
    return "\n".join(lines)


def render_traps() -> str:
    lines = [
        _rule("="),
        " FIVE NAMED SECTION 3.1 / 3.2 AGENT DATA EXAM TRAPS",
        _rule("="),
    ]
    for t in EXAM_TRAPS:
        lines.append(f" TRAP {t.idx}: {t.name}")
        lines.append(f"   x Wrong : {t.wrong_move}")
        lines.append(f"   + Right : {t.right_move}")
    lines.append(_rule("="))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="data_store_selector.py",
        description="Kestrel Dispatch Agent Data Store Selector Workbench (L4.9).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("overview", help="7-workload architecture summary + runtime bridge")
    sub.add_parser("matrix", help="5 GCP stores + Managed S&MB + AlloyDB/Spanner matrix")

    km = sub.add_parser("kestrel-map", help="Detailed 7-workload map, runtime bridge, or dive")
    km_grp = km.add_mutually_exclusive_group()
    km_grp.add_argument("--bridge", action="store_true", help="Show Agent Runtime / Cloud Run / GKE bridge")
    km_grp.add_argument("--workload", type=int, choices=range(1, 8), metavar="1..7", help="Inspect one workload")

    sc = sub.add_parser("scenarios", help="Evaluate 5 exam-style constraint scenarios")
    sc.add_argument("--id", type=int, choices=range(1, 6), metavar="1..5", help="Inspect one scenario verdict")

    sub.add_parser("traps", help="5 named Section 3.1 / 3.2 exam traps")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "overview":
        out = render_overview()
    elif args.command == "matrix":
        out = render_matrix()
    elif args.command == "kestrel-map":
        if args.bridge:
            out = render_runtime_bridge()
        elif args.workload is not None:
            out = render_workload_detail(args.workload)
        else:
            out = render_kestrel_map()
    elif args.command == "scenarios":
        out = render_scenarios(args.id)
    elif args.command == "traps":
        out = render_traps()
    else:
        raise ValueError(f"Unsupported command: {args.command}")

    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
