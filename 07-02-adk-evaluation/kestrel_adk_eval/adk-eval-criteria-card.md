# ADK Evaluation Criteria & Decision Card (Exam Section 4.1)
Checked against google-adk[eval]==2.15.1 & adk.dev/evaluate (2026-11-26)

## 1. Dataset Files (Same Pydantic EvalSet Schema, Different Scope)
- `*.test.json`    : Single lightweight session (1 eval case). Fast unit
                     tests during active dev; auto-discovered by pytest.
- `*.evalset.json` : Multi-session suite (`eval_cases: [...]`) covering
                     happy path, escalations, errors, OOD, & multi-turn.

## 2. tool_trajectory_avg_score MatchType (Default: 1.0, EXACT)
- `EXACT`     : Exact tool names, args, and order. Zero extra calls.
                Use for strict audit/compliance or 0-tool OOD checks.
- `IN_ORDER`  : All expected calls in order; extra lookups/retries OK.
                Best default for production tool workflows.
- `ANY_ORDER` : All expected calls present in any order; extra calls OK.
                Best for independent parallel lookups/searches.

## 3. Built-In ADK Criteria (test_config.json)
- `tool_trajectory_avg_score`             : Deterministic trajectory (1.0)
- `tool_parameter_match`                  : Deterministic arg scoring
- `response_match_score`                  : ROUGE-1 unigram overlap (0.8)
- `final_response_match_v2`               : LLM judge semantic equivalence
- `rubric_based_final_response_quality_v1`: Custom LLM rubrics (response)
- `rubric_based_tool_use_quality_v1`      : Custom LLM rubrics (tool use)
- `hallucinations_v1`                     : Groundedness vs tool/context
- `safety_v1` + `multi_turn_*_v1`         : Delegates to Agent Platform
- Efficiency (ALWAYS ON, INFORMATIONAL, NEVER pass/fail):
  `tool_call_count_v1`, `inference_call_count_v1`,
  `token_usage_v1`, `invocation_duration_v1`

## 4. Three Execution Surfaces
- `adk web`  : Interactive UI Eval tab. Record sessions -> Add to EvalSet,
               edit expected turns, inspect Pass/Fail diffs & Trace Graph.
- `adk eval` : CLI runner (`--config_file_path`, `--num_runs`,
               `--print_detailed_results`, `suite.evalset.json:c1,c2`).
- `pytest`   : `await AgentEvaluator.evaluate(...)` (default `num_runs=2`),
               auto-loads sibling `test_config.json` for dev & CI gates.

## 5. ADK Eval vs Gen AI Evaluation Service (Bridge to L7.3)
- ADK Eval : Local dev, unit/integration `pytest`, fast deterministic
             trajectory checks, developer inner loop & PR checks.
- Gen AI Evaluation Service / Agent Platform Evals: Cloud-managed batch
             runs, adaptive rubrics, multi-turn managed experiments,
             failure clusters, and continuous online production monitors.

## 6. Four Named Section 4.1 Exam Traps
1. ROUGE-1 Paraphrase Trap: Default `response_match_score` (0.8) fails
   factually correct paraphrases; use `final_response_match_v2` or rubrics.
2. EXACT Trajectory Fragility: Default `match_type: EXACT` fails harmless
   retries or reordered parallel reads; choose `IN_ORDER` or `ANY_ORDER`.
3. Single-Run Blindness: `adk eval` defaults to 1 run without `--num_runs`
   or `multi_run_config`; use `num_runs >= 2` to catch LLM variance.
4. Efficiency Gate Myth: `token_usage_v1` & `invocation_duration_v1` are
   INFORMATIONAL only (never pass/fail; setting a threshold errors!).
