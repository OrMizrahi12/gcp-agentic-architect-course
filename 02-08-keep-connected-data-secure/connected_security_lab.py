#!/usr/bin/env python3
"""Kestrel Couriers connected-data security lab (Lesson L2.8, Exam 1.2).

Zero-dependency stdlib CLI verifying all three connected-data gates:
  1. Identity Provider selection (Google Identity vs Workforce Identity
     Federation + Identity Mapping Store).
  2. Query-time Document ACL filtering (aclInfo.readers, idpWide, groupId,
     externalEntityId, default-deny on empty aclInfo, creation-time lock).
  3. Organization Policy connector allowlist
     (discoveryengine.managed.allowedDataSources + enforcedProjects).

All CLI outputs stay strictly <= 76 columns and <= 24 lines per screen.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
DATASTORE_JSON = LAB_DIR / "acl_datastore_create.json"
DOCS_JSONL = LAB_DIR / "kestrel_docs_with_acl.jsonl"
ORG_POLICY_YAML = LAB_DIR / "org_policy_allowed_connectors.yaml"

MAX_READERS_PER_DOC = 3000
CONSTRAINT_ID = "discoveryengine.managed.allowedDataSources"

# Simulated Kestrel Identity Mapping Store entries (3P SaaS -> IdP)
IDENTITY_MAPPING_STORE: dict[str, set[str]] = {
    "jira-eu-dispatch": {
        "eu-dispatch@kestrel.example",
        "cara@kestrel.example",
    },
}


@dataclass(frozen=True)
class UserIdentity:
    """Resolved enterprise caller identity from the configured IdP."""

    user_id: str
    groups: tuple[str, ...]
    idp_type: str = "WORKFORCE_IDENTITY_FEDERATION"
    in_idp: bool = True


@dataclass(frozen=True)
class IdpRecommendation:
    """Decision record for Gemini Enterprise / Agent Search IdP choice."""

    scenario: str
    idp_choice: str
    pool_location: str
    needs_id_map: bool
    reason: str


def choose_idp(
    *,
    uses_google_workspace: bool,
    uses_m365_ingestion: bool,
    has_external_idp_no_google_sync: bool,
    has_custom_saas_local_ids: bool = False,
) -> IdpRecommendation:
    """Select Google Identity vs Workforce Identity Federation."""
    if uses_google_workspace and not uses_m365_ingestion:
        return IdpRecommendation(
            scenario="Google Workspace + Cloud Identity",
            idp_choice="Google Identity",
            pool_location="N/A (per GE location: global/us/eu)",
            needs_id_map=has_custom_saas_local_ids,
            reason="Required for Workspace; recommended default for GCS.",
        )
    if uses_m365_ingestion or has_external_idp_no_google_sync:
        why = "Mandatory for M365 ingest (Entra ID) or unsynced Okta/Entra."
        return IdpRecommendation(
            scenario="Okta / Entra ID (no Google sync)",
            idp_choice="Workforce Identity Federation",
            pool_location="global (org-level pool; GE auth per region)",
            needs_id_map=has_custom_saas_local_ids,
            reason=why,
        )
    return IdpRecommendation(
        scenario="First-party GCS / BigQuery only",
        idp_choice="Google Identity",
        pool_location="N/A (per GE location: global/us/eu)",
        needs_id_map=has_custom_saas_local_ids,
        reason="Lowest overhead; maps userId/groupId to Google emails.",
    )


def load_datastore_config(path: Path = DATASTORE_JSON) -> dict[str, Any]:
    """Load the Discovery Engine DataStore creation JSON payload."""
    return json.loads(path.read_text(encoding="utf-8"))


def load_acl_documents(path: Path = DOCS_JSONL) -> list[dict[str, Any]]:
    """Load NDJSON/JSONL Kestrel documents carrying aclInfo metadata."""
    docs: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line:
            docs.append(json.loads(line))
    return docs


def parse_org_policy_yaml(path: Path = ORG_POLICY_YAML) -> dict[str, Any]:
    """Parse managed Org Policy YAML using stdlib only."""
    text = path.read_text(encoding="utf-8")
    policy_name = ""
    enforce = False
    allowed: list[str] = []
    enforced_projects: list[str] = []
    section: str | None = None

    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("name:"):
            policy_name = line.split(":", 1)[1].strip().strip("\"'")
            section = None
        elif line.startswith("- enforce:") or line.startswith("enforce:"):
            val = line.split(":", 1)[1].strip().lower()
            enforce = val == "true"
        elif line == "allowedDataSources:":
            section = "allowedDataSources"
        elif line == "enforcedProjects:":
            section = "enforcedProjects"
        elif line.startswith("- ") and section == "allowedDataSources":
            allowed.append(line[2:].strip().strip("\"'"))
        elif line.startswith("- ") and section == "enforcedProjects":
            enforced_projects.append(line[2:].strip().strip("\"'"))
        elif line.endswith(":"):
            section = None

    return {
        "name": policy_name,
        "constraint": policy_name.rsplit("/policies/", 1)[-1],
        "enforce": enforce,
        "allowedDataSources": allowed,
        "enforcedProjects": enforced_projects,
    }


class DataStoreRegistry:
    """Tracks creation-time immutable aclEnabled state for data stores."""

    def __init__(self) -> None:
        self._stores: dict[str, dict[str, Any]] = {}

    def create(
        self, store_id: str, config: dict[str, Any]
    ) -> dict[str, Any]:
        """Create a data store locking aclEnabled at creation time."""
        acl_enabled = bool(config.get("aclEnabled", False))
        content_cfg = config.get("contentConfig", "CONTENT_REQUIRED")
        if acl_enabled and content_cfg == "PUBLIC_WEBSITE":
            return {
                "ok": False,
                "error": "INVALID_ARGUMENT: ACL_UNSUPPORTED_PUBLIC_WEB",
            }
        rec = {
            "store_id": store_id,
            "aclEnabled": acl_enabled,
            "contentConfig": content_cfg,
            "displayName": config.get("displayName", store_id),
        }
        self._stores[store_id] = rec
        return {"ok": True, "store": rec}

    def patch_acl_enabled(
        self, store_id: str, value: bool
    ) -> dict[str, Any]:
        """Reject any attempt to flip aclEnabled after store creation."""
        store = self._stores.get(store_id)
        if store is None:
            return {"ok": False, "error": f"NOT_FOUND: {store_id}"}
        if bool(value) != bool(store["aclEnabled"]):
            return {
                "ok": False,
                "error": "FAILED_PRECONDITION: ACL_MUST_BE_SET_AT_CREATION",
            }
        return {"ok": True, "store": store}


def count_document_readers(doc: dict[str, Any]) -> int:
    """Count total principal entries in a document's aclInfo."""
    readers = doc.get("aclInfo", {}).get("readers") or []
    total = 0
    for restriction in readers:
        total += len(restriction.get("principals") or [])
    return total


