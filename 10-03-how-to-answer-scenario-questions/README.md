# Lesson 10.3 — How to Answer Scenario Questions

Part 1 exam strategy drill for the **Google Cloud Certified Professional Agentic Architect** certification (`120 min · 50–60 multiple-choice & multiple-select questions · total-exam scoring · zero guessing penalty`). Covers the **4-Step Elimination Method**, all **5 Distractor Archetypes**, **3 original cross-section scenarios** (`Q1=C · Q2=B · Q3=A+D` **Choose TWO** across Sections 1, 3, 4, and 5), and the **120-Minute Two-Pass Pacing Plan** (`85 + 30 + 5 = 120 min`) with the Minute-65 50/50 split rule. All exam rules and cross-section platform limits are verified against official Google Cloud documentation (`2026-11-26`).

## Files in This Kit

- **`scenario_method_trainer.py`** — Self-contained Python 3 standard-library interactive terminal trainer (zero cloud account or third-party packages required). Walks through the 4-Step Elimination Method, 5 Distractor Archetypes, 120-Minute Two-Pass Pacing Plan, **3 cross-section scenarios** (`Q1=C · Q2=B · Q3=A+D` Choose TWO) with inline amber Deciding Constraint highlighting and 6 progressive stages (`ASK` → `MARK` → `ELIM 1..3` → `PASS`), plus the `3 / 3 VERIFIED` scorecard.
- **`test_scenario_method.py`** — Standard-library `unittest` suite (`9/9` checks) verifying all 3 scenarios and 5 distractor archetypes, Choose-Two pillar structure, strict `<= 76×24` terminal layout across all 23 frames, inline amber constraint highlighting, terminal cursor hide/restore safety, `85 + 30 + 5 = 120` pacing math & `100%` section weights, strategy-card width (`<= 76` cols) and completeness, syntax compilation, and CLI rendering.
- **`exam-pacing-method-card.md`** — Printable and terminal-friendly (`<= 76` columns) one-page Part 1 Exam Strategy Card covering the 4-Step Method, 5 Distractor Archetypes, 120-Minute Two-Pass Pacing Plan, Official Section Weights, Choose-Two rules, and Q1–Q3 summary.

## Running the Trainer and Tests Locally

```bash
# Run the interactive terminal trainer
# Keys: Enter/Space: next | b: back | m: method | a: archetypes | p: pacing | 1-3: Q1-Q3 | s: score | q: quit
python3 scenario_method_trainer.py

# Jump directly to one screen or run the layout self-check
python3 scenario_method_trainer.py --screen method
python3 scenario_method_trainer.py --screen q1_mark
python3 scenario_method_trainer.py --screen pacing
python3 scenario_method_trainer.py --check-layout

# Run the unit test suite (9/9 checks)
python3 -B -m unittest -v test_scenario_method.py

# Print the terminal-sized quick-reference tables
sed -n '8,25p' exam-pacing-method-card.md    # 4-Step Method & 5 Distractor Archetypes
sed -n '29,51p' exam-pacing-method-card.md   # 120-Minute Two-Pass Clock & Section Weights
```

## Core Exam-Day System

1. **4-Step Elimination Funnel:** Read the final ask first (`Single-select` vs `Choose TWO` + primary goal) → extract 2–3 **Deciding Constraints** (hard limits, residency, zero-code, `"AND"` clauses) → strike three options by concrete technical mechanism across the **5 Distractor Archetypes** (*Over-Engineered Hammer*, *Wrong Layer / Look-Alike*, *Hidden Hard-Limit Violation*, *Half-Right Clause Trap*, *Deprecated / Anti-Pattern Bait*) → re-check every surviving option against EVERY `"AND"` clause.
2. **Choose-Two Multi-Select Discipline:** Catch `Choose TWO` in Step 1, separate the two distinct constraint pillars in the stem (one pillar per survivor), cut three wrong options first, and verify both surviving options cover non-overlapping halves of the requirement.
3. **120-Minute Two-Pass Pacing Plan (`85 + 30 + 5 = 120 min`):** Spend up to `85 min` in Pass 1 (`<= 90 s/Q` hard cap; lock your best guess + click *Mark for Review* on 50/50 splits such as at Minute 65), `30 min` in Pass 2 (~2–3 min per flagged item; change only when a concrete mechanism disproves Pass 1), and `5 min` in the Final Audit confirming zero unanswered questions (no negative marking) and exact Choose-Two checkbox counts.
