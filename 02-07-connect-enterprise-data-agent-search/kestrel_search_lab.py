#!/usr/bin/env python3
"""Lesson 2.7 Workbench: Connect enterprise data with Agent Search.

Zero-dependency stdlib CLI validating Agent Search data store specs,
location-match enforcement, Ingestion vs Federated connector trade-offs,
multi-store grounded citations, and Section 1.2 exam traps ($0.00/hr).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VALID_LOCATIONS = ("global", "us", "eu")
MAX_SCHEMA_ANNOTATIONS = 50
STEPS = ("stores", "connectors", "multi-store", "ground", "traps", "all")

CONNECTOR_CASES: tuple[dict[str, Any], ...] = (
    {
        "id": 1,
        "label": "Zero third-party data copied into GCP",
        "requirement": "Strict residency: no SaaS copy indexed in GCP",
        "zero_copy_required": True,
        "real_time_required": False,
        "cross_source_hybrid": False,
        "saas_rate_limited": False,
        "expected": "FEDERATED",
        "why": (
            "Sends live query via caller OAuth to SaaS API; "
            "no GCP copy."
        ),
    },
    {
        "id": 2,
        "label": "Sub-second hybrid ranking (500k PDFs + Confluence)",
        "requirement": "Semantic + Layout Parser across 500k docs",
        "zero_copy_required": False,
        "real_time_required": False,
        "cross_source_hybrid": True,
        "saas_rate_limited": False,
        "expected": "INGESTION",
        "why": (
            "Scheduled sync builds GCP index + chunks + "
            "cross-store rank."
        ),
    },
    {
        "id": 3,
        "label": "SaaS strict rate limit + slow native search",
        "requirement": "Protect slow rate-limited SaaS search backend",
        "zero_copy_required": False,
        "real_time_required": False,
        "cross_source_hybrid": False,
        "saas_rate_limited": True,
        "expected": "INGESTION",
        "why": (
            "Syncs on schedule; user queries hit GCP, not SaaS "
            "rate cap."
        ),
    },
    {
        "id": 4,
        "label": "Second-by-second ServiceNow state, 0 sync lag",
        "requirement": "Live ticket status with zero sync delay",
        "zero_copy_required": False,
        "real_time_required": True,
        "cross_source_hybrid": False,
        "saas_rate_limited": False,
        "expected": "FEDERATED",
        "why": (
            "Queries live ServiceNow API per turn via OAuth Auth Code."
        ),
    },
)


def load_spec(filename: str) -> dict[str, Any]:
    """Load one JSON spec relative to the workbench directory."""
    return json.loads((HERE / filename).read_text(encoding="utf-8"))


def validate_location_match(
    app_location: str, store_id: str, store_location: str
) -> tuple[bool, str]:
    """Verify app and data store share the exact immutable location."""
    if app_location not in VALID_LOCATIONS:
        return (
            False,
            f"ERROR: INVALID_LOCATION app={app_location}",
        )
    if store_location not in VALID_LOCATIONS:
        return (
            False,
            f"ERROR: INVALID_LOCATION store={store_location}",
        )
    if app_location != store_location:
        return (
            False,
            f"ERROR: LOCATION_MISMATCH app={app_location} "
            f"!= {store_id}({store_location})",
        )
    return (
        True,
        f"OK: {store_id} matches immutable location={app_location}",
    )


def validate_unstructured_store(spec: dict[str, Any]) -> list[str]:
    """Validate GCS unstructured store config and layout chunking."""
    errors: list[str] = []
    if spec.get("location") not in VALID_LOCATIONS:
        errors.append("location must be global, us, or eu")
    if spec.get("contentConfig") != "CONTENT_REQUIRED":
        errors.append("unstructured store needs CONTENT_REQUIRED")
    if spec.get("industryVertical") != "GENERIC":
        errors.append("industryVertical must be GENERIC")
    dpc = spec.get("documentProcessingConfig", {})
    chunk = dpc.get("chunkingConfig", {}).get(
        "layoutBasedChunkingConfig", {}
    )
    size = chunk.get("chunkSize", 0)
    if not (100 <= int(size) <= 500):
        errors.append("chunkSize must be within 100..500 tokens")
    if "layoutParsingConfig" not in dpc.get("defaultParsingConfig", {}):
        errors.append("layoutParsingConfig required for RAG chunking")
    gcs = spec.get("gcsImportSource", {})
    if int(gcs.get("maxFileSizeMb", 999)) > 200:
        errors.append("unstructured file cap is 200 MB")
    if int(gcs.get("maxFilesPerImport", 999999)) > 100000:
        errors.append("max files per import is 100,000")
    return errors


def validate_structured_store(spec: dict[str, Any]) -> list[str]:
    """Validate BigQuery structured store and JSON schema flags."""
    errors: list[str] = []
    if spec.get("location") not in VALID_LOCATIONS:
        errors.append("location must be global, us, or eu")
    if spec.get("contentConfig") != "NO_CONTENT":
        errors.append("structured store needs NO_CONTENT")
    schema = spec.get("structSchema", {})
    props = schema.get("properties", {})
    if not props:
        errors.append("structSchema.properties cannot be empty")
        return errors
    counts = {"searchable": 0, "indexable": 0, "retrievable": 0}
    for name, cfg in props.items():
        ftype = cfg.get("type")
        if cfg.get("searchable"):
            counts["searchable"] += 1
            if ftype != "string":
                errors.append(f"{name}: searchable requires string")
        if cfg.get("indexable"):
            counts["indexable"] += 1
        if cfg.get("retrievable"):
            counts["retrievable"] += 1
        if cfg.get("dynamicFacetable") and not cfg.get("indexable"):
            errors.append(f"{name}: dynamicFacetable needs indexable")
    for flag, total in counts.items():
        if total > MAX_SCHEMA_ANNOTATIONS:
            errors.append(f"{flag} exceeds cap {MAX_SCHEMA_ANNOTATIONS}")
    return errors


def validate_multi_store_app(
    app_spec: dict[str, Any],
    candidate_stores: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Validate blended app config and immutable location match."""
    errors: list[str] = []
    loc = app_spec.get("location", "")
    sec = app_spec.get("searchEngineConfig", {})
    if loc in ("us", "eu") and sec.get("searchTier") != (
        "SEARCH_TIER_ENTERPRISE"
    ):
        errors.append("us/eu regional app requires Enterprise tier")
    if "SEARCH_ADD_ON_LLM" not in sec.get("searchAddOns", []):
        errors.append("SEARCH_ADD_ON_LLM required for grounded answers")
    stores = (
        candidate_stores
        if candidate_stores is not None
        else app_spec.get("attachedStores", [])
    )
    if len(stores) < 2:
        errors.append("blended search app requires >= 2 data stores")
    for st in stores:
        ok, msg = validate_location_match(
            loc, st.get("dataStoreId", "?"), st.get("location", "")
        )
        if not ok:
            errors.append(msg)
    return errors


