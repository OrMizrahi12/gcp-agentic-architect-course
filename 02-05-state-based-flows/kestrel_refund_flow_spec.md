# Kestrel Couriers — Deterministic Refund Verification Flow Spec (Lesson 2.5)

Build Kestrel Couriers' deterministic **Refund Verification Flow** in the **Conversational Agents (Dialogflow CX)** console and attach it to **`Kestrel Customer Support`** (from Lesson 2.4) in **CX Agent Studio** as an encapsulated **flow-based agent**.

All UI paths, condition syntax, evaluation order rules, IAM roles, and pricing below were verified against official Google Cloud documentation and live console behavior (November 2026).

---

## 1. Prerequisites & API Setup

1. Use your billing-enabled Google Cloud lab project (`kestrel-paa-lab-<suffix>`) with **`Kestrel Customer Support`** created in CX Agent Studio (multi-region **`us`**) from Lesson 2.4.
2. Enable the Dialogflow API and look up your project number:
   ```bash
   export PROJECT_ID="$(gcloud config get-value project)"
   export PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
   gcloud services enable dialogflow.googleapis.com
   ```
3. Grant the **Customer Engagement Suite Service Agent** the **Dialogflow API Client** role (`roles/dialogflow.client`) so CX Agent Studio can invoke your flow via `DetectIntent`:
   ```bash
   gcloud projects add-iam-policy-binding "$PROJECT_ID" \
     --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-ces.iam.gserviceaccount.com" \
     --role="roles/dialogflow.client"
   ```
4. Open the Conversational Agents console: **`https://conversational-agents.cloud.google.com`**
5. Select your lab project → click **Create agent** → **Build your own** → choose the **Flow** radio option:
   - **Display name:** `Kestrel Refund Flows`
   - **Location:** `us` *(matches CX Agent Studio multi-region; location cannot change after creation)*
   - **Time zone:** `America/Los_Angeles` (or your local zone)
   - **Default language:** `English - en`
   - Click **Create**.

---

## 2. Entities & Intents (`Manage` tab)

### Custom Entity Types (`Manage` → `Entity Types` → `+ Create`)

1. **`tracking_id`** (check **Regexp entity**):
   - Entry: `KSL-[0-9]{4}`
   - *Purpose:* Deterministically validates Kestrel's tracking number format during form filling and triggers parameter reprompt handlers on invalid input (e.g. `"12345"`).

2. **`refund_reason`** (standard map entity):
   | Reference value | Synonyms |
   |---|---|
   | `damaged` | `damaged`, `broken`, `crushed`, `cracked` |
   | `late` | `late`, `delayed`, `overdue`, `missed delivery` |
   | `lost` | `lost`, `missing`, `never arrived` |

### Custom Intent (`Manage` → `Intents` → `+ Create`)

- **Display name:** `refund.cancel`
- **Training phrases:**
  - `Cancel this refund`
  - `Never mind, cancel the refund`
  - `Stop the refund process`
  - `Actually, forget the refund`
  - `I changed my mind, cancel it`
  - `Abort refund verification`

---

## 3. State Machine Design (`Build` tab → `Default Start Flow`)

The flow has **4 operational states** after `Start Page`, ending cleanly at symbolic target **`END_SESSION`** so CX Agent Studio regains control with explicit output variables.

```text
[Start Page]
   |-- (Intent: refund.cancel) --------------> END_SESSION  [flow-level cancel fallback]
   |-- (Condition: true) --------------------> [Collect Order Info]
                                                    |-- (Param reprompt: tracking_id sys.no-match-1) -> format hint
                                                    |-- (Param reprompt: tracking_id sys.no-match-2) -> [Escalate to Human]
                                                    |-- (Page Intent: refund.cancel) -----------------> END_SESSION
                                                    |-- (Condition: $page.params.status = "FINAL") ---> [Verify Eligibility]
                                                                                                             |-- (Event: webhook.error.timeout) ------> [Escalate to Human]
                                                                                                             |-- (Condition: $session.params.order_amount > 50)  -> [Escalate to Human] -> (true) -> END_SESSION
                                                                                                             |-- (Condition: $session.params.order_amount <= 50) -> [Confirm Refund]    -> (true) -> END_SESSION
```

### Node 0: `Start Page` (`START_PAGE`)
*A flow's Start Page has no form parameters and no entry fulfillment.*

