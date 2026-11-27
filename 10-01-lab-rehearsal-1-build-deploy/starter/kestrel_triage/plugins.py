"""Starter plugin stub for Kestrel Triage timed Part 2 rehearsal.

Complete the TODO below to satisfy Requirement R3:
- Subclass ADK BasePlugin as TriageLoopGuardPlugin
- Cap repeated identical tool calls (max_identical_tool_calls=2)
- Block duplicate non-idempotent credit writes
"""

from __future__ import annotations


class TriageLoopGuardPlugin:
    """TODO(R3): Subclass google.adk.plugins.base_plugin.BasePlugin."""

    def __init__(self, name: str = "triage_loop_guard") -> None:
        self.name = name
