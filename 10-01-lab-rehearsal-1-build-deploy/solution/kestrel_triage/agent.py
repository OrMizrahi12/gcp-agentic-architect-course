"""Kestrel Triage 3-stage SequentialAgent & Resumable ADK 2.15.1 App.

Satisfies Requirements R1, R3, and local smoke checks for R6:
- Stage 1: intake_classifier  (gemini-3.5-flash-lite -> triage_ticket)
- Stage 2: policy_resolver    (gemini-3.8-flash      -> credit_decision)
- Stage 3: customer_responder (gemini-3.5-flash-lite -> final_reply)
- App(plugins=[TriageLoopGuardPlugin()], resumability_config=
  ResumabilityConfig(is_resumable=True)) — zero deprecated Runner(plugins)
- RunConfig(max_llm_calls=8)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import warnings

from .plugins import TriageLoopGuardPlugin
from .tools import (
    LEDGER,
    build_triage_tools,
    issue_delay_credit,
    lookup_parcel,
    needs_credit_approval,
)

try:
    from google.adk.agents import LlmAgent, SequentialAgent
    from google.adk.agents.run_config import RunConfig
    from google.adk.apps.app import App, ResumabilityConfig

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib offline fallback
    HAS_ADK = False

    @dataclass
    class LlmAgent:  # type: ignore[no-redef]
        name: str
        model: str
        instruction: str
        output_key: str = ""
        tools: list[Any] = field(default_factory=list)

    @dataclass
    class SequentialAgent:  # type: ignore[no-redef]
        name: str
        sub_agents: list[Any]

    @dataclass
    class ResumabilityConfig:  # type: ignore[no-redef]
        is_resumable: bool = False

    @dataclass
    class App:  # type: ignore[no-redef]
        name: str
        root_agent: Any
        plugins: list[Any] = field(default_factory=list)
        resumability_config: Any = None

    @dataclass
    class RunConfig:  # type: ignore[no-redef]
        max_llm_calls: int = 500


FAST_MODEL = "gemini-3.5-flash-lite"
MAIN_MODEL = "gemini-3.8-flash"
MAX_LLM_CALLS = 8


def build_triage_pipeline(
    *,
    fast_model: str = FAST_MODEL,
    main_model: str = MAIN_MODEL,
) -> Any:
    """Build the 3-stage tiered SequentialAgent passing state keys."""
    intake_classifier = LlmAgent(
        name="intake_classifier",
        model=fast_model,
        instruction=(
            "Extract parcel_id (KC-XXXXX), delay_hours, and requested "
            "credit amount_usd as compact JSON for Kestrel support."
        ),
        output_key="triage_ticket",
    )
    policy_resolver = LlmAgent(
        name="policy_resolver",
        model=main_model,
        instruction=(
            "Read {triage_ticket}. Always call lookup_parcel first. "
            "If delay_hours >= 24 and parcel exists, call "
            "issue_delay_credit once with an idempotency_key. "
            "Amounts > $50 pause automatically for human confirmation."
        ),
        tools=build_triage_tools(),
        output_key="credit_decision",
    )
    customer_responder = LlmAgent(
        name="customer_responder",
        model=fast_model,
        instruction=(
            "Write one clear, polite Kestrel Couriers response from "
            "{triage_ticket} and {credit_decision}. Never invent IDs."
        ),
        output_key="final_reply",
    )
    # SequentialAgent remains in-scope on the GCP PAA exam guide while
    # carrying an ADK 2.x deprecation note pointing to Graph Workflow.
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="SequentialAgent is deprecated in favor of Workflow",
            category=DeprecationWarning,
        )
        return SequentialAgent(
            name="kestrel_triage_pipeline",
            sub_agents=[
                intake_classifier,
                policy_resolver,
                customer_responder,
            ],
        )


def build_triage_app(pipeline: Any | None = None) -> Any:
    """Create the resumable ADK 2.15.1 App with plugin loop guard."""
    active_pipeline = (
        pipeline if pipeline is not None else build_triage_pipeline()
    )
    return App(
        name="kestrel_triage",
        root_agent=active_pipeline,
        plugins=[TriageLoopGuardPlugin()],
        resumability_config=ResumabilityConfig(is_resumable=True),
    )


def build_run_config(max_llm_calls: int = MAX_LLM_CALLS) -> Any:
    """Return a strictly bounded RunConfig (max_llm_calls=8)."""
    if max_llm_calls <= 0:
        raise ValueError("max_llm_calls must be positive")
    return RunConfig(max_llm_calls=max_llm_calls)


def run_local_smoke_check() -> dict[str, Any]:
    """Run deterministic R6 smoke checks without cloud billing."""
    LEDGER.reset()
    rc = build_run_config()
    p_auto = lookup_parcel("KC-91024")
    auto_hitl = needs_credit_approval("KC-91024", 35.0, "28h weather delay")
    credit_1 = issue_delay_credit(
        "KC-91024", 35.0, "28h weather delay", "smoke-kc91024-35"
    )
    credit_replay = issue_delay_credit(
        "KC-91024", 35.0, "28h weather delay", "smoke-kc91024-35"
    )
    p_hitl = lookup_parcel("KC-91088")
    over_cap_hitl = needs_credit_approval(
        "KC-91088", 75.0, "52h customs delay"
    )
    ok = (
        p_auto["status"] == "OK"
        and p_hitl["status"] == "OK"
        and auto_hitl is False
        and over_cap_hitl is True
        and credit_1["status"] == "EXECUTED"
        and credit_replay["replayed"] is True
        and len(LEDGER.entries) == 1
        and rc.max_llm_calls == MAX_LLM_CALLS
        and len(root_agent.sub_agents) == 3
    )
    return {
        "ok": ok,
        "stages": [a.name for a in root_agent.sub_agents],
        "auto_credit_hitl": auto_hitl,
        "over_cap_hitl": over_cap_hitl,
        "ledger_writes": len(LEDGER.entries),
        "idempotent_replay": credit_replay["replayed"],
        "max_llm_calls": rc.max_llm_calls,
        "resumable": bool(app.resumability_config.is_resumable),
    }


root_agent = build_triage_pipeline()
app = build_triage_app(root_agent)
