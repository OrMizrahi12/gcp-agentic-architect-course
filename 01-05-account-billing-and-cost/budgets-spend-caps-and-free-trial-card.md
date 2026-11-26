# Quick Reference: Free Trial Rules, Budgets vs. Spend Caps, and Teardown

*Verified against official public Google Cloud documentation on 2026-11-25.*

---

## 1. Account Setup & Billing Essentials

- **Billing is required for every active project:** Projects not linked to an active Cloud Billing account cannot use Google Cloud services, even Always-Free Tier services.
- **Country locks currency permanently:** Choose your billing country carefully during signup. Currency is assigned automatically from your country and cannot be changed later on the same billing account.
- **Verification hold:** Google may place a temporary **$0.00–$1.00 authorization hold** to verify your payment method; it releases automatically and is not a charge.
- **No automatic charges after Free Trial:** Google does not automatically charge your card after 90 days or when the $300 Welcome credit runs out. Upgrading requires clicking **Activate** manually. If you do not upgrade, the trial billing account auto-closes and enters a **30-day grace period** to upgrade and recover resources.

---

## 2. The $300 / 90-Day Free Trial Credit — Covered vs. Excluded

### Key Exclusion Cutoff: November 16, 2026

For Free Trial accounts created or upgraded on or after **November 16, 2026**:
- The **$300 Welcome credit cannot pay** for **Gemini platform** services (formerly *Vertex AI* / *Gemini Enterprise Agent Platform*).
- The **$300 Welcome credit cannot pay** for **Gemini API in AI Studio** or **generative AI partner models as a managed API (MaaS)** such as Claude in Model Garden.
- Un-upgraded Free Trial accounts also block **GPUs**, **Google Cloud Marketplace**, **quota increases**, **Windows Server VMs**, and **VMware Engine**.
- The credit never covers **Cloud Domains**, **paid Gemini Enterprise seats**, or the **$200 + tax certification exam fee**.

### What the Credit & Free Tier Still Cover

- **Surrounding lab infrastructure (for 90 days):** Cloud Run, GKE pod compute, Cloud Workstations, databases, and storage.
- **20+ Always-Free Tier monthly allowances:** Cloud Run (2M requests, 180k vCPU-s, 360k GiB-s/mo), GKE (1 Autopilot or zonal Standard cluster management fee free via $74.40/mo credit; pod compute billed separately), Cloud Storage (5 GB-mo US), Firestore (1 GiB, 50k reads/day), BigQuery (1 TiB query, 10 GiB storage/mo), Cloud Logging (50 GiB/mo), Pub/Sub (10 GiB/mo), and Model Armor (first 2M tokens/mo).
- **Clicking Activate manually** keeps your remaining $300 credit for the original 90-day window on covered services while unlocking Gemini platform, Marketplace, and GPUs on pay-as-you-go.

---

## 3. Alerts-Only Budgets vs. Native Spend Cap Budgets

| Control | What happens at 100% | Scope & Limits |
|---|---|---|
| **Alerts-only Cloud Billing budget** | Sends email notifications only (e.g., 50%, 80%, 100%). **Does NOT cap usage or stop billing.** | Any project or billing account. Optional Pub/Sub hook to a Cloud Run function disabling billing (carries reporting lag). |
| **Native Spend Cap Budget** | Alerts at 50%, 80%, 100% and **automatically pauses usage past 100%** (resets monthly or lifted manually). | Strictly **1 project + 1 service + Monthly**, using gross estimated list costs (enforcement is fast, not instant). |

### The ONLY 4 Services Eligible for Native Spend Cap Budgets

1. **Gemini API** (`generativelanguage.googleapis.com`)
2. **Gemini Enterprise Agent Platform** (`aiplatform.googleapis.com`)
3. **Cloud Run** (`run.googleapis.com`)
4. **Cloud Run functions** (`cloudfunctions.googleapis.com`)

**Not eligible for Spend Cap Budgets:** GKE, Compute Engine, Cloud Workstations, Cloud SQL, Memorystore, Vector Search infrastructure outside eligible SKUs, Cloud Storage, and subscriptions.

---

## 4. Post-Lab Teardown Rules (Run After Every Build Lesson)

Hourly meters run even when idle. Always clean up immediately after completing a lab:

1. **Cloud Workstations:** Delete the **cluster** itself — not just the workstation VM. The cluster control plane bills **$0.20 per cluster, per hour (~$144/month)** even when every workstation is stopped.
2. **GKE Autopilot:** Delete clusters (`gcloud container clusters delete <cluster> --region=<region>`).
3. **Vector Search:** Undeploy indexes from index endpoints and delete the endpoints.
4. **Agent Runtime & GPU Cloud Run:** Delete deployed runtime agents and GPU-backed Cloud Run services.
5. **Managed databases & caches:** Delete unused Cloud SQL and Memorystore instances.
6. **Final check:** Confirm your lab project has no lingering active hourly resources before closing your terminal.
