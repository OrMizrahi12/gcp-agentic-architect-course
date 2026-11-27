#!/usr/bin/env python3
"""Standalone verification suite for Extra Simulation 1 (Lesson X.2).

Verifies:
1. Canonical 60-question dataset (sim1_questions.json):
   - Exactly 60 questions (SIM1-Q01..SIM1-Q60), 4 parts x 15 questions.
   - Official Exam Guide section weighting (8, 10, 20, 13, 9) and
     interleaved sections across every part (zero adjacent duplicates).
   - Realistic format mix (52-54 single-select A-D, 6-8 multi2 A-E).
   - Balanced single-select answer letters (A-D each 11-16; max 2 consecutive).
   - 60 unique fictional enterprise companies (zero repeats).
   - Schema completeness, valid lesson_to_review format, verified_date
     == 2026-11-26, real official https:// doc URLs, and freshness checks.
2. Internal pairwise deduplication across all 60 simulation scenarios.
3. Course-page quiz CSV export (sim1-course-quiz.csv) parses cleanly
   with 60 synchronized rows covering right + every wrong option.
4. Printable learner answer key (sim1-answer-key.md) covers all 60
   questions across Parts 1-4 with doc links, dates, and review lessons.
5. 1080p terminal presentation player (sim1_presenter.py):
   - py_compile passes cleanly.
   - Cursor hide/restore in try/finally across all display modes.
   - All 180 question frames (60 x 3 phases) + 8 part frames fit strictly
     <= 76 visible columns x <= 24 rows (--check-layout + direct checks).
   - CLI smoke tests for --part, --question, and --phase flags.
"""

from __future__ import annotations

import csv
import json
import py_compile
import re
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
JSON_PATH = KIT_DIR / "sim1_questions.json"
KEY_PATH = KIT_DIR / "sim1-answer-key.md"
CSV_PATH = KIT_DIR / "sim1-course-quiz.csv"
PRESENTER_PATH = KIT_DIR / "sim1_presenter.py"

if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))

import sim1_presenter as presenter  # noqa: E402

EXPECTED_SECTION_WEIGHTS: dict[int, int] = {1: 8, 2: 10, 3: 20, 4: 13, 5: 9}
VALID_BULLETS: dict[int, set[str]] = {
    1: {"1.1", "1.2"},
    2: {"2.1", "2.2"},
    3: {"3.1", "3.2", "3.3"},
    4: {"4.1", "4.2"},
    5: {"5.1", "5.2"},
}
APPROVED_DOC_HOSTS: tuple[str, ...] = (
    "https://docs.cloud.google.com/",
    "https://adk.dev/",
    "https://antigravity.google/",
    "https://a2a-protocol.org/",
    "https://modelcontextprotocol.io/",
    "https://code.claude.com/",
)
BANNED_IN_CORRECT: tuple[str, ...] = (
    "gemini-2.5-",
    "groundedness",
    "runner(plugins=",
    "--trace_to_cloud",
    "humaninputnode",
    "agentnode",
    "thinking_budget",
)
LESSON_ID_RE = re.compile(r"^L(?:[1-9]|10)\.\d+$")

STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "a", "an", "and", "or", "to", "in", "of", "on", "for", "with",
        "is", "are", "be", "as", "by", "at", "from", "that", "this", "it",
        "its", "you", "your", "what", "which", "should", "do", "two", "choose",
        "make", "take", "must", "need", "needs", "wants", "runs", "using",
        "use", "uses", "only", "not", "no", "all", "per", "via", "can",
        "cannot", "new", "their", "they", "while", "when", "where", "how",
        "why", "also", "both", "each", "one", "three", "four", "after",
        "before", "over", "under", "into", "out", "up", "but", "so", "if",
        "any", "has", "have", "had", "will", "still", "now", "does",
    }
)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9_/-]{2,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def _bigrams(text: str) -> set[tuple[str, str]]:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]
    return set(zip(words, words[1:]))


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a | b) else 0.0


