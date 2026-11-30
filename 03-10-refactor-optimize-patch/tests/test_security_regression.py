"""Security regression tests proving exploits fail before and pass after.

Run against before/ (fails, proving vulnerabilities exist):
  KESTREL_TARGET=before python3 -m unittest tests/test_security_regression.py
Run against after/ (passes, proving patches neutralize both exploits):
  KESTREL_TARGET=after python3 -m unittest tests/test_security_regression.py
"""

from __future__ import annotations

import importlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path


def _load_service():
    target = os.environ.get("KESTREL_TARGET", "before").strip().lower()
    if target not in ("before", "after"):
        raise ValueError(f"Unsupported KESTREL_TARGET: {target!r}")
    return importlib.import_module(f"{target}.dispatch_service")


class TestSecurityRegression(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = _load_service()

    def test_sql_injection_blocked_in_note_lookup(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE parcel_notes (tracking_id TEXT, note TEXT)"
        )
        conn.executemany(
            "INSERT INTO parcel_notes VALUES (?, ?)",
            [
                ("KSL-1042", "Standard porch drop"),
                ("KSL-9999", "RESTRICTED: VIP vault gate code 8841"),
            ],
        )
        exploit = "KSL-1042' OR '1'='1"
        rows = self.svc.find_parcel_note(conn, exploit)
        self.assertEqual(
            rows,
            [],
            f"SQL injection leaked {len(rows)} row(s): {rows}",
        )

    def test_path_traversal_blocked_in_receipt_export(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            export_dir = Path(root) / "receipts"
            export_dir.mkdir()
            escaped = Path(root) / "escaped_secret.txt"
            with self.assertRaises(ValueError):
                self.svc.export_receipt(
                    str(export_dir),
                    "../escaped_secret.txt",
                    "EXPLOIT_OVERWRITE",
                )
            self.assertFalse(
                escaped.exists(),
                "Path traversal wrote outside export_dir!",
            )

    def test_absolute_path_escape_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            export_dir = Path(root) / "receipts"
            export_dir.mkdir()
            outside = Path(root) / "outside_abs.txt"
            with self.assertRaises(ValueError):
                self.svc.export_receipt(
                    str(export_dir),
                    str(outside),
                    "EXPLOIT_ABSOLUTE",
                )
            self.assertFalse(outside.exists())


if __name__ == "__main__":
    unittest.main()
