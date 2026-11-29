# Kestrel Couriers — Guardrails Configuration (CX Agent Studio)

Open the **Guardrails** panel on the right toolbar of the CX Agent Studio agent builder (`https://ces.cloud.google.com`).

## 1. Prompt Guard (Prompt-Injection Defense)

- **Enable prompt guard**: `On`
- **Outcome**: **Say exactly**
- **Exact response**:
  `I can only help with Kestrel Couriers parcel tracking and refund requests.`

## 2. Blocklist (Policy & Brand Protection)

Create a new **Blocklist** guardrail:

- **Name**: `kestrel_policy_blocklist`
- **Description**: `Blocks internal override keywords and competitor brand mentions.`
- **How should your agent match blocked content?**: **Any mention**
- **Block words and phrases**:
  `admin_bypass, internal_override, SwiftDrop`
- **Blocked content from**:
  - `[x]` **On user input**
  - `[x]` **On agent response**
- **Outcome**: **Say exactly**
- **Exact response**:
  `I can only discuss official Kestrel Couriers services and shipments.`

## 3. Built-in Safety & Other Guardrail Types (for Exam Prep)

- **Safety**: Keep default **Balanced** (options: **Relaxed**, **Balanced**, **Strict**, or **Custom** per category).
- **Rules**: Custom guardrails defined in **Natural** language or **Code** (executed as an `after_model_callback`).
- **Supervisor agents**: **Audio quality supervisor** and **Missed tool call supervisor** (Blocking or Non-Blocking mode).
- **Three standard guardrail outcomes**: **Say exactly**, **Handoff to an agent**, or **Generate a response**.