def evaluate_connector_constraint(case: dict[str, Any]) -> dict[str, str]:
    """Decide INGESTION vs FEDERATED from enterprise constraints."""
    if case.get("zero_copy_required") or case.get("real_time_required"):
        verdict = "FEDERATED"
    elif case.get("cross_source_hybrid") or case.get("saas_rate_limited"):
        verdict = "INGESTION"
    else:
        verdict = "INGESTION"
    return {
        "id": str(case.get("id", "?")),
        "label": str(case.get("label", "")),
        "verdict": verdict,
        "why": str(case.get("why", "")),
    }


def synthesize_grounded_answer(
    query: str | None = None,
) -> dict[str, Any]:
    """Synthesize a multi-store grounded answer with inline citations."""
    q = query or (
        "Can Kestrel auto-credit damaged express parcel KSL-2088?"
    )
    citations = [
        {
            "ref": "[1]",
            "store": "kestrel-sop-policies-us",
            "kind": "GCS Unstructured (Ingestion)",
            "source": "sop_refunds_v4.pdf (Layout chunk #14)",
            "fact": (
                "Express parcels auto-credit if <= cap; else escalate."
            ),
        },
        {
            "ref": "[2]",
            "store": "kestrel-sla-rates-us",
            "kind": "BigQuery Structured (Ingestion)",
            "source": "kestrel_sla_rates (tier=EXPRESS_STD)",
            "fact": "refund_cap_usd=$50.00 | delay_hours_threshold=24",
        },
        {
            "ref": "[3]",
            "store": "kestrel-jira-live-us",
            "kind": "Jira Cloud (Federated OAuth)",
            "source": "Live ticket KSL-2088 (zero GCP copy)",
            "fact": "claim_usd=$125.00 | status=AWAITING_SUPERVISOR",
        },
    ]
    answer_lines = [
        "No. Kestrel SOPs allow instant self-service credits only up",
        "to the tier cap [1]. BigQuery sets EXPRESS_STD at $50.00 [2],",
        "and live Jira ticket KSL-2088 claims $125.00 [3] -> escalate.",
    ]
    return {
        "app": "kestrel-support-blended-us (us, Enterprise + LLM)",
        "query": q,
        "support_score": 0.96,
        "answer_lines": answer_lines,
        "citations": citations,
    }


