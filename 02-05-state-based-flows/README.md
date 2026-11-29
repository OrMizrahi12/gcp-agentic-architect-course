# Kestrel Couriers — Deterministic Refund Verification Flow Kit (Lesson 2.5)

Build Kestrel Couriers' deterministic **Refund Verification Flow** (`Kestrel Refund Flows`) in **Google Cloud Conversational Agents (Dialogflow CX)**, verify Google's **5-step Page Lifecycle** and **3-phase Handler Evaluation Order** live, and attach the flow to **`Kestrel Customer Support`** (from Lesson 2.4) in **CX Agent Studio** as an encapsulated **flow-based agent**.

## Prerequisites & Setup (verified 2026-11-29)

1. Use your billing-enabled Google Cloud lab project (for example, `kestrel-paa-lab-<suffix>`) with **`Kestrel Customer Support`** in CX Agent Studio (multi-region **`us`**) from Lesson 2.4.
2. Enable the Dialogflow API and grant the **Customer Engagement Suite Service Agent** the **Dialogflow API Client** (`roles/dialogflow.client`) role:
   ```bash
   ./setup_iam.sh --dry-run
   ./setup_iam.sh --apply
   ```
3. Open the Conversational Agents console: `https://conversational-agents.cloud.google.com`
4. Click **Create agent** → **Build your own** → choose the **Flow** option:
   - **Display name:** `Kestrel Refund Flows`
   - **Location:** `us` *(matches `Kestrel Customer Support`; location locks at creation)*
   - **Default language:** `English - en`
5. Follow [`kestrel_refund_flow_spec.md`](kestrel_refund_flow_spec.md) to configure entities (`@tracking_id`, `@refund_reason`), the `refund.cancel` intent, the four operational pages (`Collect Order Info`, `Verify Eligibility`, `Confirm Refund`, `Escalate to Human`), transition routes, and multi-scope event handlers.

## Files in This Kit

| File | Purpose |
|---|---|
| `kestrel_refund_flow_spec.md` | Complete console build spec, condition syntax, evaluation order cheat sheet, CX Agent Studio import mapping, and test prompts |
| `refund_flow_engine.py` | Zero-dependency Python deterministic state-machine simulator implementing the 5-step Page Lifecycle, 3-phase Handler Evaluation Order, and CX Agent Studio black-box handoff |
| `test_refund_flow_engine.py` | Unit tests covering happy path, regex reprompts, competing-route evaluation order, Start-Page-only condition scope, webhook error rules, and variable pre-fill |
| `setup_iam.sh` | Helper to enable `dialogflow.googleapis.com` and grant `roles/dialogflow.client` to `service-${PROJECT_NUMBER}@gcp-sa-ces.iam.gserviceaccount.com` (`--dry-run` / `--apply`) |
| `cleanup.sh` | Local cache cleanup & `$0.00/hr` idle cost check (`--dry-run` / `--apply`) |

## Run the Local State-Machine Simulator & Unit Tests (Zero Cloud Cost)

```bash
python3 -m unittest discover -v -s . -p "test_*.py"
python3 refund_flow_engine.py
```

## Live Console Simulator Checks

### 1. Conversational Agents Simulator (`⋮` → **Toggle simulator**)
Opens **`Preview: Default Start Flow`** on the **right** side of the canvas with **Session State** and **Execution steps** at the top:

1. **Happy path (`<= $50`):** `Start refund` → `KSL-1042` → `38.50` → `late`
   Confirms `REF-KSL-1042` on `Confirm Refund` and exits via `END_SESSION`.
2. **Regex reprompt & escalation (`> $50`):** Reset → `Start refund` → `12345` → `KSL-2088` → `125` → `damaged`
   `12345` triggers parameter-level `sys.no-match-1`; `$125` routes to `Escalate to Human` → `END_SESSION`.
3. **Handler Evaluation Order proof:** Reset → `Start refund` → `KSL-1042` → `Cancel this refund`
   Page-level `refund.cancel` on `Collect Order Info` beats the flow-level route on `Start Page`, consumes the intent, and reaches `END_SESSION` with `refund_decision = "cancelled"`.

### 2. CX Agent Studio Hybrid Handoff (**Preview agent** at top-left)
After importing `Refund Verification Flow` via **`+` → Import Flow-based Agent** with inputs (`tracking_id`, `order_amount`) and outputs (`refund_reason`, `refund_decision`, `escalation_required`):

1. `Track parcel KSL-1042` (`Parcel Tracker` populates `tracking_id` and `order_amount`).
2. `It arrived two days late, please refund it` (`Kestrel Router` transfers to `Refund Verification Flow`, which pre-fills both fields and prompts straight for `refund_reason`).
3. `late` (flow approves `REF-KSL-1042`, hits `END_SESSION`, returns `refund_decision = "approved"`, and restores control to `Kestrel Router`).

## Cleanup & Idle Cost Check

```bash
./cleanup.sh --dry-run
```

Conversational Agents flows bill `$0.007 / chat request` (design-time edits are free; new users receive `$600` in 12-month flow trial credits). CX Agent Studio bills `$0.50 / session` with **`$0.00/hr` idle cost**. To remove lab resources: remove `Refund Verification Flow` from `Kestrel Customer Support` in CX Agent Studio (`https://ces.cloud.google.com`) and delete `Kestrel Refund Flows` in Conversational Agents (`https://conversational-agents.cloud.google.com`).
