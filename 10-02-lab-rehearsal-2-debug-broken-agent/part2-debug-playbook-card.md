# Part 2 Unfamiliar-Agent Debugging Playbook (ADK 2.15.1 + GCP)

## 45-Minute Clock Strategy
  00-05 min : REPRODUCE BEFORE EDITING! Run grader/tests, read logs,
              capture all failing signatures before touching 1 line.
  05-18 min : BUG 1 (Eval & Tool Contract) — fix tool return schemas
              & match_type; re-run targeted check immediately.
  18-30 min : BUG 2 (Runaway Loop) — enforce hard in-flight bounds
              (max_llm_calls, max_iterations, App BasePlugin).
  30-40 min : BUG 3 (403 & Deploy Config) — separate IAM vs VPC-SC,
              fix principal:// two-step IAM & Cloud Run flags.
  40-45 min : FULL REGRESSION — re-run full grader, pytest, cleanup.

## Bug-to-Fix Quick Matrix (Verified 2026-11-26)
  Symptom                      | Root Cause -> Surgical Fix
  -----------------------------+---------------------------------------
  100x unit drift / empty {}   | Raw cents str / bare {} -> return
                               | typed amount_usd + status NOT_FOUND.
  Parallel read fails eval     | EXACT match_type -> switch to
                               | ANY_ORDER for independent reads.
  Runaway loop (alert silent)  | max_llm_calls=0 (disabled!),
                               | LoopAgent(max_iterations=None) ->
                               | RunConfig(max_llm_calls=6) raising
                               | LlmCallsLimitExceededError +
                               | LoopAgent(max_iterations=3) +
                               | App(plugins=[BasePlugin]).
  Deprecated plugin warning    | Runner(plugins=...) -> move plugins
                               | into App(name, root_agent, plugins).
  403 IAM vs 403 VPC-SC        | Check vpcServiceControlsUniqueId:
                               | absent -> IAM; present -> perimeter.
  AGENT_IDENTITY secret 403    | Single-step secret_env / missing
                               | principal:// -> create first, bind
                               | roles/secretmanager.secretAccessor
                               | on secret to principal://<id>, patch.
  Silent missing traces        | Missing roles/cloudtrace.agent ->
                               | bind to principal://<id> + otel flag.
  Cloud Run exposed / forgets  | --allow-unauthenticated + memory:// ->
                               | --no-allow-unauthenticated +
                               | --session_service_uri=agentengine://.

## Note on Agent Identity Default Roles (2026-11-26)
  Same-project AGENT_IDENTITY auto-receives agentDefaultAccess and
  agentContextEditor; grant roles/aiplatform.user when required for
  Vertex AI endpoints/extensions or Cloud Run SA, never roles/editor.

## Four Named Part 2 Debugging Traps
  Trap 1 : Rewriting an unfamiliar agent from scratch under a 45-min
           clock instead of surgical root-cause fixes per failing layer.
  Trap 2 : Thinking RunConfig(max_llm_calls=0) or a Cloud Monitoring
           duration alert stops a runaway loop (0 DISABLES the limit;
           alerts fire only AFTER tokens and budget are spent).
  Trap 3 : Binding Agent Identity without the principal:// prefix or
           attaching secret_env in one create step (fails at startup).
  Trap 4 : Stopping after fixing Bug 3 without re-running the FULL
           regression suite (hidden cross-bug regressions fail grading).
