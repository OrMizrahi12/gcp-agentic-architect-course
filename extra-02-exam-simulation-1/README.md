# Extra Lesson X.2 — Exam Simulation 1 (60 Questions, Parts 1–4)

Complete learner kit for **Extra Simulation 1** of the *Google Cloud Certified Professional Agentic Architect* certification exam: **60 original scenario questions** across **4 balanced 15-question parts** (`Q01–Q15`, `Q16–Q30`, `Q31–Q45`, `Q46–Q60`), weighted strictly to the official Exam Guide (`Section 1: 8`, `Section 2: 10`, `Section 3: 20`, `Section 4: 13`, `Section 5: 9`, verified `2026-11-26`).

## Files in This Kit

- **`sim1_questions.json`** — Canonical 60-question dataset (`52` Single-Select `A–D` + `8` Choose TWO `A–E`), including deciding constraints, full winning rationales, per-option distractor eliminations, official documentation URLs, and exact course lessons to review.
- **`sim1-answer-key.md`** — Printable master answer key across Parts 1–4 with section weighting tracker, quick-reference table, complete per-option elimination tables, official documentation links, and review lessons.
- **`sim1-course-quiz.csv`** — Structured 60-row RFC-4180 UTF-8 CSV quiz export covering every question, option, answer key, and full option-by-option explanation.
- **`sim1_presenter.py`** — Zero-dependency Python 3 terminal presentation player (`--part 1..4`, `--question Q01..Q60`, `--phase intro|stem|timer|reveal|summary`, `--check-layout`) with live countdown timer and clean `<= 76 x 24` terminal layout.
- **`test_sim1_bank.py`** — Standalone `unittest` suite (`7/7` tests) verifying exact `8/10/20/13/9` section weights, `4 x 15` interleaving, answer-letter balance, schema & URL freshness, pairwise deduplication, CSV & Markdown parity, and `188/188` presenter frame layout checks.

## Running Locally

```bash
# Launch Part 1 (Q01–Q15) interactively in your terminal
python3 -B sim1_presenter.py --part 1

# Jump directly to any question phase (stem, timer, or reveal)
python3 -B sim1_presenter.py --question Q01 --phase stem --no-clear
python3 -B sim1_presenter.py --question Q01 --phase reveal --no-clear

# Verify all 188 terminal frames fit <= 76x24
python3 -B sim1_presenter.py --check-layout

# Run the standalone verification test suite without bytecode caches
python3 -B -m unittest -v test_sim1_bank.py
```

## How to Run Extra Simulation 1

1. **Sit Part 1 (`Q01–Q15`) through Part 4 (`Q46–Q60`)** either in one continuous **120-minute** closed-book sitting or four focused **30-minute** sprints, marking every choice and flagging uncertain guesses with `[F]` on `answer-sheet-60q.md` (from `extra-01-how-the-simulations-work`).
2. **Score & Review Every Miss + `[F]` Flag:** Aim for `12/15` (`80%`) per part and `>= 46/60` overall. Use the linked review lessons (`L2.1–L9.10`) in `sim1-answer-key.md` to close any section below `75%`.
3. **Space Simulation 2 (`X.3`) by 3–5 Days:** Review your weak lessons first so your Simulation 2 score delta reflects genuine gap closure.
