# Lesson 3.10 — Refactor, Optimize, Patch: A Coding Agent on Real Code

This folder contains the standalone Kestrel Couriers legacy dispatch lab, characterization and security regression test suites, deterministic `cProfile` and SHA-256 parity benchmark harness, structured coding-agent prompts, diff-review & exam-trap checklist, study notes, and cleanup helper for **Lesson 3.10: Refactor, optimize, patch: a coding agent on real code** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide **Section 2.1**).

All Antigravity CLI execution modes (`default`, `plan`, `accept-edits`, `auto`), headless flags (`-p`, `--output-format json`), native OS `--sandbox`, workspace rules (`.agents/rules/*.md`), hooks (`.agents/hooks.json`), and **CodeMender** (Preview, limited access) workflows were verified against official Google documentation on **November 26, 2026**.

## Files in this kit

- [`before/dispatch_service.py`](before/dispatch_service.py) — Legacy monolithic Kestrel dispatch module combining validation, `O(N^2)` linear scans over `customer_tiers` and `hub_rules`, pricing/formatting, an f-string SQLite query (`find_parcel_note`, vulnerable to SQL injection), and raw `os.path.join` file writes (`export_receipt`, vulnerable to relative and absolute path traversal).
- [`after/dispatch_service.py`](after/dispatch_service.py) — Refactored, optimized, and hardened version with focused helpers (`_validate_parcel`, `_index_customer_tiers`, `_index_hub_rules`, `_format_dispatch_row`), `O(1)` dictionary pre-indexing preserving first-match semantics, parameterized SQLite queries (`?` placeholder + bound tuple), and canonical `Path.resolve().is_relative_to(base_dir)` containment.
- [`tests/test_dispatch_service.py`](tests/test_dispatch_service.py) — 4 characterization tests locking observable dispatch behavior (`4/4` pass identically on both `before/` and `after/`).
- [`tests/test_security_regression.py`](tests/test_security_regression.py) — 3 exploit regression tests reproducing SQL injection (leaking restricted `KSL-9999` VIP gate note) plus relative `../` and absolute path traversal (`3/3` fail on `before/`, `3/3` pass on `after/`).
- [`benchmark.py`](benchmark.py) — Stdlib-only `cProfile` hotspot profiler (`--profile-before`) and median-of-3 performance + SHA-256 output parity verifier across `5,000` parcels × `9,000` tiers × `3,000` hubs (`sha256=4b628953b360`).
- [`prompts.md`](prompts.md) — Structured Plan → Refactor → Profile/Optimize → Security Regression/Patch prompts for Antigravity CLI (`agy`) or Claude Code on Google Cloud, plus a persistent `.agents/rules/dispatch-safety.md` invariant snippet.
- [`review-checklist.md`](review-checklist.md) — Four-step governed coding-agent loop, manual diff-review checklist, and 5 high-yield Section 2.1 exam traps.
- [`lesson-notes.md`](lesson-notes.md) — Concise study guide covering every workflow, key term, architectural decision, and exam takeaway from Lesson 3.10.
- [`cleanup.sh`](cleanup.sh) — Safe idempotent local cleanup helper (`--dry-run` and `--apply`) that removes local Python bytecode caches, re-runs all `7/7` tests against `after/`, and confirms `$0.00/hr` cloud spend.

## Prerequisites

- **Python 3.10+** (standard library only — zero `pip` packages or cloud resources required for all tests, `cProfile`, and `benchmark.py`).
- *(Optional, for live plan-mode prompt)* **Antigravity CLI (`agy`)** or **Claude Code on Google Cloud** authenticated with your project, plus `jq` for JSON formatting.

## Quick start

### 1. Inspect legacy code & lock baseline characterization tests (`before/`)

```bash
# Inspect the monolithic process_manifest_batch loop
nl -ba before/dispatch_service.py | sed -n '24,77p'

# Lock observable behavior before any refactor begins (expects 4/4 OK)
KESTREL_TARGET=before python3 -B -m unittest tests/test_dispatch_service.py -v
```

### 2. Plan the refactor in a sandbox (optional live CLI step) & verify `after/`

```bash
# Read-only plan mode inside OS sandbox (zero files modified on disk)
agy --sandbox --mode=plan -p \
  "Inspect before/dispatch_service.py and tests/test_dispatch_service.py. \
   Propose focused helper functions in 3 short bullets without editing files." \
  --output-format json | jq '{status, duration_seconds, response}'

# Inspect decomposed helpers and verify 4/4 characterization tests stay green
grep -n "^def " after/dispatch_service.py
KESTREL_TARGET=after python3 -B -m unittest tests/test_dispatch_service.py -v
```

### 3. Profile with `cProfile` & verify speedup + SHA-256 output parity

```bash
# Measure first — isolate the ~98% internal-time hotspot
python3 -B benchmark.py --profile-before

# Inspect O(N^2) nested scans vs O(1) dictionary pre-indexing
nl -ba before/dispatch_service.py | sed -n '42,58p'
nl -ba after/dispatch_service.py | sed -n '43,64p'

# Compare median runtime and confirm IDENTICAL SHA-256 output parity across 5,000 rows
python3 -B benchmark.py
```

*(Typical result on standard desktop/container CPUs: `~335–365 ms` down to `~5–9 ms` — a `35x–75x` speedup depending on CPU clock, with identical output hash `sha256=4b628953b360` verified across all `5,000` rows.)*

### 4. Reproduce exploits first, review the unified security diff, & run all `7/7` tests

```bash
# Inspect vulnerable SQLite f-string & raw os.path.join
nl -ba before/dispatch_service.py | sed -n '80,101p'

# Prove both exploits fail cleanly on before/ (expects FAILED (failures=3))
KESTREL_TARGET=before python3 -B -m unittest tests/test_security_regression.py -v

# Review the security diff hunk-by-hunk
diff -U1 -p {before,after}/dispatch_service.py | tail -n 28

# Verify all 7 characterization + security regression tests pass and parity holds
KESTREL_TARGET=after python3 -B -m unittest discover -s tests -v
python3 -B benchmark.py
```

### 5. Review the checklist & clean up (`$0.00/hr` idle)

```bash
cat review-checklist.md
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Local lab cost:** `$0.00` — every unit test, `cProfile` measurement, and `benchmark.py` run executes locally using Python's standard library alone.
- **Optional headless plan call:** Running one read-only `agy --sandbox --mode=plan -p ...` call on Vertex AI Pay As You Go costs under `$0.01` with zero persistent cloud resources created (`$0.00/hr` idle).
- Run `./cleanup.sh --apply` to remove `__pycache__` directories and confirm `7/7` passing tests.

## Official documentation (verified 2026-11-26)

- **Professional Agentic Architect Certification Exam Guide:** https://services.google.com/fh/files/misc/professional_agentic_architect_exam_guide_english.pdf
- **Antigravity CLI — Choose an execution mode:** https://antigravity.google/docs/cli/modes/
- **Antigravity CLI — Headless mode:** https://antigravity.google/docs/cli/headless/
- **Antigravity — Terminal sandbox:** https://antigravity.google/docs/sandbox/
- **Antigravity — Permissions:** https://antigravity.google/docs/permissions/
- **Antigravity — Rules & Hooks:** https://antigravity.google/docs/rules/ · https://antigravity.google/docs/hooks/
- **AI Developer Tools Overview (Gemini Enterprise):** https://docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-overview
- **CodeMender Overview & Fix/Patch Workflow (Preview, limited access):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents/codemender · https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents/codemender/fix-and-patch
