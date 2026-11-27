"""Kestrel Couriers Dispatch agent equipped with ADK SkillToolset.

Demonstrates Exam Section 3.1 runtime agent skills on google-adk 2.15.1:
  - Local Agent Skills loaded via `load_skill_from_dir`
  - Progressive disclosure (L1 metadata -> L2 load_skill -> L3 resource)
  - Optional swap to central `GCPSkillRegistry` (`search_skills` + cache)
"""

from __future__ import annotations

from pathlib import Path

from google.adk import Agent
from google.adk.skills import load_skill_from_dir
from google.adk.tools.skill_toolset import (
    SkillDiscoveryMode,
    SkillToolset,
)

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"

PARCEL_DB: dict[str, dict[str, object]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "service_tier": "EXPRESS_NEXT_DAY",
        "status": "DELIVERED_LATE",
        "delayed_hours": 30,
        "cause": "hub_sorting_failure",
        "shipping_fee_usd": 42.00,
    },
    "KC-90315": {
        "tracking_id": "KC-90315",
        "service_tier": "PRIORITY_2DAY",
        "status": "DELIVERED_LATE",
        "delayed_hours": 54,
        "cause": "regional_severe_weather",
        "shipping_fee_usd": 48.00,
    },
    "KC-77104": {
        "tracking_id": "KC-77104",
        "service_tier": "STANDARD_GROUND",
        "status": "IN_TRANSIT",
        "delayed_hours": 12,
        "cause": "normal_transit",
        "shipping_fee_usd": 18.00,
    },
}


def lookup_parcel(tracking_id: str) -> dict[str, object]:
    """Look up Kestrel parcel delivery status, delay hours, and cause."""
    parcel = PARCEL_DB.get(tracking_id.strip().upper())
    if parcel is None:
        return {
            "status": "not_found",
            "tracking_id": tracking_id,
        }
    return dict(parcel)


refund_skill = load_skill_from_dir(SKILLS_DIR / "kestrel-refund-triage")
hazmat_skill = load_skill_from_dir(SKILLS_DIR / "kestrel-hazmat-routing")

# EAGER puts compact L1 XML metadata directly in the system prompt for a
# small, stable catalog; LAZY (ADK 2.15.1 default) exposes `list_skills`.
dispatch_skills = SkillToolset(
    skills=[refund_skill, hazmat_skill],
    discovery_mode=SkillDiscoveryMode.EAGER,
)


def build_registry_skill_toolset(
    project_id: str,
    location: str = "us-central1",
) -> SkillToolset:
    """Optional factory bridging local skills and central Skill Registry."""
    from google.adk.integrations.skill_registry import GCPSkillRegistry

    registry = GCPSkillRegistry(
        project_id=project_id,
        location=location,
    )
    return SkillToolset(
        skills=[refund_skill],
        registry=registry,
        discovery_mode=SkillDiscoveryMode.EAGER,
    )


root_agent = Agent(
    model="gemini-3.8-flash",
    name="kestrel_dispatch_skills",
    description=(
        "Kestrel Couriers Dispatch support agent with runtime skills."
    ),
    instruction=(
        "You are Dispatch, Kestrel Couriers' support agent. "
        "Before answering any refund or hazmat request, check your "
        "available skills, load the matching skill with load_skill, "
        "load any referenced L3 files with load_skill_resource, and "
        "follow its steps strictly."
    ),
    tools=[lookup_parcel, dispatch_skills],
)
