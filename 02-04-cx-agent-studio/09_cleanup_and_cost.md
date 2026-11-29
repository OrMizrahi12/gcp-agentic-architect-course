# Lesson 2.4 Cost Note & End-of-Lab Cleanup

Verified against official Google Cloud pricing on **2026-11-25**:
`https://cloud.google.com/products/gemini-enterprise-for-customer-experience/cx-agent-studio/pricing`

## Current CX Agent Studio Pricing

- **No Gemini Enterprise seat license required**: runs on a standard billing-enabled Google Cloud project.
- **Per-session billing**:
  - **Chat**: **$0.50 per session** (additional session after **50 turns** or **30 minutes** of inactivity).
  - **Voice**: **$0.50 per session** (overage **$0.0025/sec** after **5 minutes / 300 seconds**).
  - Flexible Savings Plans: **$0.45** (1-year) or **$0.40** (3-year) per session.
  - Mixed Chat → Voice session is billed as one Voice session.
- **Included at no additional charge**: automated Evaluations, AI Augmentation, and Monitoring.
- **Standing idle charge**: **$0** when no sessions run.
- **Lab spend note**: Google's pricing page does not list a separate free simulator tier, so expect at most $1–$2 for 2–4 short simulator conversations (covered by the $300 new-customer credit).

## End-of-Lab Cleanup Steps

1. In the CX Agent Studio console (`https://ces.cloud.google.com`), return to the project's agent applications list.
2. Open the three-dot context menu (`⋮`) on **`Kestrel Customer Support`** → click **Delete agent** → confirm deletion.
   - *(Optional: if you want to keep this app to attach a Dialogflow CX flow in Lesson 2.5, export it first via `⋮` → **Export agent** and re-import it, or leave it undeployed because idle apps carry no standing fee.)*
3. Run your reusable lab check from `~/kestrel-lab`:
   ```bash
   ./scripts/cleanup.sh --dry-run
   ```
   Confirm zero idle paid resources remain in your lab project.
