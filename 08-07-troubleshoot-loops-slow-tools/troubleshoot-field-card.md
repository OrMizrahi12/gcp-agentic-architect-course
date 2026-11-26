# Exam Section 4.2 Field Card: Loops, Slow Tools & Cloud Failures

## 1. ADK 2.15.1 Hard Execution Bounds (Stop Loops In-Flight)

- RunConfig(max_llm_calls=6): default is 500 (<=0 disables limit!).
  Exceeding it raises LlmCallsLimitExceededError in-flight.
- LoopAgent(max_iterations=3): default is None (infinite without
  escalate=True). Deprecated in 2.15.1 -> Workflow, still on exam.
- App(plugins=[BasePlugin]): register plugins on App (Runner(plugins=...)
  is deprecated). Cap identical tool calls; refuse duplicate writes.
- Per-tool timeout: asyncio.wait_for(..., timeout=1.5) + truncated
  exponential backoff with jitter for idempotent read tools ONLY.
- ToolThreadPoolConfig(max_workers=4): offload blocking sync tools.

## 2. Slow-Tool Trace Triage (Cloud Trace / GenAI Semconv)

- Inspect invoke_agent -> split generate_content vs execute_tool spans.
- If execute_tool dominates wall time (e.g., 3.9s / 81%), parallelize
  with asyncio.gather + explicit per-tool timeout (4.8s -> 1.1s).
- Streaming :streamQuery: HTTP 200 OK headers lock in early -> parse
  terminal JSON chunks for camelCase errorCode / errorMessage!

## 3. Six Google Cloud Error Signatures -> Root Cause & Fix

[1] Cloud Run PORT=8080 / REASONING_ENGINE_CONTAINER_FAILED_TO_START
    Cause: Bound 127.0.0.1, missing dep, or slow set_up() startup.
    Fix  : Bind 0.0.0.0:$PORT, read Cloud Build & reasoning_engine_build.

[2] 403 PERMISSION_DENIED (IAM / Agent Identity / P4SA)
    Cause: Missing roles/aiplatform.user, roles/run.invoker, actAs, or
           secret_env attached on AGENT_IDENTITY initial create.
    Fix  : Grant on SA or principal://<id>; create -> grant -> PATCH.

[3] 403 PERMISSION_DENIED + vpcServiceControlsUniqueIdentifier
    Cause: VPC Service Controls perimeter dropped ingress/egress.
    Fix  : Query policy audit logs by vpcServiceControlsUniqueId; add
           VPC-SC Ingress/Egress rule (IAM grants do NOT fix VPC-SC!).

[4] 429 RESOURCE_EXHAUSTED (Standard PayGo / DSQ vs Fixed QPM)
    Cause: Shared-pool contention / spikes, regional capacity, or QPM.
    Fix  : Use global endpoint + jitter backoff + smoothing (no QIR for
           Standard PayGo/DSQ); PT for SLA; QIR only for fixed QPM.

[5] 400 FAILED_PRECONDITION (CMEK / Region / Immutable Fields)
    Cause: CMEK on global/multi-region, or PATCH on immutable fields
           (encryption_spec, psc_interface_config, identity_type).
    Fix  : Match single-region KMS key; deploy new resource to change.

[6] 504 Gateway Timeout (60m Cap) & OOM Exit 137 (SIGKILL)
    Cause: Slow tool / dead socket / >60m batch; high conc or /tmp RAM.
    Fix  : Per-tool timeout; Cloud Run Jobs (168h) / run_query_job (7d);
           raise --memory or lower --concurrency for exit 137.

## 4. Four Named Exam Section 4.2 Traps

1. Duration alert != loop breaker: Cloud Monitoring alerts fire AFTER
   tokens & budget are burned; hard in-flight limits stop loops live.
2. Blindly retrying non-idempotent write tools on 504/429 duplicates
   credits or charges; require idempotency keys or human verification.
3. Treating VPC-SC 403 as missing IAM: IAM Troubleshooter skips VPC-SC.
4. Retrying PORT=8080 deploys unchanged: inspect build/stdout logs first.
