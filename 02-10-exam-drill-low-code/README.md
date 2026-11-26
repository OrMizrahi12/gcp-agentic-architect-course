# Module 2 · Lesson 2.10 — Exam Drill: Low-Code Decisions

Interactive terminal drill and verified study card for **Google Cloud Certified Professional Agentic Architect — Exam Guide Section 1** (`1.1`, `1.2`).

## Included Files

- `section1_drill.py` — Standalone Python 3 interactive terminal drill (zero external dependencies) covering 5 original Section 1 exam scenarios, step-by-step constraint isolation, distractor elimination across all 15 wrong options, verified answers, and the 5-trap summary scorecard.
- `section1-drill-key.md` — Complete written study card with the Section 1 decision tree (Workflow Builder vs CX Agent Studio vs Flow-based agents vs Custom ADK code), all five named Section 1 exam traps, every question's full elimination rubric, and official Google Cloud documentation links.

## Quick Start

Run the interactive drill in your terminal (Python 3.10+):

```bash
python3 section1_drill.py
```

### Controls

- `Enter` / `Space` — Reveal the deciding constraint, eliminate wrong options one by one, and verify the answer
- `b` — Step backward
- `1`–`5` — Jump directly to Questions 1–5
- `s` — Open the `5 / 5 VERIFIED` scorecard
- `q` — Exit

### Useful Flags

```bash
# Print the completed 5-trap scorecard directly
python3 section1_drill.py --scorecard

# Print the verified solution frame for a single question (1-5)
python3 section1_drill.py --question 3

# Non-interactive automated preview
python3 section1_drill.py --auto-preview --delay 0.8
```

## Five Named Section 1 Exam Traps Covered

1. **Trap 1:** Pages, transition routes, and event handlers belong to CX Agent Studio flow-based agents, not Workflow Builder.
2. **Trap 2:** Workflow Builder Knowledge uploads cap at 100 files / 20 MB per file / 800,000 combined tokens with no per-document ACL enforcement — use an ACL-enabled Agent Search data store (`acl_info`) for large or permission-restricted libraries.
3. **Trap 3:** `Search For Data` toggles per action, while `Add Or Update Data` is a connector-level all-or-nothing toggle; mutative actions require supporting search actions (otherwise runs fail with `ENTITY_NOT_FOUND`) and pause for human review.
4. **Trap 4:** Gemini Enterprise licences are scoped per Google Cloud project and per location (`Procure -> Distribute -> Assign`).
5. **Trap 5:** Federated connectors send live queries directly to third-party backends with zero Google Cloud copy (enforcing real-time permissions), while Agent Search Layout Parser with table and image annotation handles scanned PDFs with dense tables and embedded diagrams.
