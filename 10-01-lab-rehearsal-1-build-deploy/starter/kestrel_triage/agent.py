"""Starter agent skeleton for Kestrel Triage timed Part 2 rehearsal.

Complete the TODOs below to satisfy Requirements R1 & R3:
- R1: 3-stage SequentialAgent with tiered models (gemini-3.5-flash-lite,
  gemini-3.8-flash, gemini-3.5-flash-lite) chaining output_key state.
- R3: App(plugins=[TriageLoopGuardPlugin()], resumability_config=
  ResumabilityConfig(is_resumable=True)) and RunConfig(max_llm_calls=8).
"""

from __future__ import annotations

from typing import Any

# TODO(R1): Define FAST_MODEL, MAIN_MODEL, and 3-stage SequentialAgent
root_agent: Any = None

# TODO(R3): Wire App(plugins=[...], resumability_config=...)
app: Any = None


def build_run_config() -> Any:
    """TODO(R3): Return RunConfig(max_llm_calls=8)."""
    return None
