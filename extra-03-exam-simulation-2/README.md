# Extra Lesson X.3 — Exam Simulation 2 (60 Questions, Parts 1–4)

Complete learner kit for **Extra Simulation 2** of the *Google Cloud Certified Professional Agentic Architect* certification exam: **60 original scenario questions** across **4 balanced 15-question parts** (`Q01–Q15`, `Q16–Q30`, `Q31–Q45`, `Q46–Q60`), weighted strictly to the official Exam Guide (`Section 1: 8`, `Section 2: 10`, `Section 3: 20`, `Section 4: 13`, `Section 5: 9`, verified `2026-11-26`), with zero overlap against Extra Simulation 1 (`X.2`) or any course drill.

## Files in This Kit

- **`sim2_questions.json`** — Canonical 60-question dataset (`52` Single-Select `A–D` + `8` Choose TWO `A–E`), including deciding constraints, full winning rationales, per-option distractor eliminations, official documentation URLs, and exact course lessons to review (`L2.1–L9.11`).
- **`sim2-answer-key.md`** — Printable master answer key across Parts 1–4 featuring the **Sim 1 vs Sim 2 Score Comparison & Pre-Exam Readiness Checklist**, section weighting tracker, quick-reference table, complete per-option elimination tables, official documentation links, and review lessons.
- **`sim2-course-quiz.csv`** — Structured 60-row RFC-4180 UTF-8 CSV quiz export covering every question, option, answer key, and full option-by-option explanation.
- **`sim2_presenter.py`** — Zero-dependency Python 3 terminal presentation player (`--part 1..4`, `--question Q01..Q60`, `--phase intro|stem|timer|reveal|summary`, `--check-layout`) with live countdown timer and clean `<= 76 x 24` terminal layout.
- **`test_sim2_bank.py`** — Standalone `unittest` suite (`7/7` tests) verifying exact `8/10/20/13/9` section weights, `4 x 15` interleaving, exact `13/13/13/13` single-select answer-letter balance, schema & URL freshness, internal pairwise deduplication, CSV & Markdown parity, and `188/188` presenter frame layout checks.

## Running Locally

```bash
# Launch Part 1 (Q01–Q15) interactively in your terminal
python3 -B sim2_presenter.py --part 1

# Jump directly to any question phase (stem, timer, or reveal)
python3 -B sim2_presenter.py --question Q01 --phase stem --no-clear
python3 -B sim2_presenter.py --question Q01 --phase reveal --no-clear

# Verify all 188 terminal frames fit <= 76x24
python3 -B sim2_presenter.py --check-layout

# Run the standalone verification test suite without bytecode caches
python3 -B -m unittest -v test_sim2_bank.py
```

## How to Run Extra Simulation 2

1. **Sit Part 1 (`Q01–Q15`) through Part 4 (`Q46–Q60`)** either in one continuous **120-minute** closed-book sitting or four focused **30-minute** sprints, marking every choice and flagging uncertain guesses with `[F]` on `answer-sheet-60q.md` (from `extra-01-how-the-simulations-work`).
2. **Score & Compare Against Extra Simulation 1 (`X.2`):** Aim for `12/15` (`80%`) per part and `>= 46/60` (`>= 75%` in every single Exam Guide section). Fill in the Sim 1 vs Sim 2 delta table in `sim2-answer-key.md` or run `sim_score_tracker.py --step compare`.
3. **Audit Every Miss & `[F]` Flag:** Use the exact linked review lessons (`L2.1–L9.11`) to close any remaining weak section before Exam Day.
