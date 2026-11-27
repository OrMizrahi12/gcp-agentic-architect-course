# Part 1 Exam Strategy Card: Scenario Method & 120-Minute Pacing

Lesson L10.3 · Google Cloud Certified Professional Agentic Architect
Verified 2026-11-26 (Part 1: 120 min · 50-60 Qs · 0 Guessing Penalty)

---

## 1. The 4-Step Elimination Method

| Step | Action | What It Prevents |
|---|---|---|
| 1 | Read the final ask first | Missing "Choose TWO" or main goal |
| 2 | Extract Deciding Constraints | Chasing story fluff over hard caps |
| 3 | Eliminate 3 by mechanism | Guessing by familiarity or buzzwords |
| 4 | Re-check EVERY "AND" clause | Falling for Half-Right Clause Traps |

## 2. The 5 Distractor Archetypes

| Archetype | Instant Detection Signal | Example Mechanism |
|---|---|---|
| Over-Engineered | Works, breaks min ops/cost | 24/7 GKE pods vs min=0 |
| Wrong Layer | Real GCP tool, wrong job | Cloud Armor / alert != fix |
| Hard-Limit | Breaks documented ceiling | WB depth-1, eu CMEK, 1-ID PAB |
| Half-Right Trap | Nails part 1, fails AND | Registry only; GE skips ADK |
| Deprecated Bait | Retired flag or pattern | HTTP+SSE, Runner(plugins) |

---

## 3. The 120-Minute Two-Pass Pacing Plan (85 + 30 + 5 = 120 min)

| Phase | Budget | Clock | Execution Rule |
|---|---|---|---|
| Pass 1: Triage | 85 min | 0-85 | <=90s/Q cap; guess + Mark for Review |
| Pass 2: Deep Elim | 30 min | 85-115 | ~2-3m/flag; switch only w/ proof |
| Final Audit | 5 min | 115-120 | 0 blanks (no penalty) + check 2s |

- Minute-65 50/50 Split Rule: Never spend 4+ minutes on one brutal item.
  Lock your best guess at 90 seconds, click Mark for Review, and protect
  your clock for clean points later in Pass 1.
- Total Score Rule: Passing depends on total correct answers across the
  entire exam (no per-section pass floor, no negative marking).

## 4. Official Section Weights & Multi-Select ("Choose TWO") Rules

| Section | Weight | Approx. Qs | Primary Focus |
|---|---|---|---|
| 1. Low-code tools | ~13% | 7-8 Qs | Workflow Builder, CX Studio, Search |
| 2. Coding agents | ~17% | 9-10 Qs | Antigravity, Claude Code, Sandboxes |
| 3. Custom agents | ~33% | 17-20 Qs | ADK, RAG, Agent ID, MCP, A2A, Graph |
| 4. Eval & deploy | ~22% | 11-13 Qs | Evals, Runtime, OTel, Loops, Cost |
| 5. Secure & govern | ~15% | 8-9 Qs | OAuth, PAB, Gateway, Model Armor |

Multi-Select Rules ("Choose TWO"):
1. Spot "Choose TWO" in Step 1 before reading options.
2. Map the 2 distinct constraint pillars in the stem (one per survivor).
3. Eliminate 3 wrong options by mechanism first; never pick two options
   that solve the same half of the problem while ignoring the second half.
4. During the Final 5-Min Audit, verify every checkbox count matches.

---

## 5. Worked Cross-Section Scenarios Summary (L10.3)

- Q1 [C] (Sec 1+3+4, Single-Select): Solstice Retail -> ADK on Agent
  Runtime in single-region europe-west4 (CMEK, min_instances=0).
  Cuts: A [HARD-LIMIT: WB employee-only & depth-1], B [OVER-ENGINEERED:
  24/7 GKE pods], D [HALF-RIGHT: CMEK prohibited on eu multi-region].
- Q2 [B] (Sec 3+5, Single-Select): Cobalt Bio -> Link Agent Registry to
  Agent-to-Anywhere Gateway + inline Model Armor in DRY_RUN / INSPECT_ONLY.
  Cuts: A [LOOK-ALIKE: Cloud Armor/SWP], C [HALF-RIGHT: Registry catalog
  only & GE Model Armor skips custom ADK], D [DEPRECATED: HTTP+SSE +
  Runner(plugins) + code edits].
- Q3 [A+D] (Sec 4+5, Choose TWO): Atlas Energy -> (A) RunConfig
  max_llm_calls + App(plugins) + --otel_to_cloud AND (D) Agent Identity +
  Org PAB bound to the project agent principal set.
  Cuts: B [LOOK-ALIKE+DEPRECATED: duration alert & --trace_to_cloud],
  C [HARD-LIMIT: PAB rejects single-agent SPIFFE URIs], E [HALF-RIGHT+
  ANTI-PATTERN: shared SA loses audit & 1-project Deny misses others].
