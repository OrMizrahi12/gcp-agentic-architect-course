# Model Armor in the Path — Exam Sections 5.1 & 5.2 Card
Verified 2026-11-26 against official Google Cloud docs & google-adk 2.15.1.

## 1. Four Integration Points Compared

### 1) Gemini Enterprise (App / Assistant)
- Attachment  : Zero code (Console: Configurations > Assistant, or
                Discovery Engine PATCH `customerPolicy.modelArmorConfig`).
- Pricing     : Included at no extra cost across Gemini Enterprise editions.
- Can Do      : Screens user prompts, assistant responses, OOB connectors
                (Jira, SharePoint, OneDrive, Teams, Outlook), Workflow
                Builder agents, Google-made agents, AND uploaded PDFs and
                images (ONLY integration supporting documents & images!).
- Cannot Do   : Does NOT mask/de-identify PII (blocks on SDP hit!).
                Does NOT screen custom ADK, A2A, or Dialogflow agents.
- Region Rule : Fixed multi-region match (global -> us/eu; us -> us;
                eu -> eu). Cannot change after creation.
- Fail Mode   : `FAIL_CLOSED` (API default) or `FAIL_OPEN`.

### 2) Agent Gateway (+ Vertex AI, Apigee & Service Extensions)
- Attachment  : Zero code (Gateway config + IAM service-agent roles).
- Can Do      : Client-to-Agent ingress (`reasoningEngines.streamQuery`
                with unlimited streaming tokens) & Agent-to-Anywhere egress
                (MCP, A2A v1 JSON-RPC/REST, OpenAI-compatible external LLMs
                like GPT/vLLM). Runs after IAM UAP/PAB & Agent Registry.
- Cannot Do   : Text only (no PDFs/images). Strict same-region alignment.
                Ingress covers ADK on Agent Runtime only; Egress skips A2A
                < v1, A2A gRPC, A2A streaming/task ops, and A2A errors.
- Sibling Zero-Code Infrastructure Paths:
  - Vertex AI `generateContent`: project floor (`VERTEX_AI`) or per-request
    `model_armor_config`; text-only, blocks SDP (no mask), fails open.
  - Apigee: `SanitizeUserPrompt` / `SanitizeModelResponse` XML policies in
    Intermediate/Comprehensive envs; block OR redact + token limits.
  - Service Extensions: Cloud Load Balancing, GKE Inference Gateway, and
    Secure Web Proxy inline callouts with zero application code changes.

### 3) Google and Google Cloud MCP Servers
- Attachment  : Zero code via project floor setting (`GOOGLE_MCP_SERVER`),
                `v1` filter version (not overridable). Cross-project client
                + resource floors invoke Model Armor twice.
- Can Do      : Sanitizes `tools/call` (req + resp), `prompts/get`
                (req + resp), and MCP tool execution errors.
- Cannot Do   : PASSES WITHOUT SANITIZATION -> `tools/list`, `resources/*`,
                `notifications/*`, Streamable HTTP/SSE, and protocol errors!
                Applies only to supported Google & Google Cloud MCP servers.

### 4) Agent Development Kit (`google-adk==2.15.1`)
- Attachment  : App code via `App(name=..., root_agent=..., plugins=[...])`.
                Built-in `google.adk.integrations.model_armor` ships
                `ModelArmorPlugin` (`pip install 'google-adk[gcp]'`) or a
                custom `BasePlugin`. (`Runner(plugins=...)` is deprecated.)
- Can Do      : Screens prompts (`before_model_callback`), internal Python
                tool outputs (`after_tool_callback`, 65,536-char chunking),
                and replies (`after_model_callback`); supports in-place SDP
                de-identification (`deidentify_sensitive_data=True`).
- Cannot Do   : ADK agents only; bypassable if omitted in code. All three
                templates must live in the exact same Google Cloud region.

## 2. Fast Exam Placement Rules (Defense-in-Depth)

- Polyglot fleet, zero code changes   -> Agent Gateway (+ Apigee / Svc Ext)
- Internal Python DB tool / PII mask  -> ADK `App(plugins=[...])`
- Employee chat + PDFs/images         -> Gemini Enterprise
- Managed MCP + poisoned `tools/list` -> MCP floor + Registry + Gateway UAP

## 3. Four Named Exam Traps (Sections 5.1 & 5.2)

1. Assuming Model Armor MCP screens `tools/list` or `resources/*` (FALSE).
2. Relying ONLY on ADK code plugins when org policy requires non-bypassable
   enforcement across polyglot agents.
3. Assuming Gemini Enterprise protects custom ADK/A2A agents or masks PII.
4. Mixing template regions on Gateway/ADK or GE (`global` -> `us`/`eu`).
