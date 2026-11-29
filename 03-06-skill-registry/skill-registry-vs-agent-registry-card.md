# Local Skill Files vs. Skill Registry vs. Agent Registry — Exam-Facts Card

Verified against official Google Cloud & ADK documentation on **2026-11-25** (`docs.cloud.google.com/gemini-enterprise-agent-platform/build/skill-registry`, `/create-manage`, `adk.dev/integrations/skills-registry/`, `docs.cloud.google.com/agent-registry/skills-architecture`, `/register-skills`, `/pricing`, `cloud.google.com/products/gemini-enterprise-agent-platform/pricing`).

---

## 1. Three-Way Comparison: Where Should a Skill Live?

| Dimension | Local / Git Skill Files | Skill Registry (Agent Platform) | Agent Registry (Standalone Skills) |
|---|---|---|---|
| **Best for** | Single-repo coding-agent workflows or personal developer helpers | Private, low-latency skill artifact store with immutable revisions & semantic discovery across teams and ADK agents | Org-wide governance catalog uniting agents, MCP servers, endpoints, and security-scanned skills enforced with Agent Gateway |
| **Launch stage (2026-11-25)** | Released (Antigravity open standard) | **Preview** (Public Preview May 19, 2026) | Agent Registry core **GA** (Jun 18, 2026); standalone skills **Preview** |
| **API / interface** | Local filesystem (`.agents/skills/` or `~/.gemini/config/skills/`) | `aiplatform.googleapis.com` (`v1beta1`) via REST, Python (`agentplatform.Client`), Node.js, ADK (`GCPSkillRegistry`) | `agentregistry.googleapis.com` (`v1`) via Console, `gcloud agent-registry skills`, REST, Terraform |
| **Regions / scope** | Local workstation / Git repo | **3 regions:** `us-central1`, `europe-west4`, `us-east5` | Governance project (`global`, `us`, `eu`, regional); supports multi-project management boundaries |
| **Versioning & pinning** | Git commit / branch per repo (drifts if copied across repos) | Mutable `Skill` + immutable `SkillRevision` snapshots (`.../revisions/{REVISION_ID}`) | Mutable `Skill` container (`defaultRevision` pointer) + immutable `SkillRevision` + lifecycle states (`DRAFT`..`DECOMMISSIONED`) |
| **Package limits** | Local disk limits | ZIP **<= 10 MB**, unzipped **<= 500 MB**, <= 10,000 items, <= 8 levels deep, no symlinks, `SKILL.md` required | ZIP **<= 1 MB**, unzipped **<= 10 MB** (1 MB/file) when scanning enabled, <= 8 levels deep, `SKILL.md` at root |
| **Security & governance** | Git PR review only | Project-level IAM (`roles/aiplatform.user` / `roles/aiplatform.viewer`), async payload validation; Access Transparency & DRZ supported (**no CMEK, HIPAA, or VPC-SC**) | Resource-level IAM (`roles/agentregistry.*`), `FIRST_PARTY` vs `private-` publishers, **blocking security scans** (`ENABLED_BLOCKING` default) + custom Org Policy constraints |
| **Offline sandbox behavior** | Works fully offline | Requires outbound network to Agent Platform endpoints (ADK falls back to local skills if offline) | Requires network access to governance registry / gateway |

---

## 2. Skill Registry Quick Reference (Verified 2026-11-25)

