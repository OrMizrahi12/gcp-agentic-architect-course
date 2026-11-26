# Section 4.1 Evaluation Framework & Metric Decision Matrix
# Google Cloud Certified Professional Agentic Architect (Module 7)
# Verified against live official docs & SDKs on 2026-11-26.

============================================================================
QUICK REFERENCE: EVALUATION FRAMEWORK SELECTOR (LINES 11-31)
============================================================================

FRAMEWORK                 BEST FOR                       KEY SIGNALS / FLAGS
----------------------------------------------------------------------------
ADK Eval                  Local inner loop, unit &       .test.json (1 case)
(adk web/eval/pytest)     integration sweeps, fast       .evalset.json (N)
                          deterministic tool checks      EXACT/IN_ORDER/ANY
----------------------------------------------------------------------------
Gen AI Eval Service       Managed cloud batch runs,      GENERAL_QUALITY
(GEAP Evals / client      adaptive & static rubrics,     TOOL_USE_QUALITY
 .evals / EvalTask)       multi-turn, loss clusters      GROUNDING / SAFETY
----------------------------------------------------------------------------
Custom Autorater          Proprietary internal policy    LLMMetric + binary
(LLMMetric / Pairwise     rubrics prebuilt metrics       flip_enabled=True
 + human calibration)     cannot enforce                 Cohen's kappa >=0.6
----------------------------------------------------------------------------
CI Evaluation Gate        Blocking regressions on PRs    --fail-under M=S
(agents-cli eval run      (Stage 2) + nightly sweeps     exit 1 (not 0!)
 + Cloud Build / WIF)     with keyless IAM auth          GitHub OIDC WIF
----------------------------------------------------------------------------
OnlineEvaluator           Live production drift on       10-min async loop
(REST v1beta1 + Cloud     sampled traces + quality       EVENT_ONLY OTel
 Monitoring alerts)       alerts & loop-back to golden   maxEvaluatedSamples
============================================================================

============================================================================
QUICK REFERENCE: METRIC & RAG DIAGNOSTIC MATRIX (LINES 33-55)
============================================================================

NEED                      RIGHT METRIC / TOOL            COMMON TRAP
----------------------------------------------------------------------------
Tool order & args         tool_trajectory_avg_score      Default is EXACT
                          (EXACT / IN_ORDER / ANY_ORDER) 1.0 (fails reorder)
----------------------------------------------------------------------------
Paraphrased answers       final_response_match_v2 /      ROUGE-1 lexical
                          FINAL_RESPONSE_MATCH (judge)   fails paraphrases
----------------------------------------------------------------------------
RAG retrieval quality     Recall@K, Precision@K, MRR,    Never pay LLM judge
(zero-LLM IR)             NDCG@K (Agent Search eval)     for golden ID match
----------------------------------------------------------------------------
RAG groundedness          CheckGrounding (<500ms) /      Correctness alone
vs parametric leak        GROUNDING / hallucinations_v1  hides PARAMETRIC
----------------------------------------------------------------------------
Latency/token spend       tool_call_count_v1,            INFORMATIONAL only:
                          token_usage_v1, duration_v1    NEVER fail a run!
----------------------------------------------------------------------------
Prod quality alerts       aiplatform.googleapis.com/     NO_CONTENT spans;
& monitor IAM             online_evaluator/scores +      aiplatform.user has
                          custom role + .viewer devs     project-wide P4SA!
============================================================================

## Five Named Module 7 Exam Traps (Section 4.1)

1. **Trap 1 — ADK File Scope, Default EXACT & ROUGE-1:**
   `*.test.json` holds one session; `*.evalset.json` holds multi-session
   suites. Without `test_config.json`, ADK defaults to
   `tool_trajectory_avg_score: 1.0` (`EXACT`) and `response_match_score`
   (`0.8` ROUGE-1 lexical overlap), which breaks on parallel reordered reads
   and valid paraphrases. Reference metrics are unsupported with dynamic
   `UserSimulator` (`ConversationScenario`).
