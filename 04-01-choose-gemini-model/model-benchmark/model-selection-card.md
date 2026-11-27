# Lesson 4.1 Exam Card: Gemini Model Tiers, Thinking & Context
Verified live on Google Cloud docs: 2026-11-26 (Exam Section 3.1)

## 1. Current GA Gemini Model Tiers (Global PAYG / 1M tokens)

| Model ID              | Tier      | In / Out*  | Thinking Levels       |
|-----------------------|-----------|------------|-----------------------|
| gemini-3.1-flash-lite | UltraLite | $0.25/$1.5 | MIN*,LOW,MED,HIGH     |
| gemini-3.5-flash-lite | Fast/Lite | $0.30/$2.5 | MIN*,LOW,MED,HIGH     |
| gemini-3.8-flash      | Workhorse | $0.75/$3.75| LOW,MED*,HIGH (no MIN)|
| gemini-4-hydrogen     | G4 Speed  | $1.50/$7.5 | LOW,MED,HIGH*,XHIGH   |
| gemini-4-argon        | Frontier  | $2.00/$10  | LOW,MED*,HIGH         |
| gemini-4-neon**       | Frontier  | $3.00/$15  | LOW,MED,HIGH*,XHIGH   |

Notes:
- *Default thinking level marked with `*`. Thinking tokens bill as OUTPUT.
- Intro promo: 3.8-flash $0.75/$3.75 thru Dec 31 -> $1.50/$7.50 Jan 1, 2027.
- Intro promo: 4-argon $2/$10 thru Nov 30 -> $4/$20 Dec 1, 2026.
- **4-neon & 4-carbon: verified enterprise customers; 4-argon is public GA.
- Retired Oct 20, 2026: gemini-2.5-pro / 2.5-flash / 2.5-flash-lite.
- Retiring Jan 28, 2027: gemini-3.6-flash & 3.7-flash (-> 4-hydrogen).

## 2. Context Windows & Caching Matrix

| Feature          | Gemini 3.x GA         | Gemini 4 GA (Argon/H2/Neon)|
|------------------|-----------------------|----------------------------|
| Context / Output | 1M in / 65K out       | Unified 1M (in + out)      |
| Implicit cache   | 90% off (in-mem; 3.8  | 95% off (in-mem + durable  |
|                  | adds durable), $0/hr  | ON by default), $0/hr      |
| Implicit min tok | 4,096 (3.8F: 6,144)   | 4,096 tokens               |
| Explicit cache   | YES (90% off, >=4,096)| NO (implicit only today*)  |
| Explicit storage | $1.00/1M tok-hr Flash | N/A (*TTL ctl Jan 12, 2027)|
|                  | ($4.50/1M Pro)        |                            |

- Long-context cliff: gemini-3.1-pro-preview jumps >200K input ($2->$4 in,
  $12->$18 out) on ALL tokens in that request.
- Explicit cache rules: default TTL 60 min (min 1 min); never re-send
  system_instruction, tools, or tool_config when cached_content is set.
- Endpoints: global = base price & fewer 429s; non-global (us/eu/region)
  adds +10% inference. CMEK, tuning & RAG corpora need regional endpoints.

## 3. SDK Environment & Billing Essentials

- export GOOGLE_GENAI_USE_ENTERPRISE=True  # formerly ..._USE_VERTEXAI
- export GOOGLE_CLOUD_PROJECT="kestrel-paa-lab"
- export GOOGLE_CLOUD_LOCATION="global"
- $300 Free Trial excludes Agent Platform / Gemini for accounts created or
  upgraded on/after Nov 16, 2026 -> paid billing required (<$0.02 lab run).

## 4. Named Section 3.1 Exam Traps

TRAP 1 - thinking_budget vs thinking_level:
  Gemini 2.5 used thinking_budget. Gemini 3+ uses thinking_level. Sending
  thinking_budget to Gemini 4, or MINIMAL to 3.8-flash/Gemini 4 -> HTTP 400.

TRAP 2 - Thinking tokens bill at OUTPUT token rates (5x-8x input):
  Leaving HIGH thinking on high-volume triage/extraction inflates latency
  and cost; route simple steps to 3.5-flash-lite at MINIMAL (or LOW), and
  bump 3.5-flash-lite to MEDIUM/HIGH when used as an autonomous subagent.

TRAP 3 - Explicit cache storage waste & Gemini 4 mismatch:
  Explicit caches bill hourly storage ($1-$4.50/1M tok-hr) even when idle.
  Low-reuse prompts lose money vs free implicit caching, and Gemini 4 models
  reject explicit caches because 95% durable implicit caching is built in.

TRAP 4 - Global endpoint vs CMEK/residency & retired Gemini 2.5 IDs:
  Global gives best availability & base rates, NOT ML data residency or
  CMEK (use us/eu or single region at +10%). Never pick retired 2.5 IDs.
