# Lesson 1.5: Course Cost Breakdown & Post-Lab Teardown Checklist

Course: Google Cloud Certified Professional Agentic Architect
Verified against official Google Cloud pricing & Free Trial docs: 2026-11-25

============================================================================
1. CORE LABS — LOW PAY-AS-YOU-GO OR FREE TIER (IF CLEANED UP AFTER EACH LAB)
============================================================================

Service / Resource     Pricing Model (2026-11-25)     Credit / Free Tier
----------------------------------------------------------------------------
Gemini Flash tokens    ~$0.75 in / $3.75 out / 1M     Paid* (pennies/lab)
Agent Runtime          $0.085/vCPU-h, $0.009/GiB-h    Paid* (delete after)
Cloud Run (CPU)        2M req, 180k vCPU-s/mo free    Free Tier covers labs
Cloud Run (GPU, 4.3)   Billed per second while live   Upgrade req; delete!
GKE Autopilot          1 cluster fee free ($74.40/mo) $300 credit for pods
Vector Search index    $3.00/GiB + node-hour serving  Paid* (undeploy fast!)
Cloud Workstations     $0.20/hr cluster + VM + mgmt   $300 credit; DELETE!
CX Agent Studio        $0.50 per chat/voice session   Pay-per-session (2.4)
Storage/Firestore/BQ   5 GB GCS, 1 GiB FS, 1 TiB BQ   Always-Free Tier
Model Armor            First 2M tokens/month free     Free Tier covers lab
Partner MaaS (Claude)  Pay per token (Marketplace)    Paid* (lesson 3.9)

* Free Trial cutoff (verified 2026-11-25): For accounts created or upgraded
  on or after Nov 16, 2026, the $300 Welcome credit CANNOT pay for Gemini
  platform (Agent Platform / Vertex AI) or partner MaaS models. It STILL
  covers surrounding infrastructure (Cloud Run, GKE, Workstations, SQL,
  Storage) for 90 days.

============================================================================
2. OPTIONAL ITEMS — CLEARLY MARKED OPTIONAL
============================================================================

Item                       Typical Cost               When You Need It
----------------------------------------------------------------------------
Google Cloud Organization  Domain (~$12/yr .com) +    Optional: only to
                           Cloud Identity Free ($0)   repeat 2.8, 9.3,
                                                      9.4-9.6 by hand.
                                                      NOT needed for Part 2.

Gemini Enterprise seat     30-day Plus trial ($0)     Optional: needed for
                           or paid Standard/Plus/PAYG hands-on 2.1-2.3, 2.7,
                                                      2.8, 9.8 (or watch).

Certification exam fee     $200 USD + tax             Paid directly to
                           (covers Part 1 + Part 2)   Google on registration

============================================================================
3. COST CONTROLS & POST-LAB TEARDOWN CHECKLIST (EVERY BUILD LESSON)
============================================================================

Safety nets (set up in Lesson 1.6):
  [ ] Alerts-only budget on your lab project at 50%, 80%, and 100%.
      WARNING: Alerts-only budgets ONLY send emails — they NEVER cap spend!
  [ ] Spend Cap Budget (100% auto-pause) on Agent Platform & Cloud Run.
      (Eligible for 4 services only: Gemini API, Agent Platform, Cloud Run,
       and Cloud Run functions — NOT GKE, Workstations, SQL, or Storage.)

Run after EVERY Build lesson (stops all hourly meters cold):
  [ ] Delete GKE Autopilot clusters (3.8, 8.4)
        gcloud container clusters delete <cluster> --region=<region>
  [ ] Undeploy & delete Vector Search index endpoints (5.3)
  [ ] Delete Cloud Workstations CLUSTERS — not just the VM! (3.8)
        (Control plane bills $0.20/hr even when workstations are stopped!)
  [ ] Delete deployed Agent Runtime agents & GPU Cloud Run services
        (4.3, 6.3, 8.2, 8.3)
  [ ] Delete unused Cloud SQL / Memorystore instances (4.7, 4.9, 5.7)
  [ ] Verify empty active resources in your lab project before closing.
