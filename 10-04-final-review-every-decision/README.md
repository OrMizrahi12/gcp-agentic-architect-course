# Lesson 10.4 — Final Review: Every Decision in One Pass

Full-course capstone synthesis covering **all 5 Exam Guide sections (100% weight, all 28 official in-scope tools)** of the *Google Cloud Certified Professional Agentic Architect* exam in one calm, constraint-first pass. Every platform boundary, hard limit, IAM role, protocol requirement, and consumption option is verified against official Google Cloud and ADK `2.15.1` documentation (`2026-11-26`).

## Files in This Kit

- **`decision_atlas.py`** — Zero-dependency Python 3 standard-library interactive CLI (`--step overview | sec1 | sec2 | sec3 | sec4 | sec5 | rapid-fire [--id 1..10] [--mask] | traps | all`, `--check-layout`) covering all 5 exam domains, the 10-Constraint Rapid-Fire Recall Drill (`#01..#10`, with `--mask` for active prediction before pressing Enter), and the Top 10 Course-Wide Fatal Exam Traps. Every screen fits cleanly within `<= 76 x 24` terminal bounds with zero line wraps.
- **`master-decision-atlas-card.md`** — Printable and terminal-friendly (`<= 76` columns on every line) **Every Decision in One Pass** reference card covering Sections 1–5 plus the 10-Constraint Rapid-Fire Recall Key.
- **`test_decision_atlas.py`** — Standard-library `unittest` suite (`7/7` tests) verifying 20-screen layout bounds, VT100 cursor hide/restore safety, all 5 section weights (`100%`) and verified boundaries, 10 balanced rapid-fire cards and `--mask` behavior, 76-column card width, CLI execution, and Top 10 Traps integrity.

## Running the Atlas and Unit Tests Locally

```bash
# View the 5-section Master Decision Atlas overview (100% exam weights)
python3 decision_atlas.py --step overview

# Walk individual exam sections (1..5) or the Top 10 Fatal Traps
python3 decision_atlas.py --step sec1
python3 decision_atlas.py --step sec3
python3 decision_atlas.py --step traps

# Run the 10-Constraint Rapid-Fire Recall Board or masked self-test cards
python3 decision_atlas.py --step rapid-fire
ATLAS_WAIT=1 python3 decision_atlas.py --step rapid-fire --id 5 --mask
ATLAS_WAIT=1 python3 decision_atlas.py --step rapid-fire --id 9 --mask

# Verify all 20 screens fit <= 76x24 and run the 7/7 unit test suite
python3 decision_atlas.py --check-layout
python3 -B -m unittest -v test_decision_atlas.py

# Preview the printable 76-column Master Decision Atlas card
sed -n '1,22p' master-decision-atlas-card.md
```

## The Three-Step Constraint-First Recall Loop

1. **Isolate the Deciding Constraint:** Anchor every exam scenario on audience (internal employee vs external customer), residency/CMEK, traffic pattern, protocol role (tools vs opaque peers), or governance boundary before naming a product.
2. **Apply Hard-Limit Disqualification:** Immediately cut options that violate hard platform ceilings — Workflow Builder sub-agent depth `1` & `800K` Knowledge cap, probabilistic Rules (`24 KB`) vs deterministic `PreToolUse` hooks, API-only Gemini 4 (`thinking_budget` = HTTP `400`, implicit-only `95%` cache, no CMEK on `global`), Agent Runtime `0` GPUs / `0` custom MCPs / `max_instances=100` under VPC-SC, Flex (`3.8` & earlier only) and Deferred (`global` only) vs regional Gemini 4 Batch (`97.5%` cached discount), and single-agent SPIFFE PAB rejection.
3. **Separate Every Control Layer:** Keep build surface (`Sec 1`), coding agent & sandbox (`Sec 2`), model/store/retrieval/protocol (`Sec 3`), eval/runtime/ops/tier (`Sec 4`), and identity/PAB/Agent Gateway/Model Armor/SDP/HITL (`Sec 5`) distinct so no look-alike product sneaks past review.
