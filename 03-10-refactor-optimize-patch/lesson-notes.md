# Lesson 3.10 Study Notes — Refactor, Optimize, Patch: A Coding Agent on Real Code

**Course:** Google Cloud Certified Professional Agentic Architect  
**Module:** Module 3 — Coding Agents, Skills, MCP & Sandboxes  
**Exam Guide Mapping:** Section 2.1 (*Using coding agents to refactor source code, optimize execution runtimes, and patch application-layer vulnerabilities*)  
**Docs Verified:** November 26, 2026

---

## 1. The Four-Step Governed Coding-Agent Loop

Whether you use **Antigravity CLI (`agy`)** or **Claude Code on Google Cloud**, production maintenance follows one review-first sequence:

1. **Baseline & Tests (LOCK):** Write or run characterization tests against the legacy module first, capture `cProfile` and benchmark timings before optimizing, and write a failing exploit test before patching any vulnerability.
2. **Plan & Sandbox (ISOLATE):** Start inside an isolated boundary (`--sandbox` locally, or **Cloud Workstations** / **Agent Sandbox on GKE** for centralized enterprise control) in read-only `--mode=plan` (`Shift+Tab` cycles modes interactively) so the agent maps edits without writing to disk or touching `.env` / `~/.ssh`.
3. **Scoped Agent Edit (EDIT):** Keep `default` (`request-review`) mode for billing math, performance changes, and security patches so every hunk pauses for explicit inline diff approval rather than auto-merging via `accept-edits`, `-y`, or `auto`.
4. **Measure & Human Diff Review (VERIFY):** Re-run the full characterization + security regression suite (`7/7` green), prove identical output parity (`sha256=4b628953b360`) alongside measured speedup, manually inspect every diff hunk, and codify recurring guardrails in `.agents/rules/*.md`.

---

## 2. Three Real-World Workflows Covered in `kestrel-refactor-lab`

### Workflow A — Refactor Behind Characterization Tests
- **Problem:** `before/dispatch_service.py` packs parcel validation, linear tier lookup, linear hub lookup, pricing math, and row formatting into one monolithic `process_manifest_batch` loop.
- **Guardrail:** Run `tests/test_dispatch_service.py` (`4/4` OK) against `before/` first, then plan decomposition with `agy --sandbox --mode=plan -p ... --output-format json | jq`.
- **Result:** Clean helpers (`_validate_parcel`, `_index_customer_tiers`, `_index_hub_rules`, `_format_dispatch_row`) preserve public signatures and keep `4/4` tests green with zero behavioral drift.
- **Architectural decision:** Stay in `default` (`request-review`) mode inside `--sandbox` rather than `accept-edits` or `auto` because edits touch customer billing math and deserve explicit inline diff approval before disk writes.

### Workflow B — Profile First, Then Optimize with Output Parity
- **Problem:** Guessing at syntax tweaks wastes time and risks subtle drift.
- **Measurement (`cProfile`):** `python3 -B benchmark.py --profile-before` isolates `process_manifest_batch` at **~98% of internal time** (`85,002` function calls) caused by nested `for` loops scanning `customer_tiers` and `hub_rules` per parcel — `O(N^2)` quadratic growth.
- **Fix:** `_index_customer_tiers` and `_index_hub_rules` build Python dictionaries once up front while checking `if key not in index:` to preserve exact **first-match semantics**, reducing complexity from `O(N^2)` to `O(N)`.
- **Verification:** `python3 -B benchmark.py` proves massive speedup across `5,000` parcels × `9,000` tiers × `3,000` hubs (e.g., `364.75 ms -> 4.89 ms` = `74.5x` on desktop CPU; scales by CPU) AND confirms `Parity: IDENTICAL` (`sha256=4b628953b360`).

### Workflow C — Reproduce Exploits First, Patch, & Review Every Diff Hunk
- **SQL Injection (`find_parcel_note`):**
  - *Before:* f-string interpolation `f"WHERE tracking_id = '{tracking_id}'"` lets `"KSL-1042' OR '1'='1"` leak `KSL-9999` (`RESTRICTED: VIP vault gate code 8841`).
  - *After:* Parameterized query `"SELECT tracking_id, note FROM parcel_notes WHERE tracking_id = ?"` with bound tuple `(tracking_id,)` so SQLite treats user input purely as data.
- **Path Traversal (`export_receipt`):**
  - *Before:* Raw `os.path.join(export_dir, receipt_name)` lets `../escaped_secret.txt` and absolute paths write outside `export_dir`.
  - *After:* Rejects empty names or `/` / `\` separators, resolves canonical paths with `base_dir = Path(export_dir).resolve()` and `target = (base_dir / receipt_name).resolve()`, and enforces `target != base_dir` and `target.is_relative_to(base_dir)` before writing.
- **Persistence & Enterprise Governance:**
  - Save these invariants in `.agents/rules/dispatch-safety.md` (`trigger: always_on`) so future coding-agent sessions enforce them automatically.
  - **CodeMender (Preview, limited sales-gated access):** Follows the exact same disciplined model on Google Cloud — `cm fix FINDING_ID` validates candidate patches in a local sandbox against build/tests and the verified PoC exploit, then prompts the developer for diff confirmation before writing to the workspace.

---

## 3. Key Terms

| Term | Definition |
|---|---|
| **Characterization test** | A regression test written against existing legacy code to lock observable behavior before any refactor begins so accidental drift fails loudly. |
| **Runtime hotspot** | The measured function or loop dominating profiler execution time, giving the coding agent a data-backed optimization target. |
| **Security regression test** | An automated test that reproduces an exploit payload first so it fails on vulnerable code and stays green after the patch. |

---

## 4. Five Recurring Section 2.1 Exam Traps

1. **Refactoring before writing tests:** Touching legacy code without characterization tests hides silent regressions with no behavioral baseline.
2. **Optimizing by guessing:** Skipping `cProfile`/benchmarks and SHA-256 output parity checks leads to premature micro-tweaks or silently wrong outputs.
3. **Auto-merging security patches (`-y` / `auto`):** Security fixes require a failing exploit test first and manual hunk-by-hunk diff review in `default` mode (`auto` is also unavailable on business/enterprise accounts).
4. **Running on untrusted repos without a sandbox:** Always enable `--sandbox` locally, and choose **Cloud Workstations** or **Agent Sandbox on GKE** when teams need centralized enterprise isolation.
5. **Assuming CodeMender skips human diff review:** Even in Preview, CodeMender validates patches against your build and PoC inside a local sandbox and still prompts for developer confirmation before applying diffs.

---

## 5. Self-Check Recall Question

**Question:** If an exam scenario asks how to use a coding agent to optimize a slow service and patch a SQL injection flaw safely, what must happen *before* the agent edits any source file?  
**Answer:** Lock existing behavior with characterization tests, profile the runtime hotspot (`cProfile`/benchmark), add a failing security exploit regression test, and start in `--mode=plan` inside a sandbox.
