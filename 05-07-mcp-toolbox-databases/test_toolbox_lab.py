#!/usr/bin/env python3
"""Local unit tests for Lesson L5.7: MCP Toolbox for Databases.

Validates tools.yaml v1.18.0 flat multi-document structure, parameterized SQL
safety (zero interpolation / zero SQLi templates), least-privilege toolset
split, OIDC auth & secure-parameter reference YAML, schema_and_seed.sql,
Python compilation, shell script syntax + dry runs, and display width.

Run locally with zero GCP calls:
    python3 -m unittest test_toolbox_lab.py -v
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

LAB_DIR = Path(__file__).resolve().parent
TOOLS_YAML = LAB_DIR / "tools.yaml"
AUTH_YAML = LAB_DIR / "tools_auth_example.yaml"
SCHEMA_SQL = LAB_DIR / "schema_and_seed.sql"
AGENT_PY = LAB_DIR / "kestrel_toolbox_agent" / "agent.py"
INIT_PY = LAB_DIR / "kestrel_toolbox_agent" / "__init__.py"
DEPLOY_SH = LAB_DIR / "deploy_toolbox_cloud_run.sh"
CLEANUP_SH = LAB_DIR / "cleanup.sh"
CARD_MD = LAB_DIR / "mcp-toolbox-decision-card.md"

SEP986_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
FORBIDDEN_DOMAIN = "kestrel" + "couriers.com"


def load_docs(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    docs = [d for d in yaml.safe_load_all(raw) if d is not None]
    return docs


class TestMcpToolboxLab(unittest.TestCase):
    def test_01_tools_yaml_v1_schema_and_no_secrets(self) -> None:
        raw = TOOLS_YAML.read_text(encoding="utf-8")
        self.assertNotIn(FORBIDDEN_DOMAIN, raw.lower())
        docs = load_docs(TOOLS_YAML)
        self.assertGreaterEqual(len(docs), 6)

        kinds = {d.get("kind") for d in docs}
        self.assertEqual(kinds, {"source", "tool", "toolset"})

        sources = [d for d in docs if d["kind"] == "source"]
        self.assertEqual(len(sources), 1)
        src = sources[0]
        self.assertEqual(src["type"], "cloud-sql-postgres")
        self.assertTrue(str(src["project"]).startswith("${"))
        self.assertTrue(str(src["password"]).startswith("${"))
        self.assertTrue(str(src["user"]).startswith("${"))

    def test_02_parameterized_sql_safety_and_bindings(self) -> None:
        docs = load_docs(TOOLS_YAML)
        tools = [d for d in docs if d["kind"] == "tool"]
        self.assertEqual(len(tools), 3)

        for tool in tools:
            name = tool["name"]
            self.assertRegex(name, SEP986_RE)
            self.assertEqual(tool["type"], "postgres-sql")
            self.assertNotIn("templateParameters", tool)

            stmt = tool["statement"]
            # Forbid string formatting, template braces, SELECT *, and DDL.
            for bad in ("{{", "}}", "%s", "SELECT *", "DROP ", "TRUNCATE "):
                self.assertNotIn(bad.upper(), stmt.upper(), f"Unsafe SQL in {name}")

            params = tool.get("parameters", [])
            placeholders = sorted(
                {int(m) for m in re.findall(r"\$(\d+)", stmt)}
            )
            expected = list(range(1, len(params) + 1))
            self.assertEqual(
                placeholders,
                expected,
                f"Placeholder mismatch in {name}: {placeholders} vs {expected}",
            )

    def test_03_least_privilege_toolset_split(self) -> None:
        docs = load_docs(TOOLS_YAML)
        tools_by_name = {
            d["name"]: d for d in docs if d["kind"] == "tool"
        }
        toolsets = {
            d["name"]: d["tools"] for d in docs if d["kind"] == "toolset"
        }

        self.assertIn("dispatch_readonly", toolsets)
        self.assertIn("dispatch_supervisor", toolsets)

        ro = toolsets["dispatch_readonly"]
        sup = toolsets["dispatch_supervisor"]

        self.assertEqual(
            ro,
            ["lookup_parcel_by_tracking", "list_delayed_parcels_by_hub"],
        )
        self.assertNotIn("log_refund_escalation", ro)
        self.assertIn("log_refund_escalation", sup)

        for tname in ro:
            ann = tools_by_name[tname].get("annotations", {})
            self.assertTrue(ann.get("readOnlyHint"), f"{tname} must be readOnlyHint")

        write_ann = tools_by_name["log_refund_escalation"].get("annotations", {})
        self.assertFalse(write_ann.get("readOnlyHint"))

    def test_04_auth_and_secure_params_reference_yaml(self) -> None:
        docs = load_docs(AUTH_YAML)
        by_kind: dict[str, list[dict]] = {}
        for d in docs:
            by_kind.setdefault(d["kind"], []).append(d)

        self.assertEqual(by_kind["source"][0].get("readOnly"), True)
        self.assertEqual(by_kind["authService"][0]["type"], "google")

        tools = {t["name"]: t for t in by_kind["tool"]}
        oidc_tool = tools["list_my_parcels_oidc"]
        self.assertIn("kestrel-google-oidc", oidc_tool["authRequired"])
        cid_param = oidc_tool["parameters"][0]
        self.assertEqual(cid_param["name"], "customer_id")
        self.assertEqual(cid_param["authServices"][0]["field"], "sub")

        sec_tool = tools["lookup_customer_parcel_secure"]
        self.assertTrue(sec_tool["parameters"][0].get("secure"))

    def test_05_schema_and_six_seed_rows(self) -> None:
        sql = SCHEMA_SQL.read_text(encoding="utf-8")
        self.assertNotIn(FORBIDDEN_DOMAIN, sql.lower())
        self.assertIn("CREATE TABLE IF NOT EXISTS parcels", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS refund_requests", sql)
        self.assertIn("ON CONFLICT (tracking_id) DO NOTHING", sql)

        tracking_ids = re.findall(r"'(KC-\d{5})'", sql)
        self.assertEqual(len(tracking_ids), 6)
        self.assertIn("KC-88412", tracking_ids)

    def test_06_python_compile_and_shell_dry_runs(self) -> None:
        for py_path in (INIT_PY, AGENT_PY, Path(__file__)):
            compile(py_path.read_text(encoding="utf-8"), str(py_path), "exec")

        agent_src = AGENT_PY.read_text(encoding="utf-8")
        self.assertIn("ToolboxSyncClient", agent_src)
        self.assertIn("ToolboxToolset", agent_src)
        self.assertIn("McpToolset", agent_src)
        self.assertIn("dispatch_readonly", agent_src)

        deploy_src = DEPLOY_SH.read_text(encoding="utf-8")
        self.assertIn("--no-allow-unauthenticated", deploy_src)
        self.assertIn("--add-cloudsql-instances", deploy_src)
        self.assertIn(
            "us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox:latest",
            deploy_src,
        )

        for sh in (DEPLOY_SH, CLEANUP_SH):
            chk = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, f"bash -n failed on {sh.name}: {chk.stderr}")

        dr1 = subprocess.run(
            ["bash", str(DEPLOY_SH), "--step", "all", "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(dr1.returncode, 0, dr1.stderr)
        self.assertIn("--no-allow-unauthenticated", dr1.stdout)

        dr2 = subprocess.run(
            ["bash", str(DEPLOY_SH), "--local-pg", "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(dr2.returncode, 0, dr2.stderr)

        dr3 = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(dr3.returncode, 0, dr3.stderr)
        self.assertIn("gcloud sql instances delete", dr3.stdout)

    def test_07_display_width_and_confidentiality(self) -> None:
        for doc_path in (CARD_MD, TOOLS_YAML, AUTH_YAML, SCHEMA_SQL, AGENT_PY):
            for idx, line in enumerate(
                doc_path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{doc_path.name}:{idx} exceeds 76 chars ({len(line)}): {line}",
                )
                self.assertNotIn(FORBIDDEN_DOMAIN, line.lower())


if __name__ == "__main__":
    unittest.main()
