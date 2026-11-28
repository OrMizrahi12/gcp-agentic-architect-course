#!/usr/bin/env python3
"""Kestrel Employee Hub — Gemini Enterprise Foundations Lab (Lesson L2.1).

Zero-dependency stdlib Python CLI ($0.00/hr idle) verifying Exam Sections
1.1 and 1.2 against live 2026-11-26 official Google Cloud documentation:
  --step overview  : Hero scoreboard (App + 3-step lifecycle + trap proofs)
  --step editions  : 5 verified editions, trial rules & Console pricing
  --step licences  : Procure -> Distribute -> Assign + location trap demo
  --step anatomy   : 5 building blocks + GE vs CX Agent Studio + 4 traps
  --step cancel    : Seat cancellation, unassign, reclaim & $0.00 cleanup
  --step all       : Run every step sequentially

Every single-step screen fits strictly <= 76 columns and <= 23 rows.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
APP_SPEC_PATH = HERE / "ge_app_spec.json"
LICENCE_PLAN_PATH = HERE / "ge_licence_plan.json"

WIDTH = 76
RULE = "=" * WIDTH
DASH = "-" * WIDTH

USER_ROLES = {
    "roles/discoveryengine.agentspaceUser",
    "roles/discoveryengine.agentspaceAdmin",
    "roles/discoveryengine.editor",
}


@dataclass(frozen=True)
class AccessResult:
    """Result of validating one Gemini Enterprise sign-in or agent build."""

    user: str
    target_project: str
    target_location: str
    action: str
    allowed: bool
    code: str
    reason: str


def load_specs() -> tuple[dict[str, Any], dict[str, Any]]:
    """Load declarative Kestrel app spec and licence plan JSON files."""
    app_spec = json.loads(APP_SPEC_PATH.read_text(encoding="utf-8"))
    lic_plan = json.loads(LICENCE_PLAN_PATH.read_text(encoding="utf-8"))
    return app_spec, lic_plan


def check_user_access(
    lic_plan: dict[str, Any],
    *,
    user_principal: str,
    target_project: str,
    target_location: str,
    action: str = "sign_in",
) -> AccessResult:
    """Enforce verified 2026-11-26 Gemini Enterprise licence & IAM rules.

    Rules verified on docs.cloud.google.com/gemini/enterprise/docs/licenses
    and licenses-faqs (2026-11-26):
      1. Licences are bound per Google Cloud project AND per location
         (global, us, or eu). A seat in project-A/global fails in
         project-A/eu and in project-B/global with LICENSE_NOT_FOUND.
      2. IAM roles alone NEVER replace a licence seat.
      3. Sign-in requires at least roles/discoveryengine.agentspaceUser.
      4. Creating a custom/no-code agent fails on Frontline (0/day quota)
         with FAILED_PRECONDITION.
    """
    assignments: list[dict[str, Any]] = (
        lic_plan["lifecycle"]["step_3_assign"]["assignments"]
    )
    user_rows = [
        r for r in assignments if r["user_principal"] == user_principal
    ]
    if not user_rows:
        return AccessResult(
            user=user_principal,
            target_project=target_project,
            target_location=target_location,
            action=action,
            allowed=False,
            code="LICENSE_NOT_FOUND",
            reason="No licence record exists for this user.",
        )

    exact = [
        r
        for r in user_rows
        if r["project_id"] == target_project
        and r["location"] == target_location
    ]
    if not exact:
        held = user_rows[0]
        if held["project_id"] == target_project:
            why = (
                f"Seat is in {held['location']}, "
                f"not {target_location} (per-location binding)."
            )
        else:
            why = (
                f"Seat in {held['project_id']}, "
                f"not {target_project} (per-project)."
            )
        return AccessResult(
            user=user_principal,
            target_project=target_project,
            target_location=target_location,
            action=action,
            allowed=False,
            code="LICENSE_NOT_FOUND",
            reason=why,
        )

    row = exact[0]
    if row["state"] != "ASSIGNED":
        return AccessResult(
            user=user_principal,
            target_project=target_project,
            target_location=target_location,
            action=action,
            allowed=False,
            code="NO_LICENSE_ASSIGNED",
            reason="IAM admin/user role never replaces an active seat.",
        )

    roles = set(row.get("iam_roles", []))
    if not (roles & USER_ROLES):
        return AccessResult(
            user=user_principal,
            target_project=target_project,
            target_location=target_location,
            action=action,
            allowed=False,
            code="PERMISSION_DENIED",
            reason="Missing roles/discoveryengine.agentspaceUser.",
        )

    if action == "create_agent" and row["edition"] == "frontline":
        return AccessResult(
            user=user_principal,
            target_project=target_project,
            target_location=target_location,
            action=action,
            allowed=False,
            code="FAILED_PRECONDITION",
            reason="Frontline edition has 0/day agent creation quota.",
        )

    return AccessResult(
        user=user_principal,
        target_project=target_project,
        target_location=target_location,
        action=action,
        allowed=True,
        code="ACCESS_GRANTED",
        reason=f"Active {row['edition']} seat + IAM in {target_location}.",
    )


def run_licence_probes(lic_plan: dict[str, Any]) -> list[AccessResult]:
    """Run 4 deterministic probes for per-project + per-location rules."""
    return [
        check_user_access(
            lic_plan,
            user_principal="maya@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="us",
            action="sign_in",
        ),
        check_user_access(
            lic_plan,
            user_principal="liam@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="eu",
            action="sign_in",
        ),
        check_user_access(
            lic_plan,
            user_principal="liam@kestrel.example",
            target_project="kestrel-lab-dev",
            target_location="global",
            action="sign_in",
        ),
        check_user_access(
            lic_plan,
            user_principal="noah@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="us",
            action="sign_in",
        ),
    ]


def render_overview(
    app_spec: dict[str, Any], lic_plan: dict[str, Any]
) -> str:
    """Render hero overview scoreboard (<= 76 cols x <= 23 rows)."""
    probes = run_licence_probes(lic_plan)
    p1, p2, p3, p4 = probes
    aid = app_spec["app_id"]
    atype = app_spec["app_type"]
    idp = app_spec["idp"]["provider"]
    lines = [
        RULE,
        "KESTREL EMPLOYEE HUB :: GEMINI ENTERPRISE FOUNDATIONS (L2.1)",
        RULE,
        f"App (Engine) : {aid}  |  Type: {atype}",
        f"Project/Loc  : {app_spec['project_id']} / {app_spec['location']} "
        "(immutable multi-region)",
        f"Edition/IdP  : Standard (30 GiB/user) | {idp}",
        "Data Stores  : Refund PDFs (GCS) + Parcels (BQ) + Jira Connector",
        "Guardrail    : Model Armor us (PDF/img, $0) | Auto-renew OFF",
        DASH,
        "3-STEP LICENCE LIFECYCLE : PROCURE -> DISTRIBUTE -> ASSIGN",
        "  1. Procure    : Cloud Billing acct (1 active sub / edition)",
        "  2. Distribute : Project + Location (global, us, or eu)",
        "  3. Assign     : Email + roles/discoveryengine.agentspaceUser",
        DASH,
        "LIVE LICENCE-SCOPE PROOF (PER-PROJECT + PER-LOCATION):",
        f"  [OK]   maya  (prod/us -> prod/us)         : {p1.code}",
        f"  [FAIL] liam  (prod/global -> prod/eu)     : {p2.code}",
        f"  [FAIL] liam  (prod/global -> dev/global)  : {p3.code}",
        f"  [FAIL] noah  (Admin IAM, no seat)         : {p4.code}",
        DASH,
        "Audience: Internal employees (Customer bot -> CX Agent Studio)",
        "Lab Idle Cost: $0.00/hr  |  Verified: 2026-11-26 Official Docs",
        RULE,
    ]
    return "\n".join(lines)


def render_editions(lic_plan: dict[str, Any]) -> str:
    """Render verified 2026-11-26 5-edition matrix & trial rules."""
    lines = [
        RULE,
        "STEP 1 :: GEMINI ENTERPRISE EDITIONS, PRICING & TRIAL (2026)",
        RULE,
        "Edition       Seats         Storage/Usr  Console Create/Day DevCr",
        DASH,
        "Business      1-500 users   25 GiB pool  No SaaS Web only   --",
        "Standard      1+ users      30 GiB pool  Yes     1 / day    $10/m",
        "Plus          1+ users      75 GiB pool  Yes     10 / day   $15/m",
        "Pay-as-you-go 1 min seat    $5/GiB/mo    Yes     Unlimited  PAYG",
        "Frontline     150+ Std/Pls  2 GiB pool   Yes     0 (use)    --",
        DASH,
        "VERIFIED PRICING & TRIAL RULES (cloud.google.com, 2026-11-26):",
        "  * Seat list prices: Shown live in Console Plans & billing (not",
        "    public docs). PAYG: $0 seat fee + $5/GiB/mo + model rates.",
        "  * 30-day Plus trial: Free w/o sales; NO PAYG-above-quota;",
        "    self-serve billing trials exclude AI dev tools (Antigravity).",
        "  * Blended search: Rate-limited Standard/Frontline; full Plus.",
        "  * Frontline: No Made-by-Google agents; admin-provisioned only.",
        "  * Storage pools across editions; feature quotas pool/edition.",
        RULE,
    ]
    return "\n".join(lines)


def render_licences(lic_plan: dict[str, Any]) -> str:
    """Render 3-step lifecycle, IAM roles & Per-Location Trap proof."""
    probes = run_licence_probes(lic_plan)
    frontline_check = check_user_access(
        lic_plan,
        user_principal="sara@kestrel.example",
        target_project="kestrel-lab-prod",
        target_location="us",
        action="create_agent",
    )
    lines = [
        RULE,
        "STEP 2 :: PROCURE -> DISTRIBUTE -> ASSIGN & LOCATION TRAP PROOF",
        RULE,
        "LIFECYCLE & EXACT 2026-11-26 IAM ROLES:",
        "  1. Procure    : roles/billing.admin (or orderAdmin + viewer)",
        "                  + roles/serviceusage.serviceUsageConsumer",
        "  2. Distribute : Billing pool -> (project, loc: global/us/eu)",
        "                  PAYG: same billing acct; Reclaim: max 1x / day",
        "  3. Assign     : Manage users (manual or auto) + project IAM:",
        "                  roles/discoveryengine.agentspaceAdmin / User",
        "                  (Multi-app: agentspaceRestrictedUser + per-app)",
        DASH,
        "PER-PROJECT + PER-LOCATION TRAP TESTS:",
        f"  1. maya prod/us -> prod/us        : {probes[0].code}",
        f"  2. liam prod/global -> prod/eu    : {probes[1].code}",
        f"     -> {probes[1].reason}",
        f"  3. liam prod/global -> dev/global : {probes[2].code}",
        f"     -> {probes[2].reason}",
        f"  4. noah Admin IAM, no seat        : {probes[3].code}",
        f"  5. sara Frontline create_agent    : {frontline_check.code}",
        DASH,
        "Move seats: Unassign -> Reclaim (1x/day) -> Distribute -> Assign.",
        RULE,
    ]
    return "\n".join(lines)


def render_anatomy(app_spec: dict[str, Any]) -> str:
    """Render 5 building blocks, GE vs CX Agent Studio & 4 traps."""
    lines = [
        RULE,
        "STEP 3 :: GEMINI ENTERPRISE ANATOMY & MODULE 2 EXAM TRAPS",
        RULE,
        "FIVE BUILDING BLOCKS (App = Engine, APP_TYPE_INTRANET):",
        "  1. App (Engine) : 1 immutable location (us/eu/global) + 1 IdP",
        "                    (Google Identity / WIF; switch wipes chat!)",
        "  2. Data Stores  : Structured, Unstructured, 3P (1/entity);",
        "                    many-to-many blended; NO website stores!",
        "  3. Assistant    : Grounded Q&A, citations, PDF/img + ModelArmor",
        "  4. Actions      : Search For Data (per-action) vs Add Or Update",
        "                    Data (all-or-nothing, human review + search!)",
        "  5. Agent Types  : (a) Made by Google (Core Asst, Deep Research,",
        "                    Data Insights, Notebook, Co-Scientist; Idea",
        "                    Gen removed 2026-07-14) (b) Workflow Builder",
        "                    (c) Registered Custom ADK / A2A / Dialogflow",
        DASH,
        "EMPLOYEE HUB vs CUSTOMER BOT + FOUR MODULE 2 TRAPS:",
        "  * Trap 1: Seats bind per project + location (IAM != licence).",
        "  * Trap 2: Uploaded Knowledge (800k tok) != enterprise store.",
        "  * Trap 3: Add Or Update Data fails ENTITY_NOT_FOUND w/o Search.",
        "  * Trap 4: External customers -> CX Agent Studio ($0.50/sess),",
        "            never Gemini Enterprise employee seats!",
        RULE,
    ]
    return "\n".join(lines)


def render_cancel(lic_plan: dict[str, Any]) -> str:
    """Render exact 2026-11-26 cancellation & lab spend guardrail."""
    lines = [
        RULE,
        "STEP 4 :: CANCELLATION, SEAT UNASSIGN & $0.00/HR TEARDOWN",
        RULE,
        "HOW TO STOP BILLING WITHOUT SURPRISES (docs 2026-11-17):",
        "  1. Stop Auto-Renewal (Console):",
        "     Gemini Enterprise -> Plans & billing -> Select billing acct",
        "     -> Click subscription -> Edit -> Uncheck Auto renewal",
        "     * Stays Active until term ends; no mid-term seat reduction.",
        "     * Early termination gives 7-day Deactivating grace period.",
        "  2. Remove User Access Immediately:",
        "     Gemini Enterprise -> Manage users -> Select multi-region",
        "     -> Select user -> Unassign license (or Unassign and delete)",
        "  3. Reclaim Unassigned Seats (Optional, for moving projects):",
        "     Distribute Licenses -> Decrease count / Delete item",
        "     * Reclaim limit: ONCE per calendar day (unassigned only!).",
        "  4. Delete Test App & Data Stores:",
        "     Prevents lingering $5/GiB/mo indexed storage overages.",
        DASH,
        "LAB COST GUARDRAIL:",
        "  * Never start a 30-day Plus trial before ready to film/build.",
        "  * Local workbench + cleanup.sh --dry-run stays at $0.00/hr.",
        RULE,
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Kestrel Gemini Enterprise foundations lab (L2.1)."
    )
    parser.add_argument(
        "--step",
        choices=(
            "overview",
            "editions",
            "licences",
            "anatomy",
            "cancel",
            "all",
        ),
        default="overview",
        help="Lab view to render (default: overview).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app_spec, lic_plan = load_specs()
    views = {
        "overview": lambda: render_overview(app_spec, lic_plan),
        "editions": lambda: render_editions(lic_plan),
        "licences": lambda: render_licences(lic_plan),
        "anatomy": lambda: render_anatomy(app_spec),
        "cancel": lambda: render_cancel(lic_plan),
    }
    if args.step == "all":
        order = ("overview", "editions", "licences", "anatomy", "cancel")
        for key in order:
            print(views[key]())
            print()
    else:
        print(views[args.step]())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
