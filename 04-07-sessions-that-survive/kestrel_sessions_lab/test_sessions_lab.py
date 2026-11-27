#!/usr/bin/env python3
"""Stdlib unit tests for Lesson 4.7 Kestrel Sessions Lab starter assets.

Validates:
  1. Multi-replica InMemory failure (SessionNotFoundError on Replica B).
  2. Real local SQLite 4-table persistence (sessions, events, user_states,
     app_states), cross-replica recovery, and strict `temp:` stripping.
  3. Managed backend dry-run formatting & `get_user_state` caveat.
  4. Shell syntax (`bash -n`) and `--dry-run` safety on provisioning and
     cleanup scripts.
  5. Crisp `<= 76` character terminal output & comparison card width, plus
     zero forbidden tokens or leaks.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
REPRO_PY = LAB_DIR / "reproduce_context_loss.py"
PROVISION_SH = LAB_DIR / "provision_managed_session_engine.sh"
CLEANUP_SH = LAB_DIR / "cleanup.sh"
CARD_MD = LAB_DIR / "session-services-comparison-card.md"

FORBIDDEN_TOKENS = (
    "kestrel" + "couriers.com",
)
HEBREW_RE = re.compile(r"[\u0590-\u05FF]")


class KestrelSessionsLabTests(unittest.TestCase):
    def test_python_files_compile(self) -> None:
        for path in (REPRO_PY, Path(__file__)):
            res = subprocess.run(
                [sys.executable, "-m", "py_compile", str(path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_memory_backend_reproduces_context_loss(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "mem.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(REPRO_PY),
                    "--backend",
                    "memory",
                    "--dry-run",
                    "--json-out",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("SessionNotFoundError", res.stdout)
            self.assertIn("CONTEXT LOST", res.stdout)
            for line in res.stdout.splitlines():
                self.assertLessEqual(
                    len(line), 76, f"Line exceeds 76 chars: {line!r}"
                )
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["replica_b_error"], "SessionNotFoundError")
            self.assertFalse(data["turn2_ok"])

    def test_sqlite_backend_recovers_cross_instance_and_strips_temp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "test_kestrel.db"
            out_json = Path(tmp) / "sql.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(REPRO_PY),
                    "--backend",
                    "sqlite",
                    "--sqlite-path",
                    str(db_file),
                    "--reset-db",
                    "--dry-run",
                    "--json-out",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue(db_file.is_file())
            self.assertIn("PASS - Context survived Replica A -> B", res.stdout)
            for line in res.stdout.splitlines():
                self.assertLessEqual(
                    len(line), 76, f"Line exceeds 76 chars: {line!r}"
                )
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(data["turn2_ok"])
            self.assertFalse(data["temp_persisted"])
            self.assertEqual(
                data["recovered_state"].get("active_tracking_id"), "KC-88412"
            )
            self.assertEqual(
                data["recovered_state"].get("user:notify_channel"), "SMS"
            )
            self.assertEqual(
                data["recovered_state"].get("app:support_tier"),
                "kestrel-dispatch-v2",
            )
            self.assertEqual(
                data["sqlite_tables"],
                {"sessions": 1, "events": 4, "user_states": 1, "app_states": 1},
            )
            self.assertEqual(data["get_user_state"], {"notify_channel": "SMS"})

    def test_managed_backend_dry_run_formatting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "managed.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(REPRO_PY),
                    "--backend",
                    "managed",
                    "--dry-run",
                    "--json-out",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("PASS - Context survived Replica A -> B", res.stdout)
            for line in res.stdout.splitlines():
                self.assertLessEqual(
                    len(line), 76, f"Line exceeds 76 chars: {line!r}"
                )
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(data["turn2_ok"])
            self.assertFalse(data["temp_persisted"])
            self.assertEqual(data["get_user_state"], "NotImplementedError")

    def test_shell_scripts_syntax_and_dry_run(self) -> None:
        for sh in (PROVISION_SH, CLEANUP_SH):
            chk = subprocess.run(
                ["bash", "-n", str(sh)], capture_output=True, text=True
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)
            dry = subprocess.run(
                ["bash", str(sh), "--dry-run"],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("$0.00/hr", dry.stdout)

    def test_comparison_card_traps_width_and_hygiene(self) -> None:
        card_text = CARD_MD.read_text(encoding="utf-8")
        for idx in (1, 2, 3, 4):
            self.assertIn(f"TRAP {idx}", card_text)
        for line in card_text.splitlines():
            if not line.startswith("|"):
                self.assertLessEqual(
                    len(line), 76, f"Card line exceeds 76 chars: {line!r}"
                )
        for path in (REPRO_PY, PROVISION_SH, CLEANUP_SH, CARD_MD, Path(__file__)):
            txt = path.read_text(encoding="utf-8")
            low = txt.lower()
            for tok in FORBIDDEN_TOKENS:
                self.assertNotIn(tok, low, f"Forbidden token in {path.name}")
            self.assertIsNone(
                HEBREW_RE.search(txt), f"Hebrew text found in {path.name}"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
