# Custom Autoraters Playbook — Exam Section 4.1 (Kestrel Couriers)

## 1. When to Write a Custom Autorater (Decision Rule)
- Built-in / Adaptive Rubrics (FINAL_RESPONSE_QUALITY, SAFETY, HALLUCIN.):
  General quality, groundedness, safety, multi-turn task success.
- Custom Code Metric (CodeExecutionMetric / ADK custom_metrics):
  Deterministic regex, JSON schema, exact numeric or field rules.
- Custom LLM Autorater (LLMMetric / PointwiseMetric / PairwiseMetric):
  Proprietary domain policy requiring judgment + rule adherence
  (e.g., Kestrel $50 auto-refund cap + tracking/code + SMS-only rule).

## 2. Anatomy of a Low-Variance Custom Rubric
1. Clear Criteria     : Atomic policy rules (no bundled mush).
2. Narrow Scale       : Binary Pass/Fail (0/1) or anchored 1-3 / 1-5.
3. Reasoning FIRST    : Extract "evidence" BEFORE emitting "verdict"/score!
4. Boundary Few-Shots : 5-10 anchors incl. near-misses ($50.00 vs $50.01)
                        and length-neutral terse-PASS / verbose-FAIL cases.
5. Structured Output  : Strict JSON response_schema + parse function.

## 3. Four Judge Biases & Variance Controls
+-------------------+----------------------------+-------------------------+
| Failure Mode      | Symptom                    | Required Control        |
+-------------------+----------------------------+-------------------------+
| Position Bias     | Pairwise favors Slot A     | flip_enabled=True       |
| (Pairwise A/B)    | regardless of quality      | (inconsistent = TIE)    |
+-------------------+----------------------------+-------------------------+
| Verbosity Bias    | Rewards long, polite fluff | Binary checklist +      |
|                   | over concise accuracy      | length-neutral anchors  |
+-------------------+----------------------------+-------------------------+
| Self-Preference   | Model family over-rates    | Stronger or cross-      |
| Bias              | its own outputs            | family judge model      |
+-------------------+----------------------------+-------------------------+
| Scoring Variance  | Single-shot scores jitter  | temp=0, narrow scale,   |
| (Stochastic Drift)| between identical runs     | sampling_count (3-6),   |
|                   |                            | pinned judge version    |
+-------------------+----------------------------+-------------------------+

## 4. Meta-Evaluation: Validating Against Human SME Ratings
- Calibration Set  : 20-50 realistic SME-labeled cases (never skip!).
- SDK Helper       : evaluate_autorater() -> balanced accuracy, F1,
                     confusion_matrix ({metric}/human_rating).
- AutoSxS Alignment: Cohen's kappa (chance-adjusted agreement):
  <=0.0 Chance | 0.2-0.4 Fair | 0.4-0.6 Mod | 0.6-0.8 Subst | >=0.8 NearPerf
- Production Gate  : Target kappa >= 0.70-0.80 + high Violation Recall!
- Ordinal Scales   : Add Spearman's rho for ranked 1-5 score correlation.

## 5. Four Named Section 4.1 Exam Traps
1. Raw Accuracy Mirage     : 90% PASS set + all-PASS judge = 90% acc,
                             yet Cohen's kappa = 0.00 & 0% violation recall!
2. Unflipped Pairwise A/B  : Comparing candidates without flip_enabled=True
                             turns position bias into fake model wins.
3. Self-Grading Chamber    : Grading a flash-lite agent with the exact same
                             model inflates scores via self-preference.
4. Score-Before-Reasoning  : Emitting score before CoT locks knee-jerk
                             ratings; always extract evidence FIRST!
