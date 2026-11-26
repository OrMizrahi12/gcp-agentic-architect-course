# Exam Section 4.2 Card: Troubleshoot Drift & Hallucinations (L8.8)

## 1. Cause -> Signal -> Fix Layer -> Verification Gate

| Root Cause         | Cluster & Trace Signal  | Exact Fix Layer       |
|--------------------|-------------------------|-----------------------|
| Tool schema / unit | Tool Output Handling:   | Normalize in tool     |
| drift (cents->USD) | raw cents w/o currency  | adapter + docstring   |
| Missing abstention | Hallucination of        | Structured NOT_FOUND  |
| on empty tool `{}` | Missing Information     | + abstain prompt rule |
| Stale RAG corpus   | Irrelevant Tool Resp /  | Purge old docs +      |
| (2025 vs 2026)     | disputed claim label    | RagMetadata filter    |
| Stale Memory Bank  | Wrong recalled user     | Memory TTL expiry +   |
| facts across turns | preference in prompt    | revision rollback     |
| Unpinned model     | Score drop with zero    | Pin GA version ID     |
| alias drift        | code or data changes    | (e.g. gemini-3.8-fl.) |

Verification Gate (for EVERY fix above):
  1. Re-run clustered failing suite -> 18/18 PASS (hallucination_v2=1.0).
  2. Re-run full existing golden regression set -> 0 regressions.
  3. Scrub PII & promote failing traces into CI golden PR gate.

## 2. Google Cloud Evaluators & APIs (Checked 2026-11-26)

- Loss Clustering : client.evals.generate_loss_clusters(eval_result=res)
                    API region: global ONLY | 2 taxonomies (Task/Tool)
- Hallucination   : RubricMetric.HALLUCINATION -> hallucination_v2
                    Checks atomic claims vs intermediate_events (2 calls)
- Grounding       : RubricMetric.GROUNDING -> grounding_v2 (1 call)
                    Requires `context`; any unsupported claim -> score 0
                    (GROUNDEDNESS deprecated: missing context -> 0!)
- ADK Local Eval  : hallucinations_v1 (Segmenter -> Sentence Validator,
                    evaluate_intermediate_nl_responses=true)
- Runtime Ground. : Discovery Engine CheckGrounding (citation_threshold,
                    enable_claim_level_score=true, low-latency check)
- Model Pinning   : Pin GA model IDs (12-mo lifecycle; 45-day short-term
                    notice); avoid unpinned auto-updated aliases in prod.

## 3. Four Named Exam Section 4.2 Traps

1. Prompt-Patching a Broken Tool Schema Trap:
   Adding "divide big numbers by 100" in the prompt leaves contracts
   fragile and breaks real $120 claims. Fix the tool adapter + docstring.
2. Anecdote-Chasing Trap:
   Hand-debugging one failed chat before calling generate_loss_clusters
   wastes hours on outliers instead of fixing the top systemic cluster.
3. Unverified Single-Fix Trap:
   Shipping a prompt or tool fix without re-running the full existing
   golden regression suite silently breaks previously passing behavior.
4. Blame-the-Model Trap:
   Swapping to a bigger LLM when search_policy_corpus returns a stale
   2025 $30 chunk still yields wrong answers. Fix corpus + metadata.
