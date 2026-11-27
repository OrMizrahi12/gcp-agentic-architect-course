# Extra Lesson X.1 — How the Simulations Work

Complete learner toolkit for the two **Extra 60-question full exam simulations** (`X.2` Exam Simulation 1 and `X.3` Exam Simulation 2) of the *Google Cloud Certified Professional Agentic Architect* certification exam. Every section count and share aligns with the official Exam Guide (`8 / 10 / 20 / 13 / 9 = 60` questions, verified `2026-11-26`).

## Files in This Kit

- **`answer-sheet-60q.md`** — Printable and terminal-friendly (`<= 76` columns on every line) 60-question answer sheet organized into **4 parts of 15 questions** (`Part A: Q01–Q15`, `Part B: Q16–Q30`, `Part C: Q31–Q45`, `Part D: Q46–Q60`), with `[A] [B] [C] [D]` choices, **Confidence Flag `[F]`**, Result `[✓/✗]`, Exam Section, Lesson to Review, and a 5-section summary scorecard.
- **`sim_score_tracker.py`** — Zero-dependency Python 3 standard-library CLI (`--step overview | demo | plan | compare | all`, `--input <scores.json>`, `--compare-input <sim2.json>`, `--check-layout`) that scores any 60-question attempt across all five weighted Exam Guide sections, flags weak sections (`< 75%`) and `[F]` lucky guesses, builds a prioritized **Section-Weighted Review Plan**, and tracks your Sim 1 → Sim 2 score delta. Every screen fits cleanly within `<= 76 x 24` terminal bounds with zero line wraps.
- **`sample_sim1_scores.json`** & **`sample_sim2_scores.json`** — Sample JSON templates demonstrating a realistic progression (`43/60 = 71.7%` baseline → targeted review of `L4.9`, `L5.4`, `L6.1`, `L9.4`, `L9.8` → `53/60 = 88.3%`, `+16.6%` jump). Copy either file to record your own attempts.
- **`test_sim_kit.py`** — Standard-library `unittest` suite (`11/11` tests) verifying exact `8 + 10 + 20 + 13 + 9 = 60` Exam Guide weighting, `4 x 15` part split, answer-sheet width (`<= 76` cols), score & delta math, weak-section (`< 75%`) prioritization, `<= 76 x 24` CLI rendering, VT100 cursor safety, and custom JSON input handling.

## Running the Tracker and Unit Tests Locally

```bash
# Preview the printable 60-question answer sheet
head -n 22 answer-sheet-60q.md

# View the 60-question simulation protocol & exact Exam Guide weights
python3 sim_score_tracker.py --step overview

# Inspect the sample Sim 1 baseline scorecard (43/60 = 71.7%) and weak sections
python3 sim_score_tracker.py --step demo

# Generate the Section-Weighted Review Plan & 3-5 day spacing rule
python3 sim_score_tracker.py --step plan

# Compare Sim 1 vs. Sim 2 progression (71.7% -> 88.3%, +16.6% jump)
python3 sim_score_tracker.py --step compare

# Score your own JSON file (copy sample_sim1_scores.json and fill in your counts)
python3 sim_score_tracker.py --step plan --input my_sim1_scores.json

# Run all 11/11 unit tests without writing bytecode caches
python3 -B -m unittest -v test_sim_kit.py
```

## Two Ways to Sit Each Simulation

1. **Quiz-First Mode:** Take the matching 60-question course-page quiz under a strict **120-minute** closed-book timer, flag every guess, submit for immediate scoring, and watch the video explanations for every missed or flagged item.
2. **Video-Sheet Mode:** Print `answer-sheet-60q.md`, play Parts A–D (as one 2-hour sitting or four focused 30-minute sprints), pause during the question timer whenever you want full exam pacing, mark `[A-D]` plus `[F]` on any guess, score live, and build your review plan with `sim_score_tracker.py`.

## Spacing Rule Between Simulation 1 (`X.2`) and Simulation 2 (`X.3`)

Never sit Simulation 2 the same afternoon as Simulation 1. Close every Priority 1–3 gap (`< 75%` sections plus `[F]` flagged guesses), let the concepts settle for **3–5 days**, and then sit Simulation 2 (`X.3`) so your score delta measures genuine gap closure rather than fatigue.