def _bar(title: str) -> str:
    return f"=== {title} " + "=" * max(1, 71 - len(title))


def render_stores() -> str:
    """Render Step 1: Structured vs Unstructured + location guard."""
    unstruct = load_spec("unstructured_store_spec.json")
    struct = load_spec("structured_store_spec.json")
    app = load_spec("multi_store_app_spec.json")
    u_errs = validate_unstructured_store(unstruct)
    s_errs = validate_structured_store(struct)
    bad = app["rejectedCandidateDemo"]
    _, mismatch_msg = validate_location_match(
        app["location"], bad["dataStoreId"], bad["location"]
    )
    chunk = unstruct["documentProcessingConfig"]["chunkingConfig"][
        "layoutBasedChunkingConfig"
    ]
    props = struct["structSchema"]["properties"]
    srch = [k for k, v in props.items() if v.get("searchable")]
    idx = [k for k, v in props.items() if v.get("indexable")]
    lines = [
        _bar("L2.7 STEP 1: DATA STORE TYPES & LOCATION GUARD"),
        f"1) UNSTRUCTURED: {unstruct['dataStoreId']} "
        f"({unstruct['location']})",
        f"   contentConfig={unstruct['contentConfig']} | "
        f"parser=Layout+Table/Image",
        f"   chunkSize={chunk['chunkSize']} tokens | "
        f"ancestorHeadings={chunk['includeAncestorHeadings']} | "
        f"status={'PASS' if not u_errs else 'FAIL'}",
        "   GCS caps: <=200 MB/file, <=100k files/import (bridges L2.9)",
        "",
        f"2) STRUCTURED:   {struct['dataStoreId']} ({struct['location']})",
        f"   contentConfig={struct['contentConfig']} | "
        f"source=BigQuery kestrel_sla_rates",
        f"   searchable(str)={','.join(srch)} | cap=50 fields each",
        f"   indexable(filter/sort)={len(idx)} fields | "
        f"status={'PASS' if not s_errs else 'FAIL'}",
        "",
        "3) LOCATION-MATCH ENFORCEMENT (global / us / eu immutable):",
        f"   App location = '{app['location']}'  |  "
        f"Candidate = '{bad['dataStoreId']}' ({bad['location']})",
        f"   -> {mismatch_msg}",
        "   Rule: app + all attached data stores MUST share one location.",
    ]
    return "\n".join(lines)


def render_connectors() -> str:
    """Render Step 2: Ingestion vs Federated decision matrix."""
    lines = [
        _bar("L2.7 STEP 2: INGESTION vs FEDERATED CONNECTORS"),
        "Mode       | GCP Copy? | Latency/Rank      | Freshness",
        "-----------+-----------+-------------------+---------------------",
        "INGESTION  | Yes+ACLs  | Sub-sec hybrid    | Scheduled sync lag",
        "FEDERATED  | None      | SaaS API + caps   | Live OAuth query",
        "",
        "EVALUATING 4 ENTERPRISE CONSTRAINTS:",
    ]
    for case in CONNECTOR_CASES:
        res = evaluate_connector_constraint(case)
        lines.append(
            f" [{res['id']}] {res['label']:<52s} -> {res['verdict']}"
        )
        lines.append(f"     Why: {res['why']}")
    lines.append(
        "NOTE: Federated sends live query string to enabled 3P SaaS APIs!"
    )
    return "\n".join(lines)


