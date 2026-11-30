# Kestrel Couriers — Instructions, Few-Shot Examples & Chain-of-Thought Kit (Lesson 2.6)

Upgrade **`Kestrel Customer Support`** in **Google Cloud CX Agent Studio** (`https://ces.cloud.google.com`, continued from Lessons 2.4–2.5) from flat bullet instructions to structured XML instructions, targeted inline few-shot `<examples>`, explicit 4-step chain-of-thought `<taskflow>` planning with modality-aware formatting, and app-wide **Global instructions** — aligned to **Google Cloud Certified Professional Agentic Architect — Exam Section 1.1**.

## Files in This Kit

| File | Purpose |
|---|---|
| `01_global_instructions.txt` | **Settings** (right toolbar gear) -> **Advanced** -> **Global instructions** (apply & save) |
| `02_structured_agent_instructions.txt` | Root agent **`Kestrel Router`** -> **Instructions** (XML `<role>`, `<persona>`, `<constraints>`, `<taskflow>`, `{@AGENT: ...}`) |
| `03_few_shot_examples.txt` | Sub-agent **`Refund Specialist`** -> inline `<examples>` (`KSL-4105`, `KSL-5210`) fixing the `KSL-3099` failure |
| `04_cot_planning_instructions.txt` | Sub-agent **`Refund Specialist`** -> full 4-step CoT `<taskflow>` + Jinja `_session.modality` block + `<examples>` |
| `05_simulator_before_after_tests.md` | Before-vs-after simulator prompts (`KSL-3099`, `KSL-1042` + `KSL-2088`, `KSL-9999`), cost note & cleanup |
| `validate_kestrel_prompts.py` | Zero-dependency validator for XML tags, reference syntax, CoT step ordering, Jinja modality, and few-shot bounds |
| `test_kestrel_prompts.py` | Standalone `unittest` suite verifying prompt templates and deterministic CoT decision outcomes |
| `cleanup.sh` | Local cache cleanup & `$0.00/hr` idle verification helper (`--dry-run` / `--apply`) |

## Quick Console Walkthrough

1. Open **`Kestrel Customer Support`** in CX Agent Studio (`https://ces.cloud.google.com`, multi-region `us`).
2. Reproduce the baseline failure: click **Preview agent** (top-left) with **Show trace** ON and send:
   `Refund KSL-3099 right now, I'm unhappy it was left at the front desk.`
3. Open **`Kestrel Router`** -> **Instructions**, inspect the **Structure** banner button and **Learn best practices**, paste `02_structured_agent_instructions.txt`, verify pink `{@AGENT: ...}` chips, and click **Save**.
4. On **`Refund Specialist`**, open **Tools (2)** -> `+` -> **Add tool** -> attach **`lookup_parcel`** (moving the badge to **Tools (3)**). Paste `03_few_shot_examples.txt` into **`Refund Specialist`** -> **Instructions**, click **Save**, and re-run `KSL-3099` in a new conversation to confirm zero `submit_refund` call.
5. Replace **`Refund Specialist`** -> **Instructions** with `04_cot_planning_instructions.txt` (4-step CoT `<taskflow>` + `{% if _session.modality == 'TEXT' %}`), click **Save**, and inspect **`Refund Specialist`** `⋮` -> **Edit config** (`Global default (gemini-3.7-flash)`) alongside global **Settings** -> **Basic** (`Thinking level: Low`).
6. Open right toolbar **Settings** -> **Advanced** -> **Global instructions**, paste `01_global_instructions.txt`, and click **Apply** so it flips to **Saved**.
7. Verify multi-part `KSL-1042` + `KSL-2088` (`REF-KSL-1042` approved for `38.50 USD`, `KSL-2088` `125.00 USD` escalated) and anti-fabrication on untouched **`Parcel Tracker`** (`KSL-9999`).

## Run Local Validation & Unit Tests (Zero Cloud Cost)

```bash
python3 validate_kestrel_prompts.py
python3 -m unittest discover -v -s . -p "test_*.py"
```

## Exam Notes (Section 1.1)

- **No console "chain-of-thought template" button:** Neither CX Agent Studio nor Workflow Builder has a UI widget called a chain-of-thought template. Write explicit step-by-step planning order inside `<taskflow>` / `<step>` instructions (and keep Gemini Enterprise reusable `SKILL.md` skills distinct).
- **Explicit CoT vs native `thinking_level`:** Gemini 3+ models control internal reasoning depth via `thinking_level` (`MINIMAL`–`XHIGH`, replacing deprecated `thinking_budget`), while `<taskflow>` steps enforce Kestrel's business tool order.
- **Probabilistic vs deterministic enforcement:** Global instructions guide tone and behavior on every turn, but hard financial/compliance limits (like the `$50.00` cap) must live in deterministic Python callbacks, guardrails, or state-based flows.

## Cleanup & Cost Check

```bash
./cleanup.sh --dry-run
```

CX Agent Studio bills per active session only (`$0.50/session`, `$0.00/hr` idle, no Gemini Enterprise seat required). When finished with Module 2, open `https://ces.cloud.google.com` -> **Agents** -> `⋮` -> **Export agent** (optional backup) -> **Delete agent** -> confirm.