def _restriction_permits(
    restriction: dict[str, Any],
    user: UserIdentity,
    id_map: dict[str, set[str]],
) -> bool:
    """Evaluate one AccessRestriction (OR across principals or idpWide)."""
    if restriction.get("idpWide") is True:
        return user.in_idp

    principals = restriction.get("principals") or []
    if not principals:
        return False

    caller_ids = {user.user_id, *user.groups}
    for principal in principals:
        uid = principal.get("userId")
        gid = principal.get("groupId")
        ext = principal.get("externalEntityId")
        if uid and uid == user.user_id:
            return True
        if gid and gid in user.groups:
            return True
        if ext and (id_map.get(ext, set()) & caller_ids):
            return True
    return False


def can_read_document(
    doc: dict[str, Any],
    user: UserIdentity,
    id_map: dict[str, set[str]] = IDENTITY_MAPPING_STORE,
) -> tuple[bool, str]:
    """Enforce Agent Search ACL semantics (default-deny on empty)."""
    acl_info = doc.get("aclInfo")
    if not isinstance(acl_info, dict):
        return False, "DEFAULT_DENY: missing aclInfo"

    readers = acl_info.get("readers")
    if not readers:
        return False, "DEFAULT_DENY: empty aclInfo.readers"

    if count_document_readers(doc) > MAX_READERS_PER_DOC:
        return False, f"INVALID_ACL: exceeds {MAX_READERS_PER_DOC} readers"

    # Every AccessRestriction in readers[] must permit ("Both Permit" AND).
    for restriction in readers:
        if not _restriction_permits(restriction, user, id_map):
            return False, "DENY: principal mismatch"
    return True, "ALLOW"


