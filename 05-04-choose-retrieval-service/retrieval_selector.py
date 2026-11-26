#!/usr/bin/env python3
"""Kestrel Couriers Dispatch — Retrieval Service Selector Workbench (L5.4).

Stdlib-only Python 3.12 CLI evaluating Google Cloud's six retrieval services
for Exam Sections 3.2 and 1.2:
  1. Agent Search (Vertex AI Search / Discovery Engine)
  2. RAG Engine (managed ingestion, parsing, chunking, 6 vector DBs)
  3. Agent Retrieval (formerly Vector Search 2.0)
  4. Vector Search (1.0, ScaNN ANN index-as-a-service)
  5. Vectors in a Relational DB (Cloud SQL pgvector / AlloyDB ScaNN / Spanner)
  6. Memory Bank (VertexAiMemoryBankService)

Every screen is formatted to <= 76 columns wide and <= 24 rows high for
wrap-free display in standard 80x24 terminals.

Subcommands:
  overview                    6-service Retrieval Scoreboard (all 6 mapped)
  matrix                      6-service comparison table (ops, ACLs, scale)
  decide [--scenario 1..6]    5-question Elimination Tree or scenario trace
  scenarios [--id 1..6]       6 Kestrel & enterprise scenarios (1-to-1)
  traps                       5 named Section 3.2 & 1.2 exam traps
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Sequence

MAX_COLS = 76
MAX_ROWS = 24


@dataclass(frozen=True)
class DecisionProfile:
    """Boolean constraint profile walked by the 5-question elimination tree."""

    per_user_evolving_memory: bool = False
    transactional_sql_join: bool = False
    turnkey_saas_acls: bool = False
    managed_file_rag_pipeline: bool = False
    unified_hybrid_zero_vms: bool = False


@dataclass(frozen=True)
class RetrievalService:
    idx: int
    key: str
    name: str
    former_or_note: str
    ops_model: str
    winning_signal: str
    cost_or_scale: str
    exam_section: str


@dataclass(frozen=True)
class RetrievalScenario:
    idx: int
    title: str
    service_key: str
    verdict: str
    exam_tag: str
    profile: DecisionProfile
    prompt_summary: str
    why_winner: str
    config_hook: str
    eliminated: tuple[str, ...]


@dataclass(frozen=True)
class ExamTrap:
    idx: int
    name: str
    wrong_move: str
    right_move: str


SERVICES: tuple[RetrievalService, ...] = (
    RetrievalService(
        idx=1,
        key="agent_search",
        name="Agent Search",
        former_or_note="Vertex AI Search / Discovery Engine",
        ops_model="Turnkey SaaS",
        winning_signal="SaaS connectors + per-user source ACLs + Layout Parser",
        cost_or_scale="10k free q/mo; $1.50-$4/1k",
        exam_section="1.2 / 3.2",
    ),
    RetrievalService(
        idx=2,
        key="rag_engine",
        name="RAG Engine",
        former_or_note="ADK calls it Knowledge Engine",
        ops_model="Managed RAG",
        winning_signal="import_files + parsers + chunking + 6 pluggable DBs",
        cost_or_scale="Serverless or Spanner ~$0.12/h",
        exam_section="3.2",
    ),
    RetrievalService(
        idx=3,
        key="agent_retrieval",
        name="Agent Retrieval",
        former_or_note="formerly Vector Search 2.0",
        ops_model="Managed Objects",
        winning_signal="JSON + auto-embed + Hybrid + RRF + VertexRanker, 0 VMs",
        cost_or_scale="~$0.30/GiB-mo; optional ANN",
        exam_section="3.2",
    ),
    RetrievalService(
        idx=4,
        key="vector_search_1",
        name="Vector Search (1.0)",
        former_or_note="MatchingEngineIndex + Endpoint",
        ops_model="ANN VMs (ScaNN)",
        winning_signal="Billion-scale BYOE ScaNN (<10ms) + external payload DB",
        cost_or_scale="Always-on VMs (~$68+/mo/node)",
        exam_section="3.2",
    ),
    RetrievalService(
        idx=5,
        key="relational_vectors",
        name="Relational DB Vectors",
        former_or_note="Cloud SQL / AlloyDB / Spanner",
        ops_model="SQL + Vectors",
        winning_signal="Single-SQL ACID joins + live filters (zero sync lag)",
        cost_or_scale="Existing DB; AlloyDB ScaNN",
        exam_section="3.2",
    ),
    RetrievalService(
        idx=6,
        key="memory_bank",
        name="Memory Bank",
        former_or_note="VertexAiMemoryBankService",
        ops_model="Managed Memory",
        winning_signal="LLM-extracted per-user facts across sessions (NOT docs)",
        cost_or_scale="$0.30/GiB-mo + gen tokens",
        exam_section="3.1 / 3.2",
    ),
)

SERVICE_BY_KEY: dict[str, RetrievalService] = {s.key: s for s in SERVICES}


SCENARIOS: tuple[RetrievalScenario, ...] = (
    RetrievalScenario(
        idx=1,
        title="Kestrel Legal & HR Search",
        service_key="agent_search",
        verdict="Agent Search (Vertex AI Search)",
        exam_tag="1.2+3.2",
        profile=DecisionProfile(turnkey_saas_acls=True),
        prompt_summary=(
            "Ground employee answers across SharePoint, Confluence, Jira, "
            "and Drive while enforcing each user's source document ACLs."
        ),
        why_winner=(
            "Turnkey SaaS connectors + Google Identity/WIF per-user ACLs "
            "prevent privilege escalation with Layout Parser & low ops."
        ),
        config_hook="aclEnabled=true + WIF/Google Identity + Layout Parser",
        eliminated=(
            "RAG Engine: no turnkey per-user source ACL trimming on SaaS.",
            "Agent Retrieval: no built-in Confluence/SharePoint/ACL sync.",
            "Vector Search 1.0: always-on VMs, bare IDs, manual ingestion.",
        ),
    ),
    RetrievalScenario(
        idx=2,
        title="Kestrel Claims Policy (ADK)",
        service_key="rag_engine",
        verdict="RAG Engine (Spanner Basic + CMEK)",
        exam_tag="Sec 3.2",
        profile=DecisionProfile(managed_file_rag_pipeline=True),
        prompt_summary=(
            "Custom Python ADK agent ingests GCS claim PDFs needing Layout "
            "Parser, 512/100 chunks, CMEK, and zero custom workers."
        ),
        why_winner=(
            "Managed create_corpus/import_files handles parsing, chunking, "
            "embeddings, and RagManagedDb CMEK on Spanner Basic mode."
        ),
        config_hook="VertexAiRagRetrieval (via AgentTool) + Spanner Basic",
        eliminated=(
            "Agent Retrieval: no managed PDF parser/chunker file pipeline.",
            "RAG Serverless: us-central1 Preview only, does NOT support CMEK.",
            "Vector Search 1.0: forces you to build parsers and chunkers.",
        ),
    ),
    RetrievalScenario(
        idx=3,
        title="Kestrel SOP Hybrid Lookup",
        service_key="agent_retrieval",
        verdict="Agent Retrieval (formerly VS 2.0)",
        exam_tag="Sec 3.2",
        profile=DecisionProfile(unified_hybrid_zero_vms=True),
        prompt_summary=(
            "Store JSON SOP payloads + auto-embeddings; match exact codes "
            "(ERR-409) + meaning via Hybrid + RRF + VertexRanker, 0 VMs."
        ),
        why_winner=(
            "Unified Collection stores JSON + vectors with auto-embeddings, "
            "SemanticSearch + TextSearch + RRF + VertexRanker, usage-billed."
        ),
        config_hook="vectorsearch_v1 BatchSearchDataObjects (RRF + Ranker)",
        eliminated=(
            "Vector Search 1.0: bare IDs, manual sparse/dense BYOE, VMs.",
            "RAG Serverless: RagManagedVertexVectorSearch lacks sparse field.",
            "Memory Bank: evolving per-user facts, never static SOPs.",
        ),
    ),
    RetrievalScenario(
        idx=4,
        title="Carrier Parcel-Image ANN",
        service_key="vector_search_1",
        verdict="Vector Search (1.0)",
        exam_tag="Sec 3.2",
        profile=DecisionProfile(),
        prompt_summary=(
            "Query 800M pre-computed custom vision embeddings at <10ms "
            "over Private Service Connect; metadata sits in external DB."
        ),
        why_winner=(
            "Dedicated ScaNN IndexEndpoint serves billion-scale BYOE "
            "vectors at <10ms over PSC without duplicating payload data."
        ),
        config_hook="MatchingEngineIndex (STREAM_UPDATE) + PSC Endpoint",
        eliminated=(
            "Agent Retrieval: duplicates existing payload store; 1.0 wins.",
            "Cloud SQL pgvector: not sized for 800M vectors at <10ms.",
            "Agent Search: turnkey doc search, not custom 800M BYOE ANN.",
        ),
    ),
    RetrievalScenario(
        idx=5,
        title="Kestrel Live Depot Inventory",
        service_key="relational_vectors",
        verdict="Relational DB Vectors (Cloud SQL / AlloyDB)",
        exam_tag="Sec 3.2",
        profile=DecisionProfile(transactional_sql_join=True),
        prompt_summary=(
            "Semantic match over active depot supplies joined atomically "
            "in one SQL query with tenant_id, status='ACTIVE', stock > 0."
        ),
        why_winner=(
            "Embeddings beside transactional rows deliver single-SQL ACID "
            "joins with zero sync lag (AlloyDB ScaNN / Spanner at scale)."
        ),
        config_hook="Cloud SQL pgvector (AlloyDB ScaNN / Spanner ANN scale)",
        eliminated=(
            "Agent Retrieval / VS 1.0: async sync lag serves out-of-stock.",
            "Agent Search: index refresh delay breaks live stock accuracy.",
            "Memory Bank: conversational user memory, not live inventory.",
        ),
    ),
    RetrievalScenario(
        idx=6,
        title="Kestrel VIP Shipper Memory",
        service_key="memory_bank",
        verdict="Memory Bank (VertexAiMemoryBankService)",
        exam_tag="3.1+3.2",
        profile=DecisionProfile(per_user_evolving_memory=True),
        prompt_summary=(
            "Remember each customer's evolving gate codes and alert prefs "
            "across separate chats with strict user_id scope + 30d TTL."
        ),
        why_winner=(
            "LLM extracts & consolidates changing facts per immutable "
            "scope dict; PreloadMemoryTool / LoadMemoryTool recall turns."
        ),
        config_hook="VertexAiMemoryBankService + default_ttl=30d",
        eliminated=(
            "RAG Engine / Agent Search: static corpora, no contradiction merge.",
            "Vector Search 1.0: no LLM extraction or session-event lifecycle.",
            "Relational DB alone: forces custom extraction & merge logic.",
        ),
    ),
)


TRAPS: tuple[ExamTrap, ...] = (
    ExamTrap(
        idx=1,
        name="Memory Bank as a Document Corpus",
        wrong_move="Load a 5,000-page SOP catalog or FAQ into Memory Bank.",
        right_move="Memory Bank = evolving user facts; use RAG/Agent Search.",
    ),
    ExamTrap(
        idx=2,
        name="Vector Search 1.0 for Zero-Ops + ACLs",
        wrong_move="Pick VS 1.0 for SharePoint ACLs or zero-VM enterprise RAG.",
        right_move="VS 1.0 = bare-ID ScaNN VMs; pick Agent Search / Retrieval.",
    ),
    ExamTrap(
        idx=3,
        name="Separate Vector DB on Live ACID Inventory",
        wrong_move="Sync Cloud SQL stock into an external index (stale reads).",
        right_move="Keep vectors in Cloud SQL pgvector / AlloyDB / Spanner.",
    ),
    ExamTrap(
        idx=4,
        name="Mixing Up the 2026 Product Renames",
        wrong_move="Confuse Agent Retrieval (VS 2.0) with Agent Search or 1.0.",
        right_move="Search=Vertex Search; Retrieval=VS 2.0; VS 1.0=ScaNN VMs.",
    ),
    ExamTrap(
        idx=5,
        name="Assuming RAG Serverless Has CMEK or Hybrid",
        wrong_move="Choose RAG Serverless for CMEK or sparse+dense hybrid.",
        right_move="CMEK -> RAG Spanner; native Hybrid+RRF -> Agent Retrieval.",
    ),
)


def evaluate_decision_tree(profile: DecisionProfile) -> tuple[str, list[tuple[str, str]]]:
    """Route a constraint profile through the 5-question elimination tree.

    Returns (service_key, trace_steps) where trace_steps lists each evaluated
    question and its YES/NO branch up to the winning service.
    """
    trace: list[tuple[str, str]] = []

    if profile.per_user_evolving_memory:
        trace.append(("Q1 Per-user evolving facts across chats?", "YES -> Memory Bank"))
        return "memory_bank", trace
    trace.append(("Q1 Per-user evolving facts across chats?", "NO  -> continue"))

    if profile.transactional_sql_join:
        trace.append(("Q2 Single-SQL ACID join with live rows?", "YES -> Relational DB Vectors"))
        return "relational_vectors", trace
    trace.append(("Q2 Single-SQL ACID join with live rows?", "NO  -> continue"))

    if profile.turnkey_saas_acls:
        trace.append(("Q3 Turnkey SaaS connectors + source ACLs?", "YES -> Agent Search"))
        return "agent_search", trace
    trace.append(("Q3 Turnkey SaaS connectors + source ACLs?", "NO  -> continue"))

    if profile.managed_file_rag_pipeline:
        trace.append(("Q4 Managed file-to-chunk RAG pipeline?", "YES -> RAG Engine"))
        return "rag_engine", trace
    trace.append(("Q4 Managed file-to-chunk RAG pipeline?", "NO  -> continue"))

    if profile.unified_hybrid_zero_vms:
        trace.append(("Q5 Unified payload+Hybrid+RRF, zero VMs?", "YES -> Agent Retrieval"))
        return "agent_retrieval", trace
    trace.append(("Q5 Unified payload+Hybrid+RRF, zero VMs?", "NO  -> Vector Search (1.0)"))
    return "vector_search_1", trace


def _wrap_line(prefix: str, text: str, width: int = MAX_COLS) -> list[str]:
    """Deterministically wrap text onto lines strictly <= width chars."""
    words = text.split()
    lines: list[str] = []
    cur = prefix
    indent = " " * len(prefix)
    for word in words:
        sep = "" if cur.endswith(" ") or cur == prefix else " "
        cand = f"{cur}{sep}{word}"
        if len(cand) <= width:
            cur = cand
        else:
            lines.append(cur.rstrip())
            cur = f"{indent}{word}"
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def render_overview() -> str:
    """Render the 6-service Retrieval Architecture Scoreboard (<= 76x24)."""
    lines = [
        "KESTREL DISPATCH: 6-SERVICE RETRIEVAL SCOREBOARD (SEC 3.2 & 1.2)",
        "=" * 74,
        f"{'#':<2} {'SERVICE':<21} {'OPS MODEL':<15} {'WINNING EXAM SIGNAL':<34}",
        "-" * 74,
        "1  Agent Search          Turnkey SaaS    Connectors + per-user source ACLs",
        "2  RAG Engine            Managed RAG     import_files + parsers + 6 DBs",
        "3  Agent Retrieval       Managed Objects JSON + Hybrid + RRF + 0 VMs",
        "4  Vector Search (1.0)   ANN VMs (ScaNN) Billion-scale BYOE + ext payload",
        "5  Relational Vectors    SQL + Vectors   Single-SQL ACID joins, 0 lag",
        "6  Memory Bank           Managed Memory  Evolving per-user facts (NOT doc)",
        "-" * 74,
        "RENAME MAP (2026): Vertex AI Search -> Agent Search",
        "  Vector Search 2.0 -> Agent Retrieval | Vector Search 1.0 -> Vector Search",
        "RELATIONAL SCALE : Cloud SQL pgvector -> AlloyDB ScaNN -> Spanner ANN",
        "  (NoSQL doc metadata + <=2048d KNN -> Firestore find_nearest)",
        "-" * 74,
        "DECISION RULE: Walk Q1 (Memory) -> Q2 (SQL ACID) -> Q3 (SaaS ACLs)",
        "               -> Q4 (Managed RAG) -> Q5 (Hybrid 0-VM vs VS 1.0).",
        "STATUS: 6/6 scenarios verified 1-to-1 | Zero sync or ACL guesswork.",
    ]
    return "\n".join(lines)


def render_matrix() -> str:
    """Render the 6-service technical comparison matrix (<= 76x24)."""
    lines = [
        "GOOGLE CLOUD RETRIEVAL MATRIX (LIVE-VERIFIED 2026-11-26)",
        "=" * 74,
        f"{'SERVICE':<19} {'PAYLOAD / DATA':<17} {'HYBRID/ACL':<16} {'COST / SCALE':<19}",
        "-" * 74,
        "Agent Search        SaaS/GCS/Web      Native ACLs      10k free; $1.5-$4",
        "RAG Engine          Managed Corpus    Ranker; 6 DBs    Serverless/Spanner",
        "Agent Retrieval     JSON + Vectors    Hybrid+RRF+Rank  ~$0.30/GiB; opt ANN",
        "Vector Search 1.0   IDs only (ext DB) Manual sparse    VMs ~$68+/mo; 1B+",
        "Cloud SQL/AlloyDB   SQL rows + vec    SQL WHERE/JOIN   Existing DB; ScaNN",
        "Spanner Vectors     Global SQL + vec  Global ACID/ANN  TrueTime 99.999%",
        "Memory Bank         Per-user facts    Exact scope dict $0.30/GiB + tokens",
        "-" * 74,
        "CRITICAL CONSTRAINTS TO SPOT ON EXAM PROMPTS:",
        "  * Source-level ACL enforcement across SaaS     -> Agent Search",
        "  * Managed file chunking + Layout/LLM Parser    -> RAG Engine",
        "  * RAG CMEK -> Spanner mode (Serverless has NO CMEK, us-central1 only)",
        "  * Native Hybrid + RRF + VertexRanker, 0 VMs    -> Agent Retrieval",
        "  * Billion-scale BYOE ScaNN + PSC + ext DB      -> Vector Search (1.0)",
        "  * Zero-lag transactional stock/tenant filter   -> Relational Vectors",
        "  * Cross-session user preference consolidation  -> Memory Bank",
    ]
    return "\n".join(lines)


def render_decide_tree() -> str:
    """Render the 5-question Retrieval Elimination Tree (<= 76x24)."""
    lines = [
        "5-QUESTION RETRIEVAL ELIMINATION TREE (STOP AT FIRST YES)",
        "=" * 74,
        "Q1. Evolving per-user facts across sessions (NOT a document corpus)?",
        "    +-- YES -> Memory Bank (VertexAiMemoryBankService; Preload/Load)",
        "    +-- NO  -> Go to Q2",
        "Q2. Must filter/join vectors atomically with live ACID SQL rows?",
        "    +-- YES -> Relational DB Vectors (Cloud SQL pgvector / AlloyDB ScaNN",
        "    |          / Spanner ANN; Firestore find_nearest for NoSQL docs)",
        "    +-- NO  -> Go to Q3",
        "Q3. Need turnkey SaaS connectors (SharePoint/Confluence/Drive) + ACLs?",
        "    +-- YES -> Agent Search (Vertex AI Search; Layout Parser + WIF)",
        "    +-- NO  -> Go to Q4",
        "Q4. Want a managed file-to-chunk RAG pipeline (parsers + 6 vector DBs)?",
        "    +-- YES -> RAG Engine (Serverless fast start; Spanner for CMEK)",
        "    +-- NO  -> Go to Q5",
        "Q5. Want unified JSON + auto-embed + Hybrid + RRF + Rerank, zero VMs?",
        "    +-- YES -> Agent Retrieval (formerly Vector Search 2.0)",
        "    +-- NO  -> Vector Search (1.0) [billion-scale BYOE ScaNN + ext DB]",
        "-" * 74,
        "TIP: Try `python3 retrieval_selector.py decide --scenario 5` to trace!",
    ]
    return "\n".join(lines)


def render_decide_scenario(scenario_id: int) -> str:
    """Trace one scenario step-by-step through the 5-question tree (<= 76x24)."""
    sc = next((s for s in SCENARIOS if s.idx == scenario_id), None)
    if sc is None:
        raise ValueError(f"Scenario id must be 1..{len(SCENARIOS)}, got {scenario_id}")
    win_key, trace = evaluate_decision_tree(sc.profile)
    assert win_key == sc.service_key, f"Mismatch: {win_key} != {sc.service_key}"
    lines = [
        f"DECISION TRACE — SCENARIO {sc.idx}: {sc.title}",
        "=" * 74,
        *_wrap_line("PROMPT : ", sc.prompt_summary, 74),
        "-" * 74,
        "ELIMINATION TRACE (STOP AT FIRST YES):",
    ]
    for q_text, outcome in trace:
        lines.append(f"  {q_text:<42} {outcome}")
    lines.extend([
        "-" * 74,
        f"VERDICT: {sc.verdict}  [{sc.exam_tag}]",
        f"HOOK   : {sc.config_hook}",
        *_wrap_line("WHY    : ", sc.why_winner, 74),
        "ELIMINATED:",
    ])
    for item in sc.eliminated:
        lines.append(f"  x {item}")
    return "\n".join(lines)


def render_scenarios_all() -> str:
    """Render all 6 scenarios mapped 1-to-1 to the 6 retrieval services."""
    lines = [
        "SIX EXAM SCENARIOS: 1-TO-1 COVERAGE OF ALL 6 RETRIEVAL SERVICES",
        "=" * 74,
        f"{'ID':<3} {'SCENARIO':<29} {'WINNING SERVICE':<26} {'EXAM':<8}",
        "-" * 74,
    ]
    short_winners = {
        "agent_search": "Agent Search",
        "rag_engine": "RAG Engine (Spanner CMEK)",
        "agent_retrieval": "Agent Retrieval (VS 2.0)",
        "vector_search_1": "Vector Search (1.0)",
        "relational_vectors": "Relational DB Vectors",
        "memory_bank": "Memory Bank",
    }
    for sc in SCENARIOS:
        lines.append(
            f"[{sc.idx}] {sc.title:<29} {short_winners[sc.service_key]:<26} {sc.exam_tag:<8}"
        )
    lines.extend([
        "-" * 74,
        "KEY DECIDING CONSTRAINTS:",
        "  [1] SharePoint/Confluence/Drive + per-user source ACLs -> Agent Search",
        "  [2] GCS PDFs + Layout Parser + 512/100 chunks + CMEK   -> RAG Engine",
        "  [3] JSON payloads + exact ERR-409 + RRF + Ranker, 0 VM -> Agent Retr.",
        "  [4] 800M BYOE vision vectors + <10ms ScaNN + PSC       -> VS 1.0",
        "  [5] Atomic SQL WHERE tenant_id & stock > 0 (0 lag)     -> Cloud SQL+",
        "  [6] Evolving customer gate codes across chats + 30d    -> Memory Bank",
        "-" * 74,
        "Deep dive: `python3 retrieval_selector.py scenarios --id <1..6>`",
    ])
    return "\n".join(lines)


def render_scenario_detail(scenario_id: int) -> str:
    """Render full deep dive for one scenario (<= 76x24)."""
    sc = next((s for s in SCENARIOS if s.idx == scenario_id), None)
    if sc is None:
        raise ValueError(f"Scenario id must be 1..{len(SCENARIOS)}, got {scenario_id}")
    win_key, trace = evaluate_decision_tree(sc.profile)
    assert win_key == sc.service_key
    lines = [
        f"SCENARIO {sc.idx} / 6 — {sc.title} ({sc.exam_tag})",
        "=" * 74,
        *_wrap_line("CASE    : ", sc.prompt_summary, 74),
        "-" * 74,
        f"VERDICT : {sc.verdict}",
        f"CONFIG  : {sc.config_hook}",
        *_wrap_line("WHY     : ", sc.why_winner, 74),
        *_wrap_line("TREE    : ", f"{trace[-1][0]} [{trace[-1][1]}]", 74),
        "-" * 74,
        "ELIMINATED DISTRACTORS:",
    ]
    for item in sc.eliminated:
        lines.extend(_wrap_line("  x ", item, 74))
    if sc.service_key == "relational_vectors":
        lines.extend([
            "-" * 74,
            "SCALE-UP: Cloud SQL pgvector -> AlloyDB ScaNN (high QPS) -> Spanner",
            "  (global 99.999% ANN); Firestore find_nearest for NoSQL doc metadata.",
        ])
    return "\n".join(lines)


def render_traps() -> str:
    """Render the 5 named Section 3.2 & 1.2 exam traps (<= 76x24)."""
    lines = [
        "FIVE NAMED RETRIEVAL EXAM TRAPS (SECTIONS 3.2 & 1.2)",
        "=" * 74,
    ]
    for tr in TRAPS:
        lines.append(f"TRAP {tr.idx}: {tr.name}")
        lines.append(f"  x Wrong : {tr.wrong_move}")
        lines.append(f"  + Right : {tr.right_move}")
    lines.extend([
        "-" * 74,
        "EXAM HABIT: Name the deciding constraint first (ACL, ACID, 0-VM, BYOE,",
        "  managed file chunking, or per-user memory) before reading options.",
    ])
    return "\n".join(lines)


def check_layout(output: str, label: str = "screen") -> tuple[int, int]:
    """Return (rows, max_cols) and raise if bounds exceed 76 cols or 24 rows."""
    rows = output.splitlines()
    max_c = max((len(r) for r in rows), default=0)
    if len(rows) > MAX_ROWS or max_c > MAX_COLS:
        raise AssertionError(
            f"{label} exceeded bounds: {len(rows)} rows (max {MAX_ROWS}), "
            f"{max_c} cols (max {MAX_COLS})"
        )
    return len(rows), max_c


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Kestrel Couriers Retrieval Service Selector (Lesson L5.4)"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("overview", help="Show the 6-service Retrieval Scoreboard.")
    sub.add_parser("matrix", help="Show the 6-service technical comparison matrix.")

    p_dec = sub.add_parser("decide", help="Show 5-question tree or trace a scenario.")
    p_dec.add_argument(
        "--scenario",
        type=int,
        choices=range(1, len(SCENARIOS) + 1),
        help="Trace scenario 1..6 through the elimination tree.",
    )
    p_dec.add_argument("--per-user-memory", action="store_true")
    p_dec.add_argument("--sql-acid-join", action="store_true")
    p_dec.add_argument("--saas-acls", action="store_true")
    p_dec.add_argument("--managed-file-rag", action="store_true")
    p_dec.add_argument("--unified-hybrid", action="store_true")

    p_sc = sub.add_parser("scenarios", help="Show all 6 scenarios or deep-dive one.")
    p_sc.add_argument(
        "--id",
        type=int,
        choices=range(1, len(SCENARIOS) + 1),
        help="Show full detail and distractor eliminations for scenario 1..6.",
    )

    sub.add_parser("traps", help="Show 5 named Section 3.2 & 1.2 exam traps.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "overview":
        out = render_overview()
    elif args.command == "matrix":
        out = render_matrix()
    elif args.command == "decide":
        custom_flags = any(
            (
                args.per_user_memory,
                args.sql_acid_join,
                args.saas_acls,
                args.managed_file_rag,
                args.unified_hybrid,
            )
        )
        if args.scenario is not None:
            out = render_decide_scenario(args.scenario)
        elif custom_flags:
            prof = DecisionProfile(
                per_user_evolving_memory=args.per_user_memory,
                transactional_sql_join=args.sql_acid_join,
                turnkey_saas_acls=args.saas_acls,
                managed_file_rag_pipeline=args.managed_file_rag,
                unified_hybrid_zero_vms=args.unified_hybrid,
            )
            win_key, trace = evaluate_decision_tree(prof)
            svc = SERVICE_BY_KEY[win_key]
            lines = [
                "CUSTOM CONSTRAINT TRACE (5-QUESTION ELIMINATION TREE)",
                "=" * 74,
            ]
            for q_text, outcome in trace:
                lines.append(f"  {q_text:<42} {outcome}")
            lines.extend([
                "-" * 74,
                f"VERDICT: {svc.name} ({svc.former_or_note})",
                f"SIGNAL : {svc.winning_signal}",
                f"COST   : {svc.cost_or_scale}",
            ])
            out = "\n".join(lines)
        else:
            out = render_decide_tree()
    elif args.command == "scenarios":
        out = render_scenario_detail(args.id) if args.id else render_scenarios_all()
    elif args.command == "traps":
        out = render_traps()
    else:
        raise ValueError(f"Unknown command: {args.command}")

    check_layout(out, args.command)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
