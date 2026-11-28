# Lesson 2.2 — Workflow Builder: a chat agent with sub-agents

This folder contains the standalone lab kit for **Lesson 2.2: Workflow Builder: a chat agent with sub-agents** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 1.1**).

Using the **Kestrel Refund Desk** scenario (`kestrel_refund_desk` root coordinator on `Gemini Flash` routing sequentially to two depth-1 specialists — `policy_checker` on `Gemini Flash` and `carrier_sla_advisor` on `Gemini Pro`), this kit lets you validate every Workflow Builder hard ceiling, Knowledge-vs-Data-Store rule, and builder boundary completely offline (`$0.00/hr`, Python 3.12+ standard library only):

1. **Validate Kestrel Refund Desk's flat depth-1 chat agent blueprint:** Inspect root & sub-agent model selection (`Flash` for low-latency triage/lookups vs `Pro` for multi-clause synthesis), Designer mode Cloud Connectors rule, starter prompts, `42,000`-token SOP upload, `kestrel-claims-archive` ACL-enabled Enterprise Data Store, and `Natural-Language Routing`.
2. **Trigger real structural hard-limit failures:** Confirm flat depth-1 `[PASS]` (`depth=1/1`, `subs=2/50`, `mode=sequential`) vs nested depth-2 child `[FAIL] EXCEEDS_SUBAGENT_DEPTH_1` (`CX Agent Studio` or `ADK`) and parallel branch fan-out `[FAIL] SEQUENTIAL_SUBAGENTS_ONLY` (`ADK`), plus `100` nodes/flow, `20` skills/node, `0 / 1 / 10 / Unlimited` creation quotas, and `1,500`-account IAM sharing cap.
3. **Prove Uploaded Knowledge vs Enterprise Data Store limits:** Contrast the passing `42,000`-token SOP upload against a `1.2M`-token restricted ACL corpus (`[FAIL] USE_ENTERPRISE_DATA_STORE` flagging `EXCEEDS_800K_TOKENS` / `FILE_SIZE_TOO_LARGE` / `Input too long`, `NO_LIVE_SYNC`, and `MISSING_SOURCE_ACLS`).
4. **Separate Workflow Builder, CX Agent Studio & ADK + clean teardown:** Review the five-row builder boundary table, all four named Module 2 traps (including why **pages, transition routes, and event handlers** belong to Dialogflow CX Flows inside CX Agent Studio, NOT Workflow Builder), and verify `$0.00/hr` standing compute with `./cleanup.sh --dry-run`.

All Workflow Builder limits, Knowledge caps, sharing ACL cautions, and CX Agent Studio boundaries were verified against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_refund_desk_blueprint.json`](kestrel_refund_desk_blueprint.json) — Complete Kestrel Refund Desk chat agent blueprint (root + depth-1 `policy_checker` & `carrier_sla_advisor`, `42K` SOP upload, `kestrel-claims-archive` ACL Data Store, plus three embedded stress scenarios).
- [`wb_limits_validator.py`](wb_limits_validator.py) — Zero-dependency stdlib Python CLI (`--step blueprint | limits | knowledge-vs-store | boundary | all`, `--check-layout`) validating structural limits, Knowledge uploads, and builder boundaries.
- [`test_wb_chat_agent.py`](test_wb_chat_agent.py) — 9 automated unit tests covering blueprint schema, depth-1 pass, depth-2 & parallel/51-sub-agent failures, Knowledge pass vs `1.2M`/ACL/`20MB`/`100`-file failures, builder boundaries, 76-column layout widths, `cleanup.sh` dry-run, and hygiene.
- [`wb-chat-limits-card.md`](wb-chat-limits-card.md) — Printable one-page Exam Section `1.1` quick-reference card covering chat agent anatomy, all 11 verified hard limits, Knowledge vs Data Store, and all four named Module 2 traps.
- [`cleanup.sh`](cleanup.sh) — Safe local cache cleanup and verified Gemini Enterprise Agent Gallery UI deletion checklist (`--dry-run` supported; `$0.00/hr` idle compute).

## Quick start (100% offline, `$0.00/hr`)

```bash
# 1. Run all 9 automated unit tests (Python 3.12+, zero external packages)
python3 -m unittest -v test_wb_chat_agent.py

# 2. Walk every lesson step in order
python3 wb_limits_validator.py --step blueprint
python3 wb_limits_validator.py --step limits
python3 wb_limits_validator.py --step knowledge-vs-store
python3 wb_limits_validator.py --step boundary

# 3. Preview clean teardown & standing compute check ($0.00/hr)
bash cleanup.sh --dry-run
```

## Official documentation (verified 2026-11-26)

- **Workflow Builder overview:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder
- **Chat agent overview:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/chat-agents
- **Create a chat agent:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/create-chat-agent
- **Quotas and limits for Workflow Builder:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/quotas-and-limits
- **Share a chat agent:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/share-chat-agent
- **Delete a chat agent:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/delete-chat-agent
- **Apps and data stores:** https://docs.cloud.google.com/gemini/enterprise/docs/apps-data-stores
- **Custom data source ACLs (`acl_info`):** https://docs.cloud.google.com/gemini/enterprise/docs/identity
- **CX Agent Studio — Agents:** https://docs.cloud.google.com/gemini-enterprise-cx/cx-agent-studio/agent
- **Dialogflow CX state handlers:** https://docs.cloud.google.com/dialogflow/cx/docs/concept/handler