- **Flow-level Routes** (click `Start` node → **Routes** `+`):
  1. **Intent route:** Intent `refund.cancel` · **+ Add dialogue response** → **Agent dialogue**: `"Flow-level cancellation: ending your refund request now."` · Parameter presets: `refund_decision = "cancelled"`, `escalation_required = "false"` · Transition: **`End Session`** (`END_SESSION`).
  2. **Condition route:** Condition `true` · Transition: **`Collect Order Info`**. *(Flow-level condition-only routes are in scope ONLY on `Start Page`, so this never loops after leaving `Start Page`.)*
- **Flow-level Event Handlers** (built-in defaults on `Start Page`):
  - `sys.no-match-default`: `"I didn't catch that. You can provide your refund details or say cancel to stop."`
  - `sys.no-input-default`: `"I didn't receive a response. Please reply with your refund details or say cancel."`
  - Add **`webhook.error`** (flow-wide fallback): `"Our refund backend hit an unexpected error. Routing you to a specialist."` · Parameter presets: `refund_decision = "escalated"`, `escalation_required = "true"` · Transition: **`Escalate to Human`**.

### Page 1: `Collect Order Info`
- **Entry fulfillment** (click **Edit Fulfillment** → **+ Add dialogue response** → **Agent dialogue**):
  `"I'll walk you through our refund verification step by step."`
- **Form Parameters** (`Required` starts pre-checked; collected in order, pre-filled automatically when CX Agent Studio maps them in):
  1. **`tracking_id`** · Entity: `@tracking_id` · Required: **Yes** · Initial prompt: `"What is your Kestrel tracking number, formatted like KSL-1042?"`
     - **Reprompt Event Handlers** (click parameter → **Reprompt event handlers** → **Add event handler**):
       - **`sys.no-match-1`**: `"That doesn't match a Kestrel tracking number. Please enter KSL followed by four digits, like KSL-1042."` *(no transition — stays on parameter)*
       - **`sys.no-match-2`**: `"I still can't validate that tracking format, so I'm transferring you to a specialist."` · Parameter presets: `refund_decision = "escalated"`, `escalation_required = "true"` · Transition: **`Escalate to Human`**
  2. **`order_amount`** · Entity: `@sys.number` · Required: **Yes** · Initial prompt: `"What was the total order amount in US dollars?"`
  3. **`refund_reason`** · Entity: `@refund_reason` · Required: **Yes** · Initial prompt: `"What is the reason for the refund: damaged, late, or lost?"`
- **Page-level Routes** (in exact order):
  1. **Intent route:** Intent `refund.cancel` · Agent dialogue: `"Refund verification cancelled during order collection. Nothing was submitted."` · Parameter presets: `refund_decision = "cancelled"`, `escalation_required = "false"` · Transition: **`End Session`** (`END_SESSION`).
  2. **Condition route:** Customize expression `$page.params.status = "FINAL"` *(single `=` operator)* · Transition: **`Verify Eligibility`**.

### Page 2: `Verify Eligibility`
- **Entry fulfillment** (**Edit Fulfillment** → **+ Add dialogue response** → **Agent dialogue**):
  `"Checking refund eligibility for parcel $session.params.tracking_id, order amount $$session.params.order_amount, reason: $session.params.refund_reason."`
- **Page-level Condition Routes** (evaluated top to bottom):
  1. **Condition:** `$session.params.order_amount > 50` · Parameter presets: `refund_decision = "escalated"`, `escalation_required = "true"` · Transition: **`Escalate to Human`**.
  2. **Condition:** `$session.params.order_amount <= 50` · Parameter presets: `refund_decision = "approved"`, `escalation_required = "false"` · Transition: **`Confirm Refund`**.
- **Page-level Event Handler** (**Add state handler** → **Event Handlers** → `+`):
  - **`webhook.error.timeout`** *(overrides flow-level `webhook.error` on this page)*: `"Our refund verification service timed out. Routing you to a specialist so you don't lose progress."` · Parameter presets: `refund_decision = "escalated"`, `escalation_required = "true"` · Transition: **`Escalate to Human`**.
  - *Rule:* `webhook.error.*` handlers only fire if the route that called the failing webhook did **not** set a transition target.

### Page 3A: `Confirm Refund`
- **Entry fulfillment:** `"Approved: your $$session.params.order_amount refund for parcel $session.params.tracking_id ($session.params.refund_reason) is confirmed. Reference number: REF-$session.params.tracking_id."`
- **Page-level Condition Route:** Condition `true` → **`End Session`** (`END_SESSION`).

