"""Kestrel Couriers Dispatch workflow agents package (Lesson 6.5).

Demonstrates ADK deterministic template workflow agents:
  - SequentialAgent (strict ordered pipeline with output_key state chaining)
  - ParallelAgent + outer SequentialAgent (concurrent fan-out + safe join)
  - LoopAgent (bounded iterative refinement with actions.escalate=True)
"""

from __future__ import annotations

__all__ = [
    "pipeline_demo",
    "parallel_fanout_demo",
    "refinement_loop_demo",
]
