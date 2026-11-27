# Lab Rehearsal 2 Brief: Debug a Broken Agent (45-Minute Clock)

- **Scenario:** Kestrel Couriers — Customs Escalation Agent (`ADK 2.15.1`)
- **Role:** On-call Agentic Architect inheriting an unfamiliar codebase
- **Time Limit:** `45 minutes` · **Target Score:** `100/100 PASS`
- **Cloud Spend:** `$0.00/hr` (fully reproducible local rehearsal)

## Situation
Another engineer built `kestrel_customs_escalation` and went offline.
Before release, three live failures are blocking sign-off:

1. **Symptom 1 — CI Eval Gate Failing (`0/4`):**
   `evals/customs.evalset.json` fails every case. Duties are misread
   by 100x (`"4500"` cents read as `$4,500`), unknown parcel IDs return
   bare `{}` and trigger fabricated holds, and valid parallel lookups
   fail strict `EXACT` trajectory checks.
2. **Symptom 2 — Runaway Reasoning Loop (12+ LLM Calls):**
   When the customs broker API returns `PENDING_BROKER_SYNC`, the agent
   loops 12+ times while a 60-second Cloud Monitoring duration alert
   stays silent. `agent.py` sets `RunConfig(max_llm_calls=0)`, leaves
   `LoopAgent(max_iterations=None)`, and wires deprecated
   `Runner(plugins=...)` with no circuit breaker.
3. **Symptom 3 — `403 PERMISSION_DENIED` & Silent Missing Traces:**
   Post-deploy logs (`incident_logs.json`) show `403` on Secret Manager
   and Vertex AI (with **no** `vpcServiceControlsUniqueIdentifier`),
   silent dropped Cloud Trace spans, missing `principal://` on
   `spec.effectiveIdentity`, single-step `secret_env`, and an exposed
   Cloud Run deploy (`--allow-unauthenticated`, `memory://` sessions).

## Your 45-Minute Debug Protocol
| Window    | Phase                         | Target Grader Check |
|-----------|-------------------------------|---------------------|
| 00-05 min | Reproduce & capture 3 errors  | `--step triage`     |
| 05-18 min | Fix Bug 1: eval & tools       | `--step bug1` (35)  |
| 18-30 min | Fix Bug 2: loop bounds/plugin | `--step bug2` (35)  |
| 30-40 min | Fix Bug 3: IAM & runtime cfg  | `--step bug3` (30)  |
| 40-45 min | Full regression & grader pass | `--step all` (100)  |

## Commands
```bash
python3 grade_lab2.py --target broken --step triage
python3 grade_lab2.py --target broken --step all
python3 grade_lab2.py --target fixed  --step all
```
