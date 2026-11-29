# Lesson 3.6 — Share Skills Across Teams: Skill Registry

This folder contains the versioned Kestrel Couriers skill bundles (`v1` and `v2`), the Google Cloud Skill Registry REST publish/pin/retrieve/cleanup script, offline validation tests, the **Local Skill Files vs. Skill Registry vs. Agent Registry** exam-facts card, and the `$0.00/hr` idempotent cleanup script for **Lesson 3.6: Skill registry** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide Sections `2.1` & `2.2`).

All Skill Registry endpoints (`aiplatform.googleapis.com` `v1beta1`), available regions, async payload limits, IAM roles, compliance boundaries, ADK `GCPSkillRegistry` integration details, Agent Registry comparison facts, and pricing figures were verified against official Google Cloud and ADK documentation on **November 25, 2026**.

## Files in this kit

- [`v1/SKILL.md`](v1/SKILL.md) — Version 1 of `kestrel-parcel-review` (`REVISION_MARKER: v1 (SLA-01..03)` covering status contracts, high-value exception escalation, and shared-state isolation).
- [`v2/SKILL.md`](v2/SKILL.md) — Version 2 of `kestrel-parcel-review` (`REVISION_MARKER: v2 (SLA-01..04)` adding **SLA-04 Hazardous-Goods Manifest Verification**).
- [`publish_and_cleanup.sh`](publish_and_cleanup.sh) — End-to-end Skill Registry REST (`v1beta1`) helper implementing `check`, `publish-v1`, `update-v2`, `list-revisions`, `verify-pin`, `retrieve`, `cleanup`, and `all` with LRO polling and `.skill_registry_state.env` revision tracking.
- [`test_skill_bundles.py`](test_skill_bundles.py) — Standard-library offline validation tests (`unittest` / `pytest` compatible) verifying YAML frontmatter rules, ZIP payload limits (`<= 10 MB` zipped, `<= 500 MB` unzipped, `<= 8` folder levels, no symlinks), shell script syntax, and `--dry-run` cleanup safety.
- [`skill-registry-vs-agent-registry-card.md`](skill-registry-vs-agent-registry-card.md) — Section `2.1` / `2.2` quick-reference comparison card separating **Local Skill Files**, **Skill Registry**, and **Agent Registry**, plus all three named exam traps and verified pricing.
- [`cleanup.sh`](cleanup.sh) — Safe-by-default cleanup wrapper (`--dry-run` default, `--apply` to execute `DeleteSkill` LRO and remove local revision state so ongoing cloud spend returns to **`$0.00/hr`**).

## Prerequisites

- **Offline checks (`$0.00`):** Python `>= 3.10`, `bash`, and optionally [`uv`](https://docs.astral.sh/uv/) for `pytest`.
- **Live Google Cloud Skill Registry run:** `gcloud`, `curl`, `jq`, `zip`, `unzip`, `base64`, and a Google Cloud project with `aiplatform.googleapis.com` enabled in one of the three supported Skill Registry regions (`us-central1`, `europe-west4`, or `us-east5`).
- **IAM roles (project-level inheritance):**
  - Publishers (e.g. `user:publisher@example.com`): `roles/aiplatform.user` + `roles/serviceusage.serviceUsageConsumer`
  - Read-only teams/agents (e.g. `group:team-readers@example.com`): `roles/aiplatform.viewer`

## Quick start (offline validation, `$0.00`)

```bash
# 1. Compare v1 and v2 skill bundles side by side
head -n 8 v1/SKILL.md v2/SKILL.md

# 2. Run offline bundle, ZIP limit, script syntax, and dry-run cleanup tests
python3 -B -m unittest discover -v

# Or run with pytest via uv
uv run --with pytest pytest -q

# 3. Review the Local vs. Skill Registry vs. Agent Registry exam-facts card
cat skill-registry-vs-agent-registry-card.md

# 4. Verify safe dry-run cleanup ($0.00/hr idle)
bash cleanup.sh --dry-run
```

## Live Google Cloud Skill Registry workflow

> **24-hour `SKILL_ID` reservation note:** After `DeleteSkill` removes a skill, Google Cloud reserves its `SKILL_ID` for **24 hours**. For repeated runs on the same day, override `SKILL_ID` (for example `SKILL_ID="kestrel-parcel-review-$(date -u +%H%M)"`). Never start a custom `SKILL_ID` with `gcp-`.

```bash
# Set your project and supported region (us-central1, europe-west4, or us-east5)
export PROJECT_ID="$(gcloud config get-value project)"
export LOCATION="us-central1"

# 1. Enable aiplatform.googleapis.com and inspect IAM bindings
./publish_and_cleanup.sh check

# 2. Publish v1 via CreateSkill (LRO) and list skills
./publish_and_cleanup.sh publish-v1

# 3. Update to v2 via PATCH UpdateSkill (appends an immutable v2 revision)
./publish_and_cleanup.sh update-v2

# 4. List both immutable revisions and save REV_1 / REV_2 to .skill_registry_state.env
./publish_and_cleanup.sh list-revisions

# 5. Prove immutable revision pinning: REV_1 serves v1 while GetSkill serves v2
./publish_and_cleanup.sh verify-pin

# 6. Run semantic discovery (RetrieveSkills)
./publish_and_cleanup.sh retrieve

# 7. Clean up the skill and all revisions ($0.00/hr idle)
./publish_and_cleanup.sh cleanup
bash cleanup.sh --dry-run
```

## Connecting an ADK agent (Python `google-adk >= 1.27.0`, Preview)

```python
import os
from google.adk import Agent
from google.adk.integrations.skill_registry import GCPSkillRegistry
from google.adk.tools.skill_toolset import SkillToolset

registry = GCPSkillRegistry(
    project_id=os.environ["GOOGLE_CLOUD_PROJECT"],
    location=os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1"),
)
skill_toolset = SkillToolset(skills=[], registry=registry)
agent = Agent(
    model="gemini-flash-latest",
    name="kestrel_registry_agent",
    instruction="Use search_skills and load_skill to apply Kestrel SLA rules.",
    tools=[skill_toolset],
)
```

`GCPSkillRegistry` requires outbound network access to Agent Platform endpoints; offline sandboxes should fall back to local filesystem skills under `.agents/skills/`.

## Cost & cleanup

- **Offline bundle validation and local files:** `$0.00`.
- **Skill Registry pricing (effective September 1, 2026):** Agent Storage **`$0.30 / GiB-month`**, Read API requests **`$0.085` per 3 million reads**, Write API requests **`$0.085` per 1 million writes**. This lab's ~2 KB bundles and ~10 API calls cost **effectively `$0.00`**.
- **Idle cost after cleanup:** **`$0.00/hr`**. Run `./publish_and_cleanup.sh cleanup` or `./cleanup.sh --apply` to delete the published skill and all revisions.

## Official documentation (verified 2026-11-25)

- Skill Registry overview: https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/skill-registry
- Create and manage skills: https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/skill-registry/create-manage
- ADK Google Cloud Skill Registry integration: https://adk.dev/integrations/skills-registry/
- Agent Registry overview: https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/agent-registry
- Agent Registry skills architecture & registration: https://docs.cloud.google.com/agent-registry/skills-architecture and https://docs.cloud.google.com/agent-registry/register-skills
- Gemini Enterprise Agent Platform pricing: https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- Agent Registry pricing: https://docs.cloud.google.com/agent-registry/pricing