- **API endpoint:** `https://{LOCATION}-aiplatform.googleapis.com/v1beta1/projects/{PROJECT_ID}/locations/{LOCATION}`
- **Core operations:**
  - `POST .../skills?skillId={SKILL_ID}` — `CreateSkill` (LRO; async payload validation)
  - `PATCH .../skills/{SKILL_ID}?updateMask=displayName,description,zippedFilesystem` — `UpdateSkill` (LRO; appends a new immutable revision)
  - `GET .../skills` — `ListSkills` (provisions Google-managed `gcp-skill-registry` on first call; appears on subsequent calls)
  - `GET .../skills/{SKILL_ID}` — `GetSkill` (metadata + latest revision payload)
  - `GET .../skills/{SKILL_ID}/revisions` — `ListSkillRevisions`
  - `GET .../skills/{SKILL_ID}/revisions/{REVISION_ID}` — `GetSkillRevision` (pinned immutable snapshot)
  - `GET .../skills:retrieve?query={QUERY}` — `RetrieveSkills` (built-in semantic vector search)
  - `DELETE .../skills/{SKILL_ID}` — `DeleteSkill` (LRO; deletes skill + all revisions; `SKILL_ID` reserved for **24 hours**; built-in `gcp-*` skills cannot be deleted)
- **ADK integration (Preview, Python v1.27.0+):** Pass `GCPSkillRegistry(project_id=..., location="us-central1")` into `SkillToolset(skills=[], registry=registry)` to equip the agent with `search_skills` (semantic discovery; auto-filters local name collisions) and `load_skill` (on-demand download + session caching).

---

## 3. Named Exam Traps (Sections 2.1 & 2.2)

1. **Trap 1 — Skill Registry vs. Agent Registry:**
   - Need a **lightweight, low-latency skill repository** with immutable revisions, larger bundles (up to 10 MB zip / 500 MB unzipped), and ADK `GCPSkillRegistry` dynamic retrieval? Choose **Skill Registry** (`aiplatform.googleapis.com` `v1beta1`).
   - Need **central enterprise governance across agents, MCP servers, endpoints, and skills**, automatic **blocking vulnerability scans** (`ENABLED_BLOCKING`), lifecycle states (`DRAFT`/`DEPRECATED`/`DECOMMISSIONED`), or **Agent Gateway / Organization Policy enforcement**? Choose **Agent Registry** (`agentregistry.googleapis.com` `v1`).
   - Note: `gcloud agent-registry skills create` targets **Agent Registry** (and auto-prefixes IDs with `private-`), NOT Skill Registry!
2. **Trap 2 — Copy-Pasting `.agents/skills/` Across 15 Repos:**
   - Copying local workspace files across multiple repositories does **not** give org-wide immutable revision pinning, semantic cross-team discovery, or central auditability. Keep repo-specific helpers in `.agents/skills/`, and promote shared multi-team compliance skills to a registry.
3. **Trap 3 — Compliance & Network Constraints:**
   - Skill Registry currently supports **Data Residency (US/EU)** and **Access Transparency**, but does **not** support **CMEK**, **HIPAA**, or **VPC-SC** (verified 2026-11-20). If a scenario demands offline sandbox execution, local filesystem skills are required.

---

## 4. Verified Pricing & Lab Cleanup (as of 2026-11-25)

- **Local skill files:** `$0.00`.
- **Skill Registry (effective September 1, 2026):**
  - **Storage:** Agent Storage at **`$0.30 / GiB-month`** (total stored data).
  - **Read API requests:** 1 Agent Compute vCPU-h (**`$0.085`**) per **3 million** reads (search, read, dynamic load).
  - **Write API requests:** 1 Agent Compute vCPU-h (**`$0.085`**) per **1 million** writes (create, update, delete).
  - **Vulnerability analysis tokens:** Billed separately under respective model SKUs.
  - **This lab's cost:** A ~2 KB zipped skill and ~10 API calls cost **effectively `$0.00`** (under a tiny fraction of a cent), with **`$0.00` idle cost** after cleanup.
- **Agent Registry standalone skills (for comparison):** Storage, discovery, and API operations are **`$0.00` Always**; vulnerability scanning is **`$0.00` through Dec 31, 2026**, then **`$8.00 / 1M input tokens`** starting Jan 1, 2027 (bypassable via `--scanning-policy=disabled`).
- **Cleanup commands:**
  ```bash
  ./publish_and_cleanup.sh cleanup
  cd ~/kestrel-lab && ./scripts/cleanup.sh --dry-run
  ```
