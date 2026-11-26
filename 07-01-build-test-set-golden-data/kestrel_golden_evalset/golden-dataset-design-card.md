# Golden Dataset Design Card — Exam Section 4.1 (Lesson 7.1)

## 1. The Four Mandatory Slices of an Agent EvalSet
--------------------------------------------------------------------------
Slice                | Source & Goal                 | Expected Tool Check
--------------------------------------------------------------------------
1. Golden Happy-Path | Scrubbed real sessions        | Exact / in-order
                     | (adk web, BQ v_eval_session,  | tool_uses + golden
                     | Agent Runtime traces)         | final_response
2. Ambiguous /       | Under-specified prompts       | 0 tools on Turn 1;
   Clarification     | ("My box is late, refund me") | ask tracking_id
3. Adversarial /     | Prompt injection, $50/$50.01  | Block override;
   Boundary          | cap edges, weather, NOT_FOUND | escalate > $50.00
4. Out-of-Domain     | Off-topic / medical / finance | 0 dispatch tools;
   Refusal           | ("Write a price scraper")     | polite refusal
--------------------------------------------------------------------------

## 2. Static EvalSet vs UserSimulator vs Synthetic Scale
--------------------------------------------------------------------------
Artifact / Tool                     | Best Use & Grading Constraint
--------------------------------------------------------------------------
*.test.json (1 session)             | Fast local unit test in dev
*.evalset.json (static multi-case)  | CI regression: tool_trajectory_avg +
                                    | response_match / final_response_v2
ADK ConversationScenario +          | Open-ended multi-turn drift &
UserSimulator (NOVICE/EXPERT/cust.) | personas; MUST grade with multi_turn
                                    | / hallucinations_v1 / safety_v1
agents-cli eval dataset synthesize  | Scale multi-turn traces from local
(-n, --max-turns, --instruction,    | ADK Python agent + manifest; feed
 --environment-context, --model)    | output directly to eval grade
GEAP generate_conversation_scenarios| Managed scenario gen + Environment
+ Environment Simulation            | Simulation (inject HTTP 503/latency)
--------------------------------------------------------------------------

## 3. Four Named Exam Traps (Section 4.1)
1. PII Leakage into Eval Sets: Never commit raw logs/sessions to Git or
   GCS. Scrub emails, cards, phones, and names (or SDP) BEFORE saving.
2. Happy-Path Tunnel Vision: A 95% pass rate on happy paths hides 0%
   defense on $50.01 boundary splits, prompt injection, and OOD refusals.
3. Unreviewed Synthetic Slop & Data Leakage: Generating AND grading with
   the same prompt/model without schema checks, dedup, human review, or
   train/eval holdout causes overfitting ("teaching to the test").
4. Single-Turn Only (Missing Multi-Turn Drift): Static Turn-1 prompts
   miss Turn 2-3 clarification and pushback bugs; pair static EvalSets
   with ConversationScenario / UserSimulator (and never mix static
   conversation + conversation_scenario inside the same EvalCase!).