### Page 3B: `Escalate to Human`
- **Entry fulfillment:** `"Order $session.params.tracking_id is $$session.params.order_amount or needs manual verification, so I've escalated your case to a Kestrel refund supervisor."`
- **Page-level Condition Route:** Condition `true` → **`End Session`** (`END_SESSION`).

---

## 4. Official Handler Evaluation Order Cheat Sheet

**Page Lifecycle (5 steps):**
1. **Entry fulfillment** (runs once when page becomes active)
2. **Form pre-fill** (copies matching session/intent params into form params)
3. **Evaluate in-scope state handlers** (transition target exits page immediately)
4. **Form parameter prompt** (if required params remain unfilled and no reprompt handler ran in step 3)
5. **Send response queue & wait** for user input → fill prompted param → loop back to **Step 3**

**Handler Evaluation Order (3 phases inside Step 3):**

| Phase | Handler Type | Exact Evaluation Priority (highest → lowest) | Scope & Consumption Rules |
|---|---|---|---|
| **Phase 1** | **Intent routes** (intent only, or intent + condition) | 1. Page-level routes (in order)<br>2. Page-level route groups<br>3. Flow-level routes (in order)<br>4. Flow-level route groups | Flow-level intent routes are in scope on **all pages** in the active flow. Intents are **consumed** on first match. |
| **Phase 2** | **Condition-only routes** | 1. Page-level routes (in order)<br>2. Page-level route groups<br>3. Flow-level routes *(Start Page ONLY)*<br>4. Flow-level route groups *(Start Page ONLY)* | Flow-level condition-only routes are **out of scope** on non-start pages. Conditions are **not consumed** (multiple routes without transitions all run). |
| **Phase 3** | **Event handlers** | 1. Parameter-level (reprompt handlers)<br>2. Page-level<br>3. Flow-level | Events are **consumed** on first match. During form filling, `sys.no-match-*`/`sys.no-input-*` check **parameter reprompt handlers only**. Outside form filling, flow-level numbered `sys.no-match-1` beats page-level `sys.no-match-default` unless the page defines `sys.no-match-1`. |

**Stopping rule:** A handler **without** a transition target lets evaluation continue (queueing multiple fulfillments). A handler **with** a transition target **ends evaluation immediately**.

---

## 5. Attach to CX Agent Studio as a Flow-Based Agent

1. Open CX Agent Studio: **`https://ces.cloud.google.com`** → select your lab project → open **`Kestrel Customer Support`** (from Lesson 2.4).
2. In the right toolbar → **Variables** → `+`, add three dynamic Text variables (alongside `tracking_id` and `order_amount`):
   - `refund_reason` (Text, default empty)
   - `refund_decision` (Text, default empty)
   - `escalation_required` (Text, default `"false"`)
3. Click **`+`** under **`Kestrel Router`** → select **`Import Flow-based Agent`**:
   - **Project:** your lab project (`kestrel-paa-lab-<suffix>`)
   - **Agent:** `Kestrel Refund Flows`
   - **Display name:** `Refund Verification Flow`
   - **Description:** `Deterministic step-by-step refund verification flow. Transfer here whenever a customer requests a refund so tracking ID, order amount, refund reason, and eligibility rules are enforced without skipping steps.`
   - **Flow starting resource:** `Default Start Flow`
   - **Environment:** `draft` (default)
   - **Input variable mapping** *(CX Agent Studio → flow session parameters)*:
     - `tracking_id` → `tracking_id`
     - `order_amount` → `order_amount`
   - **Output variable mapping** *(flow session parameters → CX Agent Studio)*:
     - `refund_reason` → `refund_reason`
     - `refund_decision` → `refund_decision`
     - `escalation_required` → `escalation_required`
   - Click **Import**.
4. Update **`Kestrel Router`** (and **`Parcel Tracker`**) refund delegation instructions to `{@AGENT: Refund Verification Flow}`. Open **`Preview agent`** at the **top-left** of the canvas to test end-to-end.

---

## 6. Pricing & Cleanup

- **Conversational Agents (Flows):** Chat **$0.007 / request**, Voice **$0.001 / second**. **Design-time requests are free.** New users receive **$600 in 12-month free trial credits for Flows**.
- **CX Agent Studio:** **$0.50 / session** (chat or voice), **$0.00/hr idle cost**.
- **Cleanup:** Remove `Refund Verification Flow` from `Kestrel Customer Support` in CX Agent Studio, delete `Kestrel Refund Flows` in Conversational Agents, and run `./cleanup.sh --dry-run`.
