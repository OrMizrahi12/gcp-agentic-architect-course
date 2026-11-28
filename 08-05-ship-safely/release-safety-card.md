# Section 4.2 Safe Release Card: Staging, Approvals, Revisions & Rollback

## 1. Release Controls by Platform (Verified 2026-11-26)
| Control      | Cloud Deploy       | Cloud Run Native | Agent Runtime     |
|--------------|--------------------|------------------|-------------------|
| Artifact pin | --images=...@sha256| @sha256: digest  | Immutable rev     |
| Dark test    | Staging verify:true| --no-traffic/tag | :query on rev     |
| Approval gate| Target requireAppr | External CI/CD   | agents-cli CI/CD  |
| Canary split | percentages:[10,50]| --to-revisions   | trafficSplitManual|
| Fast rollback| targets rollback   | --to-revisions   | PATCH manual 100% |
| Price / cap  | 1st multi FREE,$5+ | Included w/ Run  | Preview; 950/agnt |

## 2. Cloud Deploy IAM Separation of Duties (2026-11-19 UTC)
| Role                        | Release/Prom | Advance/Rollb | Approve |
|-----------------------------|--------------|---------------|---------|
| roles/clouddeploy.releaser  | YES          | YES           | NO      |
| roles/clouddeploy.operator  | YES (+tgts)  | YES (+retry)  | NO      |
| roles/clouddeploy.approver  | NO           | NO            | YES     |
| roles/clouddeploy.jobRunner | Render/Deploy/Verify execution SA only |

Rule: NEVER give the CI build SA roles/clouddeploy.approver or .admin.
Approvals publish to Pub/Sub topic clouddeploy-approvals; human reviewers
(or an external CAB workflow) run gcloud deploy rollouts approve.

## 3. Rollback & Revision Rules
- Pin @sha256:<64-hex>: staging and prod MUST run identical container bytes.
- Cloud Deploy canary for Cloud Run: omit traffic stanza in service YAML,
  set automaticTrafficControl: true, and OMIT 100 from percentages (stable
  phase automatically handles 100%). Cloud Deploy canary skips jobs.
- Cloud Run traffic splits are STICKY: new deploys inherit the split until
  you run gcloud run services update-traffic SVC --to-latest.
- Cloud Run rollback shifts traffic immediately (0 rebuilds; in-flight
  requests finish cleanly; health checks are NOT re-run on rollback).
- Tagged Cloud Run revisions with revision-level min-instances bill idle!
  Use service-level min-instances or --remove-tags when finished testing.
- Agent Runtime (Preview v1beta1): changing Agent Gateway bindings archives
  all prior revisions irreversibly (switch to AlwaysLatest first!).
- agents-cli v1.16.0: agents-cli infra cicd --staging-project S --prod-
  project P promotes ONE commit from staging to prod behind manual approval.

## 4. Four Exam Section 4.2 Traps
1. Rebuilding on rollback: rebuilding wastes minutes and can pull changed
   deps; shift 100% traffic to the prior immutable revision in seconds.
2. Promoting ':latest': CI can overwrite ':latest' between staging and prod,
   shipping untested code; always promote an immutable @sha256 digest.
3. Skipping --no-traffic dark testing: deploying straight to live traffic
   breaks users before smoke/eval checks run; use --no-traffic --tag canary.
4. Breaking separation of duties: granting the CI SA roles/clouddeploy.
   approver lets CI self-approve prod; split releaser from approver.
