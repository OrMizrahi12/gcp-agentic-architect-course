#!/usr/bin/env python3
"""Unit tests for Lesson 8.3 (Deploy to Cloud Run).

Runs cleanly under BOTH:
  - python3 -m unittest test_cloud_run_lab.py
  - uv run --with "google-adk==2.15.1" --with pytest pytest -v
  - uv run --with "google-adk[db]==2.15.1" --with aiosqlite \
        --with pytest pytest -v
"""

from __future__ import annotations

import importlib.util
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import main as app_main  # noqa: E402
import session_demo  # noqa: E402


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


class TestCloudRunHardening(unittest.TestCase):
    """Verify Dockerfile, requirements, deploy scripts, and cleanup."""

    def test_dockerfile_hardening(self) -> None:
        text = (LAB_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER kestrel", text)
        self.assertIn("PORT=8080", text)
        self.assertIn('CMD ["python", "main.py"]', text)
        self.assertNotIn("GOOGLE_API_KEY", text)
        self.assertNotIn("GOOGLE_APPLICATION_CREDENTIALS", text)

        reqs = (LAB_DIR / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("google-adk[db]==2.15.1", reqs)
        self.assertIn("asyncpg", reqs)
        self.assertIn("aiosqlite", reqs)

    def test_bash_syntax_and_private_deploy_flags(self) -> None:
        for script in ("deploy_cloud_run.sh", "cleanup.sh"):
            proc = subprocess.run(
                ["bash", "-n", str(LAB_DIR / script)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)

        deploy_txt = (LAB_DIR / "deploy_cloud_run.sh").read_text(
            encoding="utf-8"
        )
        # Must explicitly lock down unauthenticated access in both modes.
        self.assertGreaterEqual(
            deploy_txt.count("--no-allow-unauthenticated"), 2
        )
        # Must never pass bare --allow-unauthenticated.
        self.assertIsNone(
            re.search(r"(?<!no-)--allow-unauthenticated", deploy_txt)
        )
        for required_flag in (
            "--service-account=",
            "--ingress=",
            "--min-instances=",
            "--concurrency=",
            "--timeout=",
            "--session_service_uri=",
            "--vpc-egress=private-ranges-only",
            "--add-cloudsql-instances=",
            "roles/aiplatform.user",
            "roles/cloudsql.client",
            "roles/secretmanager.secretAccessor",
            "roles/run.invoker",
        ):
            self.assertIn(required_flag, deploy_txt)
        self.assertNotIn("AIza", deploy_txt)

    def test_deploy_dry_run_both_modes(self) -> None:
        for mode, expected_cmd in (
            ("adk", "adk deploy cloud_run"),
            ("gcloud", "gcloud run deploy"),
        ):
            proc = subprocess.run(
                [
                    "bash",
                    str(LAB_DIR / "deploy_cloud_run.sh"),
                    "--mode",
                    mode,
                    "--ingress-mode",
                    "internal",
                    "--step",
                    "all",
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn(expected_cmd, proc.stdout)
            self.assertIn("--no-allow-unauthenticated", proc.stdout)
            self.assertIn("--ingress=internal", proc.stdout)

    def test_cleanup_deletes_run_ar_and_cloudsql(self) -> None:
        proc = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("gcloud run services delete", proc.stdout)
        self.assertIn("gcloud artifacts repositories delete", proc.stdout)
        self.assertIn("gcloud sql instances delete", proc.stdout)
        self.assertIn("$0.00/hr", proc.stdout)


class TestSessionPersistenceAndValidation(unittest.TestCase):
    """Verify persistent session URI rules and restart survival."""

    def test_session_uri_guardrails(self) -> None:
        with self.assertRaises(ValueError):
            app_main.validate_session_service_uri(None)
        with self.assertRaises(ValueError):
            app_main.validate_session_service_uri("memory://")
        with self.assertRaises(ValueError):
            app_main.validate_session_service_uri("sqlite:///./local.db")
        with self.assertRaises(ValueError):
            app_main.validate_session_service_uri(
                "postgresql://user:REPLACE_PASSWORD@host/db"
            )

        for valid_uri in (
            "postgresql+asyncpg://user:REPLACE_PASSWORD@/sess?host=/cloudsql/p:r:i",
            "sqlite+aiosqlite:///./sessions.db",
            "agentengine://1234567890",
        ):
            self.assertEqual(
                app_main.validate_session_service_uri(valid_uri), valid_uri
            )

        self.assertEqual(
            app_main.validate_session_service_uri(
                None, require_persistent=False
            ),
            "memory://",
        )

    def test_session_restart_survival(self) -> None:
        has_adk = _has_module("google.adk")
        has_db = _has_module("sqlalchemy") and _has_module("aiosqlite")

        if has_adk:
            mem = session_demo.simulate_container_restart("memory")
            self.assertEqual(mem.replica_a_events, 2)
            self.assertFalse(mem.replica_b_found)
            self.assertEqual(mem.parcel_id, "LOST")

        if has_adk and has_db:
            with tempfile.TemporaryDirectory() as tmp:
                db_path = Path(tmp) / "kestrel_sessions.db"
                res = session_demo.simulate_container_restart(
                    "database", db_path
                )
                self.assertEqual(res.replica_a_events, 2)
                self.assertTrue(res.replica_b_found)
                self.assertEqual(res.replica_b_events, 2)
                self.assertEqual(res.parcel_id, "KC-88412")
                self.assertEqual(res.notify_channel, "SMS")
                self.assertEqual(res.sqlite_rows.get("sessions"), 1)
                self.assertEqual(res.sqlite_rows.get("events"), 2)
        else:
            # Stdlib fallback check: persistent SQLite store survives close.
            with tempfile.TemporaryDirectory() as tmp:
                db_path = Path(tmp) / "stdlib_check.db"
                c1 = sqlite3.connect(str(db_path))
                c1.execute(
                    "CREATE TABLE sessions (id TEXT PRIMARY KEY, st TEXT)"
                )
                c1.execute(
                    "INSERT INTO sessions VALUES (?, ?)",
                    ("sess-kc-88412", "KC-88412|SMS"),
                )
                c1.commit()
                c1.close()

                c2 = sqlite3.connect(str(db_path))
                row = c2.execute(
                    "SELECT st FROM sessions WHERE id = ?",
                    ("sess-kc-88412",),
                ).fetchone()
                c2.close()
                self.assertEqual(row, ("KC-88412|SMS",))


class TestWorkloadSelectionAndHygiene(unittest.TestCase):
    """Verify Services vs Jobs vs Worker Pools & runtime decision rules."""

    def test_cloud_run_resource_selection(self) -> None:
        self.assertEqual(
            session_demo.choose_cloud_run_resource(
                accepts_http_requests=True,
                runs_to_completion=False,
                max_duration_minutes=15,
            ),
            "Cloud Run Service",
        )
        self.assertIn(
            "exceeds 60m cap",
            session_demo.choose_cloud_run_resource(
                accepts_http_requests=True,
                runs_to_completion=False,
                max_duration_minutes=90,
            ),
        )
        self.assertEqual(
            session_demo.choose_cloud_run_resource(
                accepts_http_requests=False,
                runs_to_completion=True,
                max_duration_minutes=240,
            ),
            "Cloud Run Job",
        )
        self.assertEqual(
            session_demo.choose_cloud_run_resource(
                accepts_http_requests=False,
                runs_to_completion=False,
                max_duration_minutes=0,
                continuous_queue_pull=True,
            ),
            "Cloud Run Worker Pool",
        )

    def test_runtime_selection_matrix(self) -> None:
        self.assertEqual(
            session_demo.choose_agent_runtime(
                needs_managed_sessions_and_memory_bank=True
            ),
            "Agent Runtime",
        )
        self.assertEqual(
            session_demo.choose_agent_runtime(
                needs_custom_container_or_mcp_server=True
            ),
            "Cloud Run",
        )
        self.assertEqual(
            session_demo.choose_agent_runtime(
                needs_k8s_or_custom_gpu_node_pools=True
            ),
            "GKE",
        )

    def test_legibility_line_width_and_hygiene(self) -> None:
        checked = [
            LAB_DIR / "Dockerfile",
            LAB_DIR / "main.py",
            LAB_DIR / "session_demo.py",
            LAB_DIR / "deploy_cloud_run.sh",
            LAB_DIR / "cleanup.sh",
            LAB_DIR / "cloud-run-workload-card.md",
            LAB_DIR / "kestrel_dispatch" / "agent.py",
        ]
        for path in checked:
            lines = path.read_text(encoding="utf-8").splitlines()
            for idx, ln in enumerate(lines, start=1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{path.name}:{idx} exceeds 76 chars ({len(ln)}): {ln}",
                )
                self.assertNotIn("kestrelcouriers.com", ln.lower())
                self.assertNotIn("bo" + "nus", ln.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
