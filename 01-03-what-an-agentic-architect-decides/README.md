# Lesson 1.3 — What an Agentic Architect Decides

This folder contains the local walkthrough and reference card for **Module 1, Lesson 3: What an agentic architect decides**.

## Files included

- `dispatch_demo.py` — Offline simulation of Kestrel Couriers' **Dispatch** multi-agent support desk (Python 3.12 standard library only; zero API keys, zero network calls).
- `five-parts-and-five-tradeoffs-card.md` — Quick-reference card mapping the 5 core agent parts to Google Cloud's 5 exam pillars and constraint-driven elimination patterns.

## Run Dispatch locally

Requirements: Python 3.10 or newer (no third-party packages required).

```bash
python3 dispatch_demo.py
```

### What to inspect in the output

1. **Session & Memory header** — `sess-8812` (active per-turn session state) alongside `cust-4082` (`Maya Chen`, durable customer profile with SMS preference and prior late-parcel note).
2. **`[1/5 ORCHESTRATION]`** — `dispatch_coordinator` splits the request into `['tracking', 'refund']` using `gemini-3.5-flash-lite` (`110ms`, `$0.0001`).
3. **`[2/5 TRACKING]`** — `tracking_agent` calls `lookup_parcel('KST-9042')` (`38h` delay at Denver) on `gemini-3.5-flash-lite` (`140ms`, `$0.0001`).
4. **`[3/5 REFUND]`** — `refund_agent` calls `check_refund_eligibility('ORD-7741')` on `gemini-4-carbon (HIGH)` (`640ms`, `$0.0028`). Even though the order qualifies for a delay refund, `$68.00 > $50.00` triggers the deterministic guardrail in code: `auto_approve=False -> ROUTE_TO_HUMAN_APPROVAL`.
5. **`[4/5 MEMORY]` & `[5/5 FINAL REPLY]`** — Session state saves, and the combined reply finishes in `890ms` across `1,420` tokens at an estimated cost of `$0.0030` (over 93% of spend comes from the single reasoning-tier call).

### Try experimenting

- Change `AUTO_REFUND_CAP = 50.00` in `dispatch_demo.py` to `75.00` and re-run to see `AUTO_REFUND` trigger cleanly.
- Compare the cost if `router` and `tracking` also ran on `gemini-4-carbon` (`3 × $0.0028 = $0.0084`, nearly triple the `$0.0030` mixed-tier ticket).

## Official references

- [Google Cloud Professional Agentic Architect Certification](https://cloud.google.com/learn/certification/agentic-architect)
- [Official Professional Agentic Architect Exam Guide (PDF)](https://services.google.com/fh/files/misc/professional_agentic_architect_exam_guide_english.pdf)
- [Google Cloud Blog: Don't just prompt AI — architect it (Nov 12, 2026)](https://cloud.google.com/blog/topics/training-certifications/google-cloud-agentic-architect-certification-dont-just-prompt-ai-design-it)
- [Cloud Architecture Center: Choose agentic AI architecture components](https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components)
