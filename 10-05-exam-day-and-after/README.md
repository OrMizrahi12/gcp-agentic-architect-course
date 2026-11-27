# Lesson 10.5 — Exam Day and After

Complete exam-day logistics and post-exam companion kit for the *Google Cloud Certified Professional Agentic Architect* (PAA) two-part certification. Every fee, ID rule, OnVUE vs. Test Center requirement, reschedule threshold, result turnaround, retake cooldown, Part 2 lab deadline, and renewal rule is verified against official Google Cloud Certification and Pearson OnVUE policies (`2026-11-26`).

## Files in This Kit

- **`exam_day_checklist.py`** — Zero-dependency Python 3 standard-library CLI (`--step timeline | checklist | part2 | recert | all`, `--check-layout`) walking all four stages from T-7 pre-flight through Part 1, Part 2 hands-on labs, Credly digital badge setup, and 1-year active renewal. Every screen fits strictly within `<= 76 x 24` terminal bounds with zero line wraps.
- **`exam-day-checklist-card.md`** — Printable and terminal-friendly (`<= 76` columns on every line) one-page checklist covering T-7 pre-flight, Exam Day conduct & NDA, Part 1 results & retake timers, the strict 2-month Part 2 lab window, and active credential maintenance.
- **`test_exam_day_kit.py`** — Standard-library `unittest` suite (`6/6` tests) verifying syntax compilation, `<= 76 x 24` CLI rendering across all 5 steps, `<= 76`-column card width, exact verified policy parity across artifacts, and VT100 cursor hide/restore safety.

## Running the Companion CLI and Unit Tests Locally

```bash
# View the complete 4-stage Exam Day to Certified timeline
python3 exam_day_checklist.py --step timeline

# Walk individual stages: T-7 pre-flight & modality, Part 1/Part 2 rules, or renewal
python3 exam_day_checklist.py --step checklist
python3 exam_day_checklist.py --step part2
python3 exam_day_checklist.py --step recert

# View the compact all-in-one dashboard
python3 exam_day_checklist.py --step all

# Verify all 5 screens fit <= 76x24 and run the 6/6 unit test suite
python3 exam_day_checklist.py --check-layout
python3 -B -m unittest -v test_exam_day_kit.py
```

## Four-Stage Certification Roadmap

1. **Stage 1 — T-7 to T-0 Pre-Flight & Modality (`$200 + tax`, no prerequisites):** Sign in to CM Connect via Google Skills SSO, confirm your Romanized legal name matches your valid government photo ID exactly, complete any reschedule/cancel changes `>= 24 hours` ahead, run the **Extra** full 60-question exam simulations under strict 2-hour timing, and complete the `>= 24-hour` OnVUE system test if taking the exam online (or arrive `>= 15 minutes` early with 2 IDs at a Pearson Test Center).
2. **Stage 2 — Part 1 Proctored Exam & Result Reading (`2 hours`, `50–60` questions):** Expect `+15 minutes` for administrative check-in before the 2-hour timer begins, zero breaks (medical accommodations require `2–4 weeks` advance request before scheduling), and strict NDA compliance. Provisional Pass/Fail flashes on submit (never photograph on camera), CM Connect ingests within `24 hours`, and official verified Pass/Fail arrives in `7–10 business days` with no numeric score published. On a retry, use Exam History section diagnostics and follow the `14 / 60 / 365-day` cooldowns (max `4` attempts in `2 years`).
3. **Stage 3 — Part 2 Hands-On Labs (`2-Month` Window):** Launch exclusively through **CM Connect -> Schedule / Launch -> Professional Agentic Architect Lab Requirement** into Google Skills using the **exact same CM Connect credentials**. Finish both distinct scenario labs inside the strict `2-month` Lab Eligibility window (letting it expire voids lab access and forces retaking **both** Part 1 and Part 2).
4. **Stage 4 — Credly Badge & `1-Year` Active Renewal:** Claim your Open Badge (OBI) credential via Credly and CM Connect, keep personal primary, recovery, and optional work affiliation emails current, enable Google Skills <-> CM Connect data sharing under **Certifications** for the `1-year` PAA continuous education path (shorter than the `2-year` validity / `60-day` pre-expiry exam window / `30-day` post-inactive grace / `50%` discount code on other Google Cloud Professional certifications), and never retake an active exam early before your renewal window opens.
