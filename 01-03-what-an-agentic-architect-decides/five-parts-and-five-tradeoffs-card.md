# Quick Reference: The 5 Agent Parts & 5 Exam Trade-Offs

Use this card while studying **Part 1** scenarios on the **Google Cloud Certified Professional Agentic Architect** exam.

---

## 1. The 5 Core Parts of an Agent (Top-Down Stack)

| Layer | Role in Kestrel Dispatch | Primary Exam Pillars | Key Boundary Rule |
|---|---|---|---|
| **01 · Orchestration** | `dispatch_coordinator` splits a ticket into `tracking` and `refund` subtasks and routes each to a specialist (`AgentSpec`, `AGENTS`). | **Reliability · Scalability** | Separate specialists so no single agent carries every tool or guesses outside its lane. |
| **02 · Memory** | `session_state` tracks the active chat; `CUSTOMER_MEMORY` holds Maya's durable profile (`SMS updates only`, prior late parcel). | **Scalability** | Local dicts work for one run; production requires managed sessions and persistent memory stores across autoscaling instances. |
| **03 · Tools** | `lookup_parcel` and `check_refund_eligibility` with `AUTO_REFUND_CAP = 50.00` enforced in Python. | **Security · Reliability** | Put high-stakes policy limits in deterministic code — never rely on prompt text alone when money, data, or permissions are at stake. |
| **04 · Instructions** | `INSTRUCTIONS` dict sets role boundaries, tool-first rules, and tone for each specialist. | **Reliability** | Instructions guide a probabilistic model; treat them as steering, never the sole security fence. |
| **05 · Model Tier** | `gemini-3.5-flash-lite` (`MINIMAL` thinking) for routing/tracking; `gemini-4-carbon` (`HIGH` thinking) for policy reasoning. | **Performance · Cost** | Match model tier to task complexity; routing routine turns through a reasoning tier multiplies latency and bill. |

---

## 2. The 5 Exam Pillars (Official Exam Guide)

Google's official exam guide frames the Professional Agentic Architect role around five architectural trade-offs:

1. **Reliability** — Grounded tool lookups, schema validation, and deterministic code guardrails that behave identically on run 10,000 and run 1.
2. **Performance** — Keeping end-to-end latency tight by using fast, low-thinking models for routing and simple lookups (`110ms + 140ms = 250ms` in Dispatch; full reply `< 1s`).
3. **Cost** — Reserving reasoning-tier models for complex judgment steps (`$0.0028` for one policy check vs `$0.0001` per Flash-Lite call; running the reasoning tier everywhere nearly triples spend).
4. **Security** — Least-privilege tool scoping (`tracking_agent` has zero refund tools), human-in-the-loop approval above hard thresholds (`$50` cap), IAM boundaries, and private networking.
5. **Scalability** — Moving from in-memory state to managed sessions, persistent memory services, and autoscaling runtimes so thousands of concurrent customers never collide.

---

## 3. Constraint-Driven Elimination Patterns

Every Part 1 scenario puts at least two pillars in tension and names concrete constraints. Map the phrase to the layer that enforces it:

| Constraint phrase in scenario | Layer to reach for | Common distractor to eliminate |
|---|---|---|
| **Deterministic control / hard compliance cap** | **Tools / code guardrail / workflow state machine** | Adding `"NEVER violate policy"` to a system prompt or upgrading to a bigger LLM. |
| **Least operational overhead** | **Managed Google Cloud services** (Vertex AI Agent Engine, Gemini Enterprise, managed sessions) | Self-hosting open-weight models and custom orchestration on raw VMs/GKE unless VPC/residency requires it. |
| **Low latency + cost optimization at scale** | **Model tier routing** (fast Flash-Lite for routing/triage, reasoning model only on complex escalations) | Single heavyweight reasoning model on every turn. |
| **Strict VPC isolation / data residency / no public egress** | **Infrastructure & network perimeter** (VPC Service Controls, Private Service Connect, customer-managed encryption) | Prompt-level redaction instructions or API-key-only restrictions. |
| **Central auditability & governance** | **Central tool/model gateway, IAM least privilege, Cloud Logging & OpenTelemetry traces** | Ad-hoc per-agent local logs or shared broad service accounts. |

---

## 4. Key Terms

- **Deterministic guardrail** — A policy rule enforced in code that evaluates identically on every run.
- **Orchestration** — Coordinating specialist sub-agents, each with its own model tier and narrow tools.
- **Constraint trade-off** — Balancing competing pillars such as cost, latency, reliability, security, and scale.

**Architect's lens:** *Spot the constraint. Choose the right layer. Enforce the boundary where it holds.*
