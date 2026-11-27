# Lesson 4.10 — Skills for Agents with Agents CLI

This folder contains the standalone `google-adk 2.15.1` Kestrel Couriers `Dispatch` agent package, Level 1–3 Agent Skills folders (`kestrel-refund-triage` + `kestrel-hazmat-routing`), offline and live progressive-disclosure inspector, stdlib + ADK unit test suite, Exam Section `3.1` field reference card, environment template, and zero-cost local cleanup script for **Lesson 4.10: Skills for agents with Agents CLI** in the *Google Cloud Certified Professional Agentic Architect* course.

All `google-adk 2.15.1` `SkillToolset` APIs (`load_skill_from_dir`, `SkillDiscoveryMode.EAGER` vs `LAZY`, `load_skill`, `load_skill_resource`, `run_skill_script`, `GCPSkillRegistry`) and `google-agents-cli 1.16.0` behaviors (`scaffold enhance --from-adk-project`, `info`, `info --json`, strict programmatic fail-fast `exit 2`, `-i` interactive human mode, root skill manifests, and experimental `v1alpha1` extensions) were verified against official documentation and release source on **November 26, 2026**.

## Files in this kit

- [`kestrel_agent_skills/skills/kestrel-refund-triage/SKILL.md`](kestrel_agent_skills/skills/kestrel-refund-triage/SKILL.md) — Valid Agent Skill with Level 1 YAML frontmatter (`name: kestrel-refund-triage`, `description`, `license`) and Level 2 late-parcel refund triage instructions (`1,207` chars).
- [`kestrel_agent_skills/skills/kestrel-refund-triage/references/sla-exceptions.md`](kestrel_agent_skills/skills/kestrel-refund-triage/references/sla-exceptions.md) — Level 3 on-demand SLA exception reference (`EX-HUB-04`, `EX-WTH-01`, `EX-CST-02`, `EX-PEK-03`, `1,082` chars).
- [`kestrel_agent_skills/skills/kestrel-hazmat-routing/SKILL.md`](kestrel_agent_skills/skills/kestrel-hazmat-routing/SKILL.md) — Second Agent Skill (`UN3481`/`UN1845` dangerous-goods playbook, `1,765` chars) that stays unloaded (`0 bytes`) on refund turns.
- [`kestrel_agent_skills/kestrel_skill_agent/__init__.py`](kestrel_agent_skills/kestrel_skill_agent/__init__.py) — Standard ADK package export (`from . import agent as agent`).
- [`kestrel_agent_skills/kestrel_skill_agent/agent.py`](kestrel_agent_skills/kestrel_skill_agent/agent.py) — Wires `load_skill_from_dir` and `SkillToolset(..., discovery_mode=SkillDiscoveryMode.EAGER)` alongside `lookup_parcel` on `gemini-3.8-flash`, plus the `build_registry_skill_toolset` factory showing `GCPSkillRegistry`.
- [`kestrel_agent_skills/inspect_skill_disclosure.py`](kestrel_agent_skills/inspect_skill_disclosure.py) — Runs offline character/token savings analysis (`--inspect-levels`: `4,577 ch` monolithic vs `523 ch` Level 1 `[-88.6%]`) and live ADK `Runner` progressive-disclosure tracing (`--json-out`).
- [`kestrel_agent_skills/test_agent_skills.py`](kestrel_agent_skills/test_agent_skills.py) — 6 unit tests verifying Agent Skills layout & frontmatter rules, progressive disclosure savings, CLI output width, Python/Bash syntax, zero-leak hygiene, and live ADK `SkillToolset` wiring.
- [`kestrel_agent_skills/runtime-skills-and-agents-cli-card.md`](kestrel_agent_skills/runtime-skills-and-agents-cli-card.md) — Exam Section `3.1` field reference covering Coding-Agent Skills vs Runtime Skills, L1/L2/L3 progressive disclosure (`EAGER`/`LAZY`/`GCPSkillRegistry`), the 3-layer Exam `3.1` "plugins" map, Agent Mode vs Human Mode, and four named exam traps.
- [`kestrel_agent_skills/.env.example`](kestrel_agent_skills/.env.example) — Safe environment template (`GOOGLE_GENAI_USE_VERTEXAI=TRUE`, placeholder project ID, `GOOGLE_CLOUD_LOCATION=global`). Copy to `kestrel_skill_agent/.env` for live runs; never commit `.env`.
- [`kestrel_agent_skills/cleanup.sh`](kestrel_agent_skills/cleanup.sh) — Safe local cleanup script (`--dry-run` supported) removing temporary demo files and `__pycache__`, printing optional Agent Runtime delete commands, and confirming `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_agent_skills

# 1. Inspect progressive disclosure savings offline (no API calls)
python3 inspect_skill_disclosure.py --inspect-levels

# 2. Run the unit test suite (5 stdlib tests offline; 6/6 with google-adk==2.15.1)
python3 -m unittest test_agent_skills.py -v
uv run --with google-adk==2.15.1 python3 -m unittest test_agent_skills.py -v

# 3. Preview local cleanup
./cleanup.sh --dry-run
```

