# Architect Diff-Review Checklist & Section 2.1 Exam Traps

## 1. Four-Step Governed Coding-Agent Loop

1. Baseline & Tests  : Lock behavior with characterization tests;
                       record cProfile & benchmark times first.
2. Plan & Sandbox    : Run `--sandbox --mode=plan` so the agent maps
                       edits without writing files or reading `.env`.
3. Agent Edit        : Apply small diffs in `default` review mode;
                       write failing exploit tests before patching.
4. Measure & Review  : Verify tests pass, confirm SHA-256 parity and
                       speedup, and review every diff hunk manually.

## 2. Diff-Review Checklist (Before Approving Any Patch)

- [ ] Public signatures & error types stayed intact (no silent drift).
- [ ] Optimization kept first-match semantics and same SHA-256 output.
- [ ] Parameterized SQL (`?`) fully replaced f-string interpolation.
- [ ] Path check uses `Path.resolve().is_relative_to(base_dir)`
      (never raw string `startswith` checks).
- [ ] Zero extra deps, zero weakened assertions, zero skipped tests.

## 3. High-Yield Section 2.1 Exam Traps

Trap 1: Refactor legacy code first, then write tests afterward.
  Fix : Lock behavior with characterization tests BEFORE refactoring.

Trap 2: Ask the agent to optimize code without profiling first.
  Fix : Run cProfile/benchmarks first, fix the O(N^2) hotspot, then
        verify identical output parity and measured speedup.

Trap 3: Auto-merge agent security patches via -y or auto mode.
  Fix : Write a failing exploit test first, patch inside a sandbox,
        and review every diff hunk manually in default mode.

Trap 4: Run coding agents on untrusted repos without a sandbox.
  Fix : Enable --sandbox locally, or Cloud Workstations / GKE Agent
        Sandbox for centralized enterprise isolation.

Trap 5: Assume CodeMender auto-patches without human diff review.
  Fix : CodeMender (Preview, limited access) validates patches in a
        local sandbox against PoC + tests, then prompts diff review.