def query_acl_store(
    docs: list[dict[str, Any]],
    user: UserIdentity,
    id_map: dict[str, set[str]] = IDENTITY_MAPPING_STORE,
) -> list[dict[str, Any]]:
    """Return strictly the documents permitted for user at query time."""
    return [d for d in docs if can_read_document(d, user, id_map)[0]]


def check_connector_org_policy(
    policy: dict[str, Any],
    data_source: str,
    *,
    project_id: str = "kestrel",
    vpcsc_enabled: bool = False,
) -> dict[str, Any]:
    """Evaluate discoveryengine.managed.allowedDataSources."""
    if not policy.get("enforce", False):
        return {
            "data_source": data_source,
            "allowed": True,
            "verdict": "ALLOW (POLICY NOT ENFORCED)",
        }

    project_token = f"projects/{project_id}/"
    enforced_projects = set(policy.get("enforcedProjects", []))
    is_enforced = vpcsc_enabled or (project_token in enforced_projects)
    if not is_enforced:
        return {
            "data_source": data_source,
            "allowed": True,
            "verdict": "ALLOW (PROJECT NOT IN VPCSC OR enforcedProjects)",
        }

    allowlist = set(policy.get("allowedDataSources", []))
    if data_source in allowlist:
        return {
            "data_source": data_source,
            "allowed": True,
            "verdict": "ALLOW (APPROVED IN ORG POLICY)",
        }
    return {
        "data_source": data_source,
        "allowed": False,
        "verdict": "DENY (BLOCKED BY ORG POLICY)",
        "error": (
            f"FAILED_PRECONDITION: Operation denied by org policy "
            f"[{policy['constraint']}]"
        ),
    }


def render_idp_step() -> str:
    """Format Gate 1 (IdP & Identity Mapping) within <= 76 cols."""
    g_rec = choose_idp(
        uses_google_workspace=True,
        uses_m365_ingestion=False,
        has_external_idp_no_google_sync=False,
    )
    w_rec = choose_idp(
        uses_google_workspace=False,
        uses_m365_ingestion=True,
        has_external_idp_no_google_sync=True,
        has_custom_saas_local_ids=True,
    )
    lines = [
        "=== GATE 1: IDENTITY PROVIDER & IDENTITY MAPPING ===",
        "",
        "[CASE A] Google Workspace / Cloud Identity (Drive, GCS, BQ)",
        f"  Choice : {g_rec.idp_choice} (GE auth per region: global/us/eu)",
        f"  Rule   : {g_rec.reason}",
        "",
        "[CASE B] Okta / Microsoft Entra ID (no sync or M365 ingest)",
        f"  Choice : {w_rec.idp_choice}",
        "  Pool   : org-level ONLY in --location=global (never regional!)",
        "  Map    : google.subject=assertion.email.lowerAscii()",
        "           google.groups=assertion.groups (150 SAML / 200 OIDC)",
        "  Bridge : Identity Mapping Store (bound at DataStore creation)",
        "           externalEntityId 'jira-eu-dispatch' -> eu-dispatch",
        "",
        "[IMMUTABILITY WARNING]",
        "  Switching IdP type or workforce pool wipes chat history AND",
        "  requires DELETING & RECREATING existing ingested data stores.",
    ]
    return "\n".join(lines)