2. **Trap 2 — Prebuilt Metrics vs Custom Autorater & Raw Accuracy:**
   Prebuilt metrics (`GENERAL_QUALITY`, `TOOL_USE_QUALITY`, `SAFETY`) cannot
   grade proprietary business rules, and `safety_v3` scores `1 = violated`,
   `0 = safe`. Raw accuracy (`90%`) on imbalanced sets hides `0%` violation
   recall (`kappa = 0.0`). Use `LLMMetric` binary rubrics, `temperature=0`,
   `AutoraterConfig(flip_enabled=True)`, and Cohen's kappa SME calibration.
3. **Trap 3 — RAG 2x2 Localization & Parametric Leak:**
   Grading RAG only with `FINAL_RESPONSE_MATCH` masks `PARAMETRIC_LEAK`
   (lucky answers from pretraining memory with `Recall@K = 0` and zero
   grounding). Prompt tweaks never fix `RETRIEVAL_FIX` misses (`Recall@K`
   low); fix chunking, hybrid search/RRF, embeddings, or reranking instead.
   Separate zero-LLM IR (`Recall@K`, `NDCG@K`) from `CheckGrounding` /
   `GROUNDING` and `FINAL_RESPONSE_MATCH`.
4. **Trap 4 — Ungated CI, Informational Efficiency Metrics & Static Keys:**
   Omitting both `thresholds:` and `--fail-under` in `agents-cli eval run`
   prints `RESULT: NOT GATED` and exits `0` (merging regressions green).
   ADK efficiency metrics (`tool_call_count_v1`, `token_usage_v1`,
   `invocation_duration_v1`, `inference_call_count_v1`) are `INFORMATIONAL`
   and never fail a run (`ValueError` if given a threshold). Use keyless
   GitHub Actions WIF (numeric project number + repo `attribute_condition`),
   never exported static JSON SA keys.
5. **Trap 5 — Silent NO_CONTENT Traces, Unbounded Caps & P4SA Scope:**
   `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY="true"` alone emits spans
   without prompts/responses; ADK requires
   `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT="EVENT_ONLY"` (and
   `OTEL_SEMCONV_STABILITY_OPT_IN="gen_ai_latest_experimental"`). Setting
   `maxEvaluatedSamplesPerRun: 0` is unbounded. Because `OnlineEvaluator`
   uses the project P4SA, `roles/aiplatform.user` allows attaching a monitor
   to ANY agent in the project — restrict creation to Observability Admins
   via a custom role and leave app developers on `roles/aiplatform.viewer`.

---

## Complete 5-Question Section 4.1 Elimination Key (100% Original)

Answer key: **Q1=C · Q2=A · Q3=D · Q4=B · Q5=A** (all four letters A-D)

### Q1 — ADK Evalsets, Trajectory Match & Semantic Grading (Answer: C)
- **Constraint:** Multi-session `.evalset.json` + `ANY_ORDER` +
  `final_response_match_v2`.
- **X A (Trap 1):** `.test.json` is single-session; default `EXACT` (`1.0`)
  fails reordered parallel lookups; ROUGE-1 fails paraphrases.
- **X B:** `IN_ORDER` still rejects swapped parallel calls; lowering ROUGE-1
  to `0.30` passes factually wrong answers sharing words.
- **X D:** Reference metrics (`response_match_score`, trajectory) are
  unsupported with dynamic `UserSimulator` (`ConversationScenario`).
- **OK C:** Multi-session `.evalset.json` + `ANY_ORDER` trajectory +
  `final_response_match_v2` LLM judge (`adk.dev/evaluate/criteria`).

### Q2 — Managed Metrics vs Custom Autorater & Calibration (Answer: A)
- **Constraint:** Custom `LLMMetric` binary rubric + `flip_enabled=True` +
  `temperature=0` + Cohen's kappa SME calibration.
