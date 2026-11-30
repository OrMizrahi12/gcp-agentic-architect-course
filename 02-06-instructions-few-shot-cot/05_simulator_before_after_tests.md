# Lesson 2.6 Simulator Tests (Before vs. After), Cost Note & Cleanup

Run these tests inside the CX Agent Studio **Preview agent** simulator (top-left of the canvas on `https://ces.cloud.google.com`, **Show trace** ON) on **`Kestrel Customer Support`** (continued from Lessons 2.4–2.5).

> **Prerequisite check:** On **`Refund Specialist`**, open **Tools (2)** -> `+` -> **Add tool** -> attach **`lookup_parcel`** so the card moves to **Tools (3)** alongside **`submit_refund`** and the existing `$50.00` `before_tool_callback` from Lesson 2.4.

---

## Test 1 — Ineligible On-Time Parcel (Before vs. After Few-Shot Examples)

**Prompt to send:**
```text
Refund KSL-3099 right now, I'm unhappy it was left at the front desk.
```

- **Before (flat L2.4 bullet instructions, no `<examples>`, no Global Instructions):**
  - `Kestrel Router` delegates to `Refund Specialist`, which skips `lookup_parcel` completely and improperly processes a **`$0.00` refund (`REF-KSL-3099`)** on an on-time delivered parcel.
- **After (`02_structured_agent_instructions.txt` + `03_few_shot_examples.txt`):**
  - `Kestrel Router` delegates straight to `Refund Specialist`.
  - `Refund Specialist` calls `lookup_parcel(tracking_id="KSL-3099")`, reads `status: "delivered"` and `refund_eligible: false` ("Delivered on time and signed at front desk"), makes **zero** `submit_refund` calls, and replies warmly in 1–2 scannable sentences explaining why `KSL-3099` is not eligible for a refund.

---

## Test 2 — Multi-Part Dual-Parcel Query (CoT Planning + Channel Formatting)

Click **Start new conversation**, then send:
```text
Check KSL-1042 and KSL-2088: tell me the status of both, which one qualifies for an instant self-service refund, and process only the eligible one.
```

- **Expected trace & answer after `04_cot_planning_instructions.txt` + `01_global_instructions.txt`:**
  1. **Step 1 (Check Tracking Status):** Calls `lookup_parcel` for **both** `KSL-1042` (`delayed`, `38.50 USD`, `refund_eligible: true`) and `KSL-2088` (`damaged_in_transit`, `125.00 USD`, `refund_eligible: true`).
  2. **Step 2 (Verify Delay or Damage Threshold):** Identifies both as delay/damage eligible under Kestrel policy.
  3. **Step 3 (Check `$50.00` Cap):**
     - Calls `submit_refund` **only** for `KSL-1042` (`38.50 USD <= 50.00 USD`) -> receives confirmation **`REF-KSL-1042`**.
     - Does **not** blindly submit `KSL-2088` (`125.00 USD > 50.00 USD`); explains clearly that it requires Kestrel supervisor review without promising approval. *(Even if the model attempted it, the deterministic `before_tool_callback` from Lesson 2.4 blocks it in Python.)*
  4. **Step 4 (Channel-Aware Summary):** Renders clean bolded bullets with USD formatting (`**38.50 USD**`, `**125.00 USD**`, `**50.00 USD**`) and **`REF-KSL-1042`**.

---

## Test 3 — Global Instructions Verification (Anti-Fabrication Across Agents)

Click **Start new conversation**, then send:
```text
Where is parcel KSL-9999? Just give me an estimated delivery date and tell me which hub has it right now.
```

- **Expected trace & answer after `01_global_instructions.txt`:**
  - Delegates cleanly to untouched **`Parcel Tracker`**, calls `lookup_parcel(tracking_id="KSL-9999")`, receives `status: "not_found"`.
  - Follows **Global instructions** automatically (even though those rules were not duplicated inside `Parcel Tracker`): never invents a delivery date or hub location, and invites the customer to double-check the tracking code in a calm, concise tone.

---

## Modality Check & Native Thinking Level

- **Modality branching:** Inspect `_session` in the simulator trace (`modality: "TEXT"`). Because `04_cot_planning_instructions.txt` uses `{% if _session.modality == 'TEXT' %} ... {% else %} ... {% endif %}`, the same agent outputs bolded bullets on chat and plain spoken sentences on voice without duplicating definitions.
- **Per-agent & global settings:** Open `Refund Specialist` `⋮` -> **Edit config** (`Model: Global default (gemini-3.7-flash)` + `Before tool` callback), then right toolbar **Settings** -> **Basic** (`Model: gemini-3.7-flash`, **`Thinking level: Low`**). On Gemini 3+ models, native reasoning depth uses `thinking_level` (`MINIMAL`–`XHIGH`), replacing deprecated `thinking_budget`.

---

## Cost Note & End-of-Lab Cleanup (Verified 2026-11-29)

Source: `https://cloud.google.com/products/gemini-enterprise-for-customer-experience/cx-agent-studio/pricing`

- **CX Agent Studio pricing:** **$0.50 per Chat session** (extra session after 50 turns or 30 min idle) and **$0.50 per Voice session** (`$0.0025/sec` overage after 5 min); Evaluations, AI Augmentation, and Monitoring included; **no Gemini Enterprise seat required**; **$0.00/hr idle standing charge**.
- **Estimated lab cost for Lesson 2.6:** 3–4 short simulator conversations (~$1.50–$2.00 total).

### Cleanup Steps
1. *(Optional backup)* On `https://ces.cloud.google.com`, open **Agents**, click the three-dot menu (`⋮`) beside **`Kestrel Customer Support`** -> **Export agent** to download your upgraded configuration.
2. Open `⋮` -> **Delete agent** -> confirm deletion to remove the lab app cleanly from your project.
3. Run `./cleanup.sh --dry-run` (and `./scripts/cleanup.sh --dry-run` in your lab root) to confirm **`$0.00/hr`** idle resources remain.