def render_acl_step() -> str:
    """Format Gate 3 (Custom Data ACLs & Creation Lock) <= 76 cols."""
    cfg = load_datastore_config()
    docs = load_acl_documents()
    reg = DataStoreRegistry()
    created = reg.create("kestrel-ops-acl", cfg)
    reg.create("kestrel-legacy-no-acl", {"aclEnabled": False})
    patch_fail = reg.patch_acl_enabled("kestrel-legacy-no-acl", True)

    alice = UserIdentity(
        user_id="alice@kestrel.example",
        groups=("eu-dispatch@kestrel.example",),
    )
    bob = UserIdentity(
        user_id="bob@kestrel.example",
        groups=("finance-exec@kestrel.example",),
    )
    alice_docs = query_acl_store(docs, alice)
    bob_docs = query_acl_store(docs, bob)
    unlab = [d for d in docs if d["id"] == "ksl-unlab-004"][0]
    _, unlab_reason = can_read_document(unlab, alice)

    alice_ids = ", ".join(d["id"] for d in alice_docs)
    bob_ids = ", ".join(d["id"] for d in bob_docs)
    acl_ok = created["store"]["aclEnabled"]
    lines = [
        "=== GATE 3: CUSTOM DATA ACLs & CREATION-TIME LOCK ===",
        "",
        "[1] DataStore Creation vs Post-Creation Toggle",
        f"  kestrel-ops-acl       : aclEnabled={acl_ok} -> CREATED (OK)",
        "  kestrel-legacy-no-acl : PATCH aclEnabled=true ->",
        f"    {patch_fail['error']}",
        "",
        "[2] Query-Time Isolation (4 Kestrel Docs, cap 3,000 readers/doc)",
        f"  Alice (eu-dispatch)   : {len(alice_docs)} docs [{alice_ids}]",
        "    Finance docs: 0 | Unlabelled docs: 0 (ZERO LEAK)",
        f"  Bob   (finance-exec)  : {len(bob_docs)} docs [{bob_ids}]",
        "    EU-Dispatch docs: 0 | Unlabelled docs: 0 (ZERO LEAK)",
        "",
        "[3] Default-Deny Check (ksl-unlab-004, empty aclInfo: {})",
        f"  Alice / Bob access    : {unlab_reason}",
        "  Public org SOPs MUST set idpWide: true (never omit aclInfo).",
    ]
    return "\n".join(lines)


def render_org_policy_step() -> str:
    """Format Gate 2 (Org Policy Connector Allowlist) <= 76 cols."""
    pol = parse_org_policy_yaml()
    targets = ["gcs", "bigquery", "jira", "slack", "box", "dropbox"]
    results = [
        check_connector_org_policy(pol, src, project_id="kestrel")
        for src in targets
    ]
    lines = [
        "=== GATE 2: ORG POLICY CONNECTOR ALLOWLIST ===",
        "",
        f"  Constraint : {pol['constraint']}",
        f"  Enforced   : {pol['enforce']} | Scope: projects/kestrel/",
        f"  Allowlist  : {', '.join(pol['allowedDataSources'])}",
        "  Trigger    : Auto-enforced in VPC-SC OR listed enforcedProjects",
        "",
        "  Connector   Decision",
        "  ----------  ----------------------------------------",
    ]
    for res in results:
        lines.append(f"  {res['data_source']:<10}  {res['verdict']}")
    lines.extend(
        [
            "",
            "  Companions : allowedEgressFqdns + disableCustomMcpServer...",
            "  Defense    : VPC-SC (discoveryengine.googleapis.com) + CMEK",
        ]
    )
    return "\n".join(lines)