class TestExtraSimulation1Bank(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bank = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        cls.questions = cls.bank["questions"]

    def test_01_counts_parts_weights_and_interleaving(self) -> None:
        self.assertEqual(len(self.questions), 60)
        self.assertEqual(self.bank["total_questions"], 60)
        self.assertEqual(self.bank["parts"], 4)
        self.assertEqual(self.bank["questions_per_part"], 15)
        self.assertEqual(self.bank["verified_date"], "2026-11-26")

        for idx, q in enumerate(self.questions, 1):
            self.assertEqual(q["id"], f"SIM1-Q{idx:02d}")
            expected_part = ((idx - 1) // 15) + 1
            self.assertEqual(q["part"], expected_part, f"{q['id']} wrong part")

        part_counts = Counter(q["part"] for q in self.questions)
        self.assertEqual(dict(part_counts), {1: 15, 2: 15, 3: 15, 4: 15})

        sec_counts = Counter(q["exam_section"] for q in self.questions)
        self.assertEqual(dict(sec_counts), EXPECTED_SECTION_WEIGHTS)
        self.assertEqual(sum(sec_counts.values()), 60)

        for part in range(1, 5):
            pqs = [q for q in self.questions if q["part"] == part]
            self.assertEqual(
                {q["exam_section"] for q in pqs},
                {1, 2, 3, 4, 5},
                f"Part {part} missing exam sections",
            )
        for i in range(1, len(self.questions)):
            self.assertNotEqual(
                self.questions[i]["exam_section"],
                self.questions[i - 1]["exam_section"],
                f"Adjacent same section at {self.questions[i-1]['id']} and {self.questions[i]['id']}",
            )

    def test_02_format_mix_letter_balance_and_company_diversity(self) -> None:
        singles = [q for q in self.questions if q["type"] == "single"]
        multi2s = [q for q in self.questions if q["type"] == "multi2"]
        self.assertEqual(len(singles) + len(multi2s), 60)
        self.assertGreaterEqual(len(singles), 52)
        self.assertLessEqual(len(singles), 54)
        self.assertGreaterEqual(len(multi2s), 6)
        self.assertLessEqual(len(multi2s), 8)

        letter_counts = Counter(q["correct"][0] for q in singles)
        self.assertEqual(set(letter_counts.keys()), {"A", "B", "C", "D"})
        for letter, count in letter_counts.items():
            self.assertGreaterEqual(count, 11, f"Letter {letter} too low: {count}")
            self.assertLessEqual(count, 16, f"Letter {letter} too high: {count}")

        consec = 1
        max_consec = 1
        for i in range(1, len(singles)):
            if singles[i]["correct"][0] == singles[i - 1]["correct"][0]:
                consec += 1
                max_consec = max(max_consec, consec)
            else:
                consec = 1
        self.assertLessEqual(max_consec, 2, f"Max consecutive letter run {max_consec} > 2")

        companies = [q["company"].strip() for q in self.questions]
        self.assertEqual(len(set(c.lower() for c in companies)), 60)

    def test_03_schema_completeness_urls_lessons_and_freshness(self) -> None:
        required_keys = {
            "id", "part", "exam_section", "guide_bullet", "lesson_to_review",
            "type", "company", "stem", "options", "correct",
            "deciding_constraint", "why_correct", "why_wrong",
            "official_doc_url", "verified_date",
        }
        for q in self.questions:
            self.assertEqual(set(q.keys()), required_keys, f"Schema mismatch on {q['id']}")
            self.assertIn(q["guide_bullet"], VALID_BULLETS[q["exam_section"]], q["id"])
            self.assertRegex(q["lesson_to_review"], LESSON_ID_RE, f"Invalid lesson on {q['id']}")
            self.assertEqual(q["verified_date"], "2026-11-26", q["id"])

            url = q["official_doc_url"]
            self.assertTrue(
                url.startswith("https://") and any(url.startswith(h) for h in APPROVED_DOC_HOSTS),
                f"Unapproved or non-https URL on {q['id']}: {url}",
            )

            opts = q["options"]
            corr = q["correct"]
            if q["type"] == "single":
                self.assertEqual(list(opts.keys()), ["A", "B", "C", "D"], q["id"])
                self.assertEqual(len(corr), 1, q["id"])
            else:
                self.assertEqual(list(opts.keys()), ["A", "B", "C", "D", "E"], q["id"])
                self.assertEqual(len(corr), 2, q["id"])
                self.assertEqual(corr, sorted(corr), q["id"])
                self.assertIn("TWO", q["stem"], f"multi2 stem missing TWO cue: {q['id']}")

            for c in corr:
                self.assertIn(c, opts, q["id"])
                low = opts[c].lower()
                for banned in BANNED_IN_CORRECT:
                    self.assertNotIn(
                        banned,
                        low,
                        f"Freshness failure on {q['id']} correct {c}: contains {banned!r}",
                    )

            expected_wrong = set(opts.keys()) - set(corr)
            self.assertEqual(set(q["why_wrong"].keys()), expected_wrong, q["id"])
            for w_letter, w_reason in q["why_wrong"].items():
                self.assertGreaterEqual(
                    len(w_reason.strip()), 30, f"Short why_wrong on {q['id']} {w_letter}"
                )

            self.assertGreaterEqual(len(q["stem"].strip()), 120, q["id"])
            self.assertGreaterEqual(len(q["deciding_constraint"].strip()), 35, q["id"])
            self.assertGreaterEqual(len(q["why_correct"].strip()), 80, q["id"])

    def test_04_internal_deduplication(self) -> None:
        for i in range(len(self.questions)):
            ti = _tokens(self.questions[i]["stem"])
            bi = _bigrams(self.questions[i]["stem"])
            for j in range(i + 1, len(self.questions)):
                tj = _jaccard(ti, _tokens(self.questions[j]["stem"]))
                bj = _jaccard(bi, _bigrams(self.questions[j]["stem"]))
                self.assertLess(
                    tj, 0.25,
                    f"Internal token overlap ({tj:.3f}) between {self.questions[i]['id']} and {self.questions[j]['id']}",
                )
                self.assertLess(
                    bj, 0.12,
                    f"Internal bigram overlap ({bj:.3f}) between {self.questions[i]['id']} and {self.questions[j]['id']}",
                )

    def test_05_csv_export_integrity(self) -> None:
        self.assertTrue(CSV_PATH.is_file())
        with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 60)

        for q, row in zip(self.questions, rows):
            self.assertEqual(row["Question ID"], q["id"])
            self.assertEqual(row["Part"], f"Part {q['part']}")
            self.assertEqual(row["Guide Bullet"], q["guide_bullet"])
            self.assertEqual(row["Lesson to Review"], q["lesson_to_review"])
            self.assertEqual(row["Question"], q["stem"])
            self.assertEqual(row["Option A"], q["options"]["A"])
            self.assertEqual(row["Option B"], q["options"]["B"])
            self.assertEqual(row["Option C"], q["options"]["C"])
            self.assertEqual(row["Option D"], q["options"]["D"])
            self.assertEqual(row["Option E"], q["options"].get("E", ""))
            self.assertEqual(row["Correct Answer(s)"], ", ".join(q["correct"]))
            self.assertEqual(row["Official Doc URL"], q["official_doc_url"])
            self.assertEqual(row["Verified Date"], "2026-11-26")
            expl = row["Explanation"]
            self.assertIn(q["why_correct"], expl)
            for w_letter, w_reason in q["why_wrong"].items():
                self.assertIn(f"{w_letter} is wrong:", expl)
                self.assertIn(w_reason, expl)

    def test_06_answer_key_markdown_completeness(self) -> None:
        self.assertTrue(KEY_PATH.is_file())
        txt = KEY_PATH.read_text(encoding="utf-8")
        for part in range(1, 5):
            self.assertIn(f"## Part {part} Detailed Answer Key", txt)
        for q in self.questions:
            self.assertIn(f"### {q['id']} —", txt)
            self.assertIn(q["official_doc_url"], txt)
            self.assertIn(q["lesson_to_review"], txt)
            self.assertIn(q["verified_date"], txt)

    def test_07_presenter_compile_cursor_and_188_frame_layout(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            py_compile.compile(str(PRESENTER_PATH), cfile=str(Path(td) / "p.pyc"), doraise=True)
            py_compile.compile(str(Path(__file__).resolve()), cfile=str(Path(td) / "t.pyc"), doraise=True)

        src = PRESENTER_PATH.read_text(encoding="utf-8")
        self.assertIn(r"\x1b[?25l", src)
        self.assertIn(r"\x1b[?25h", src)
        for fn_name in ("def run_interactive", "def run_auto_preview", "def run_single_frame"):
            fn_idx = src.index(fn_name)
            hide_idx = src.index("HIDE_CURSOR", fn_idx)
            finally_idx = src.index("finally:", hide_idx)
            show_idx = src.index("SHOW_CURSOR", finally_idx)
            self.assertGreater(finally_idx, hide_idx)
            self.assertGreater(show_idx, finally_idx)

        q_frames, total_frames, max_w, max_h = presenter.check_all_frames(self.bank)
        self.assertEqual(q_frames, 180)
        self.assertEqual(total_frames, 188)
        self.assertLessEqual(max_w, 76)
        self.assertLessEqual(max_h, 24)

        proc = subprocess.run(
            [sys.executable, "-B", str(PRESENTER_PATH), "--check-layout"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("LAYOUT CHECK PASS: 180 question frames (188 total)", proc.stdout)

        smoke_cmds = (
            ["--part", "1", "--phase", "intro", "--no-clear"],
            ["--part", "4", "--phase", "summary", "--no-clear"],
            ["--question", "Q01", "--phase", "stem", "--no-clear"],
            ["--question", "Q05", "--phase", "timer", "--timer-secs", "10", "--no-clear"],
            ["--question", "Q60", "--phase", "reveal", "--no-clear"],
        )
        for cli_args in smoke_cmds:
            p = subprocess.run(
                [sys.executable, "-B", str(PRESENTER_PATH), *cli_args],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = p.stdout.splitlines()
            self.assertGreaterEqual(len(lines), 10)
            self.assertLessEqual(len(lines), 24)
            for ln in lines:
                self.assertLessEqual(presenter.visible_len(ln), 76)


if __name__ == "__main__":
    unittest.main(verbosity=2)
