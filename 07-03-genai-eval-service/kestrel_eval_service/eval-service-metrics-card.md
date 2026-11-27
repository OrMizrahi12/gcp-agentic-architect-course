# Exam Section 4.1 Card — Gen AI Evaluation Service / Agent Platform Evals

Checked live: 2026-11-26 | SDK: google-cloud-aiplatform[evaluation] 2.10.0
Rename map: Gen AI evaluation service on Vertex AI
         -> Gemini Enterprise Agent Platform Evals (pricing: Gen AI Evals)

## 1. The Three Metric Families (Exam Core Taxonomy)

| Family            | How It Grades           | Variance | Cost / Best Use |
|-------------------|-------------------------|----------|-----------------|
| Adaptive rubrics  | Per-prompt binary P/F   | Low      | 6-7 LLM calls;  |
| (Recommended)     | checklist + reasoning   |          | prompt nuance   |
| Static rubrics    | Fixed criteria / 1-5 or | Low      | 1-31 LLM calls; |
| (Pointwise/Fixed) | P/F across every row    |          | release trends  |
| Computation-based | Deterministic code or   | Zero     | $0 local / tiny |
| (Code / ROUGE)    | n-gram / trajectory     |          | Automatic SKU   |

Reuse adaptive rubrics across releases: client.evals.generate_rubrics()
Compare two candidates: client.evals.evaluate(dataset=[ds_a, ds_b], ...)

## 2. Managed Agent & Multi-Turn Metrics + Required Trace Fields

Single-turn agent metrics (need prompt, response, intermediate_events,
and agent_info with developer_instruction + tool_declarations):
- FINAL_RESPONSE_QUALITY (Adaptive, 1 Pro + 5 Flash)
- TOOL_USE_QUALITY       (Adaptive, 1 Pro + 5 Flash)
- HALLUCINATION          (Static, 2 Flash; atomic claims vs tool outputs)
- SAFETY                 (Static; safety_v3: 1=VIOLATED, 0=SAFE!)
- FINAL_RESPONSE_MATCH   (Static, binary 1/0 vs reference)

Multi-turn agent metrics (need structured agent_data with turns/events):
- MULTI_TURN_TASK_SUCCESS       (Adaptive, 3-step Intent->Rubric->Check)
- MULTI_TURN_TOOL_USE_QUALITY   (Adaptive, args + schema across turns)
- MULTI_TURN_TRAJECTORY_QUALITY (Adaptive, causal path + efficiency)
- MULTI_TURN_GENERAL_QUALITY    (Adaptive, dialogue quality)

Computation-based & legacy EvalTask trajectory metrics:
- exact_match, rouge_1, rouge_l, bleu
- trajectory_exact_match, trajectory_in_order_match,
  trajectory_any_order_match, trajectory_precision, trajectory_recall
- Local: Metric(custom_function=fn)  | Remote: CodeExecutionMetric(code)

## 3. Sync vs Async & Framework Choice (Section 4.1)

| Need                                  | Right Tool / Method             |
|---------------------------------------|---------------------------------|
| Fast local ADK dev loop / pytest      | adk web / adk eval (L7.2)       |
| Interactive notebook rapid eval       | client.evals.evaluate() (sync)  |
| Large batch / console traces / alerts | create_evaluation_run(dest=gs)  |
| Proprietary rubric + judge validation | Custom autorater LLMMetric(L7.4)|

Pricing (2026-11-26): Judge-based metrics bill autorater model tokens.
Automatic Metric SKU: $0.00003/1k input chars, $0.00009/1k output chars.
Local custom_function: $0.00 cloud compute; idle cost: $0.00/hr.

## 4. Four Named Section 4.1 Exam Traps

1. Missing Trace Context Trap: Calling TOOL_USE_QUALITY or HALLUCINATION
   without intermediate_events + agent_info blinds the judge to tools.
2. Adaptive-Only Comparability Trap: Unpinned adaptive rubrics change per
   run; freeze them with generate_rubrics() or pair with static rubrics.
3. ROUGE Substitution Trap: Computation metrics cost pennies with zero
   variance, yet fail valid paraphrases -- pair them with rubrics.
4. ADK vs Managed Cloud + Version Polarity Trap: Use ADK locally and Agent
   Platform Evals for managed rubrics/batch runs; watch safety_v3 polarity
   (1=violated, 0=safe) and GROUNDING needing a context column.