def render_multi_store() -> str:
    """Render Step 3: Multi-data-store blended app & architect split."""
    app = load_spec("multi_store_app_spec.json")
    errs = validate_multi_store_app(app)
    bad = app["rejectedCandidateDemo"]
    bad_errs = validate_multi_store_app(
        app, list(app["attachedStores"]) + [bad]
    )
    lines = [
        _bar("L2.7 STEP 3: MULTI-DATA-STORE BLENDED APP"),
        f"Engine : {app['engineId']} | loc={app['location']} "
        f"(us-discoveryengine)",
        f"Config : {app['searchEngineConfig']['searchTier']} + "
        f"{','.join(app['searchEngineConfig']['searchAddOns'])}",
        f"Status : {'PASS (3 stores in us)' if not errs else errs[0]}",
        "",
        "ATTACHED STORES (MIXED INGESTION + FEDERATED IN ONE APP):",
    ]
    for idx, st in enumerate(app["attachedStores"], 1):
        lines.append(
            f" {idx}. {st['dataStoreId']:<24s} | "
            f"{st['mode'].upper():<9s} | {st['source']}"
        )
    lines.extend(
        [
            "",
            "ARCHITECT SPLIT: Ingestion for 500k static SOPs + BQ SLAs;",
            "                 Federated for live Jira tickets (zero lag).",
            f"CROSS-REGION TEST (+{bad['dataStoreId']}):",
            f" -> {bad_errs[0] if bad_errs else 'UNEXPECTED PASS'}",
            "VS UPLOADED KNOWLEDGE: 800K cap, 100 files, 0 sync, 0 ACLs",
        ]
    )
    return "\n".join(lines)


def render_ground() -> str:
    """Render Step 4: Multi-store grounded answer with citations."""
    res = synthesize_grounded_answer()
    lines = [
        _bar("L2.7 STEP 4: MULTI-STORE GROUNDED ANSWER"),
        f"App   : {res['app']}",
        f"Query : {res['query']}",
        f"Score : {res['support_score']:.2f} grounded support "
        f"(3 stores -> 1 blended answer)",
        "",
        "GROUNDED ANSWER (EXTRACTIVE INLINE CITATIONS):",
    ]
    for aln in res["answer_lines"]:
        lines.append(f"  {aln}")
    lines.append("")
    lines.append("INLINE SOURCES CITED:")
    for c in res["citations"]:
        lines.append(f" {c['ref']} {c['kind']}: {c['source']}")
        lines.append(f"     -> {c['fact']}")
    lines.append(
        "VS WORKFLOW UPLOADED KNOWLEDGE: static 800K cap, 0 live Jira/ACLs."
    )
    return "\n".join(lines)


def render_traps() -> str:
    """Render Step 5: Named Module 2 / Section 1.2 exam traps."""
    lines = [
        _bar("L2.7 STEP 5: SECTION 1.2 NAMED EXAM TRAPS"),
        "TRAP 1 - FEDERATED QUERY EGRESS:",
        "  Federated mode sends the LIVE query string (+ chat context)",
        "  to enabled 3P SaaS APIs under their ToS, NOT Google Cloud's.",
        "",
        "TRAP 2 - UPLOADED KNOWLEDGE vs ENTERPRISE DATA STORE:",
        "  Workflow Builder Knowledge loads ALL files every turn (20 MB,",
        "  100 files, 800K tokens, 0 sync, 0 ACLs). Use Data Store RAG.",
        "",
        "TRAP 3 - IMMUTABLE LOCATION & CHUNKING:",
        "  App & stores MUST share global/us/eu (us/eu needs Enterprise).",
        "  Document Chunking cannot be toggled after store creation.",
        "",
        "TRAP 4 - BLENDED API & FEDERATED PDF LIMITS:",
        "  1-store app blocks API patch; SharePoint federated skips deep",
        "  PDF OCR/tables -> use Ingestion + Layout Parser (L2.8 ACLs).",
    ]
    return "\n".join(lines)


def render_step(step: str) -> str:
    """Dispatch CLI rendering for one step or all steps."""
    dispatch = {
        "stores": render_stores,
        "connectors": render_connectors,
        "multi-store": render_multi_store,
        "ground": render_ground,
        "traps": render_traps,
    }
    if step == "all":
        return "\n\n".join(fn() for fn in dispatch.values())
    return dispatch[step]()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Couriers Agent Search Workbench (L2.7)."
    )
    parser.add_argument(
        "--step",
        choices=STEPS,
        default="ground",
        help="Workbench step to print (default: ground).",
    )
    args = parser.parse_args(argv)
    print(render_step(args.step))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