## Live Google Cloud / ADK & Agents CLI runs (Python 3.11+, `google-adk==2.15.1`, `google-agents-cli==1.16.0`)

Authenticate locally with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com`, and copy `.env.example` to `kestrel_skill_agent/.env` with your Google Cloud project ID.

```bash
cd kestrel_agent_skills

# 1. Run live progressive disclosure trace on parcel KC-88412
python3 inspect_skill_disclosure.py --json-out demo-results.json

# 2. Wrap a scratch copy of the ADK project with Agents CLI (Agent Mode vs Human Mode)
mkdir -p /tmp/kestrel-l410-cli-demo
cp -r kestrel_skill_agent skills /tmp/kestrel-l410-cli-demo/
cd /tmp/kestrel-l410-cli-demo

uvx --from google-agents-cli==1.16.0 agents-cli scaffold enhance \
  --from-adk-project \
  --name kestrel-dispatch-skills \
  --agent-directory kestrel_skill_agent \
  --region us-central1 --yes

# Human Mode (aligned table) vs Agent Mode (pure JSON) vs fail-fast exit 2
uvx --from google-agents-cli==1.16.0 agents-cli info
uvx --from google-agents-cli==1.16.0 agents-cli info --json
uvx --from google-agents-cli==1.16.0 agents-cli create kestrel-strict --skip-checks ; echo "EXIT_CODE=$?"
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (`--inspect-levels`, unit tests, and Agents CLI local wrapping provision zero cloud services; live Gemini tracing incurs standard pay-per-token usage only).
- **Cleanup:** Run `./cleanup.sh --dry-run` and `./cleanup.sh` to clean local scratch directories, `demo-results.json`, and `__pycache__`.

## Official documentation (verified 2026-11-26)

- **Skills for ADK Agents:** https://adk.dev/skills/
- **Google Cloud Skill Registry (ADK Integration):** https://adk.dev/integrations/skills-registry/
- **ADK Plugins (`BasePlugin` & `App`):** https://adk.dev/plugins/
- **Agents CLI Quickstart:** https://adk.dev/get-started/agents-cli/
- **Deploy to Agent Runtime with Agents CLI:** https://adk.dev/deploy/agent-runtime/agents-cli/
- **Agents CLI Reference (`v1.16.0`):** https://google.github.io/agents-cli/cli/
- **Agents CLI Skills Reference:** https://google.github.io/agents-cli/reference/skills/
- **Agents CLI Extensions Guide (`v1alpha1`):** https://google.github.io/agents-cli/guide/extensions/
- **`google-adk` on PyPI:** https://pypi.org/project/google-adk/
- **`google-agents-cli` on PyPI:** https://pypi.org/project/google-agents-cli/