- **X B (Trap 2):** Prebuilt `GENERAL_QUALITY`/`TOOL_USE_QUALITY` cannot
  enforce proprietary refund/SMS rules; `90%` raw accuracy hides `kappa=0`.
- **X C:** Vague 1-5 Likert with same model, high temp, and no flip triggers
  self-preference, verbosity, position bias, and scoring variance.
- **X D:** `SAFETY` checks general harm, and `safety_v3` scores `1=violated`
  and `0=safe` (reversed polarity).
- **OK A:** Custom `LLMMetric` anchored binary rubric + `flip_enabled=True`
  + `temperature=0` + Cohen's kappa SME calibration (`manage-metrics`,
  `configure-judge-model`, `evaluate-judge-model`, `side-by-side-eval`).

### Q3 — RAG 2x2 Failure Localization & Parametric Leak (Answer: D)
- **Constraint:** Separate zero-LLM IR (`Recall@K`/`NDCG@K`) +
  `CheckGrounding`/`GROUNDING` from `FINAL_RESPONSE_MATCH`.
- **X A (Trap 3):** Prompting never fixes `Recall@3=0` retrieval misses, and
  `FINAL_RESPONSE_MATCH` alone masks `PARAMETRIC_LEAK` hallucinations.
- **X B:** `Recall@K` and `NDCG@K` are deterministic zero-LLM IR metrics on
  golden chunk/doc IDs (Agent Search `docRecall`/`docNdcg`).
- **X C:** Flooding `top_k=50` drops `Precision@K` and triggers wrong-chunk
  conflation (`GENERATION_FIX`).
- **OK D:** Gate zero-LLM `Recall@K`/`NDCG@K` + `CheckGrounding`/`GROUNDING`
  to fix retrieval misses and block `PARAMETRIC_LEAK` (`check-grounding`,
  `evaluate-search-quality`, `rubric-metric-details`).

### Q4 — Continuous CI Gating, Efficiency Metrics & WIF (Answer: B)
- **Constraint:** `agents-cli eval run --fail-under` (`exit 1`) +
  `num_runs>=2` + keyless GitHub Actions WIF.
- **X A (Trap 4):** No thresholds prints `RESULT: NOT GATED` (`exit 0`);
  `token_usage_v1` is `INFORMATIONAL` and raises `ValueError` on thresholds.
- **X C:** Exported static JSON SA key with `roles/editor` violates keyless
  WIF; 200 multi-turn cases belong in nightly Stage 3 sweeps.
- **X D:** `agents-cli infra cicd` starter `pr_checks.yaml` runs `pytest`
  only; teams must add explicit eval gating thresholds.
- **OK B:** Gate PRs via `agents-cli eval run --fail-under` (`exit 1`),
  `num_runs>=2`, and keyless WIF (`agents-cli/guide/evaluation`,
  `workload-identity-federation-with-deployment-pipelines`).

### Q5 — Production OnlineEvaluator, OTel EVENT_ONLY & P4SA IAM (Answer: A)
- **Constraint:** OTel `EVENT_ONLY` + bounded sampling + Cloud Monitoring
  `online_evaluator/scores` alert + custom IAM role (least privilege).
- **X B (Trap 5):** Telemetry `true` without `EVENT_ONLY` gets `NO_CONTENT`;
  `roles/aiplatform.user` grants `onlineEvaluators.create` on ALL agents via
  project P4SA.
- **X C:** `maxEvaluatedSamplesPerRun: 0` is unbounded (explodes spend);
  single-window alerts fire on transient blips instead of rolling windows.
- **X D:** `OnlineEvaluator` runs asynchronously on a fixed 10-minute loop;
  sync `adk eval` in the request path blocks live user latency.
- **OK A:** Enable `EVENT_ONLY`, bound sampling/`maxEvaluatedSamplesPerRun`,
  alert on `aiplatform.googleapis.com/online_evaluator/scores`, and restrict
  monitor creation via custom IAM role (`evaluate-online`, `quality-alerts`,
  `roles-permissions/aiplatform`).