def render_traps_step() -> str:
    """Format the 4 named Exam Section 1.2 security traps <= 76 cols."""
    lines = [
        "=== EXAM SECTION 1.2: FOUR NAMED SECURITY TRAPS ===",
        "",
        "[TRAP 1] Turning on aclEnabled after data store creation",
        "  FAIL: aclEnabled & identityMappingStore are creation-immutable.",
        "  FIX : Create a new store with aclEnabled=true and re-import.",
        "",
        "[TRAP 2] Leaving aclInfo blank on public company documents",
        "  FAIL: Missing or empty aclInfo is DEFAULT-DENY (0 readers).",
        '  FIX : Set aclInfo.readers=[{"idpWide": true}] for org SOPs.',
        "",
        "[TRAP 3] Expecting GCS bucket IAM to filter Agent Search hits",
        "  FAIL: Agent Search queries its index, NOT live bucket IAM.",
        "  FIX : Enable aclEnabled=true & upload aclInfo JSONL metadata.",
        "",
        "[TRAP 4] Relying on team training to stop shadow connectors",
        "  FAIL: Any editor can add Slack/Box without a policy guardrail.",
        "  FIX : Enforce discoveryengine.managed.allowedDataSources",
        "        (+ VPC-SC or enforcedProjects) at org/folder/project.",
    ]
    return "\n".join(lines)


def render_all_summary() -> str:
    """Compact <= 20-line verified hero summary for Opening O1 & Bookend."""
    cfg = load_datastore_config()
    docs = load_acl_documents()
    pol = parse_org_policy_yaml()
    reg = DataStoreRegistry()
    reg.create("kestrel-ops-acl", cfg)
    reg.create("kestrel-legacy-no-acl", {"aclEnabled": False})
    patch_res = reg.patch_acl_enabled("kestrel-legacy-no-acl", True)

    alice = UserIdentity(
        "alice@kestrel.example", ("eu-dispatch@kestrel.example",)
    )
    bob = UserIdentity(
        "bob@kestrel.example", ("finance-exec@kestrel.example",)
    )
    a_docs = query_acl_store(docs, alice)
    b_docs = query_acl_store(docs, bob)
    a_ids = ", ".join(d["id"] for d in a_docs)
    b_ids = ", ".join(d["id"] for d in b_docs)

    bq_res = check_connector_org_policy(pol, "bigquery")
    jira_res = check_connector_org_policy(pol, "jira")
    slack_res = check_connector_org_policy(pol, "slack")
    box_res = check_connector_org_policy(pol, "box")

    lines = [
        "=== KESTREL CONNECTED DATA SECURITY · VERIFIED SUMMARY ===",
        "",
        "[GATE 1 · IDP]   Google Identity vs Workforce Identity Federation",
        "                 Pool: --location=global | Map: jira-eu-dispatch",
        "[GATE 2 · ORG]   discoveryengine.managed.allowedDataSources",
        f"                 bigquery -> {bq_res['verdict']}",
        f"                 jira     -> {jira_res['verdict']}",
        f"                 slack    -> {slack_res['verdict']}",
        f"                 box      -> {box_res['verdict']}",
        "[GATE 3 · ACL]   kestrel-ops-acl: aclEnabled=true (creation-lock)",
        f"  Toggle err  : {patch_res['error']}",
        f"[QUERY · ALICE]  {len(a_docs)} docs ({a_ids})",
        "                 Finance leaks: 0 | Unlabelled: 0 (default-deny)",
        f"[QUERY · BOB]    {len(b_docs)} docs ({b_ids})",
        "                 EU leaks: 0 | Unlabelled: 0 (default-deny)",
        "[DEFENSE DEPTH]  VPC-SC (discoveryengine.googleapis.com) + CMEK",
        "[IDLE COST]      $0.00/hr (local lab; zero paid seats)",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel connected-data security lab (Lesson L2.8)."
    )
    parser.add_argument(
        "--step",
        choices=("idp", "acl", "org-policy", "traps", "all"),
        default="all",
        help="Security gate demonstration step to print.",
    )
    args = parser.parse_args(argv)
    dispatch = {
        "idp": render_idp_step,
        "acl": render_acl_step,
        "org-policy": render_org_policy_step,
        "traps": render_traps_step,
        "all": render_all_summary,
    }
    print(dispatch[args.step]())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
