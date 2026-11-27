#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson 4.4 Kestrel Dispatch ADK starter."""

from __future__ import annotations

import inspect
import io
import subprocess
import sys
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path

STARTER_DIR = Path(__file__).resolve().parent
if str(STARTER_DIR) not in sys.path:
    sys.path.insert(0, str(STARTER_DIR))


def _ensure_agent_importable() -> None:
    """Stub google.adk.agents.llm_agent.Agent only when ADK is absent."""
    try:
        import google.adk.agents.llm_agent  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    class _StubAgent:
        def __init__(self, **kwargs):
            for key, val in kwargs.items():
                setattr(self, key, val)

    for name in (
        "google",
        "google.adk",
        "google.adk.agents",
        "google.adk.agents.llm_agent",
    ):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["google.adk.agents.llm_agent"].Agent = _StubAgent


_ensure_agent_importable()

import inspect_events  # noqa: E402
import kestrel_dispatch  # noqa: E402
from kestrel_dispatch.agent import (  # noqa: E402
    check_delay_credit,
    lookup_parcel,
    root_agent,
)


class TestKestrelTools(unittest.TestCase):
    """Validate Kestrel ADK tools, package contract, and terminal width."""

    def test_package_exports_root_agent(self) -> None:
        self.assertTrue(hasattr(kestrel_dispatch, "agent"))
        self.assertIs(kestrel_dispatch.agent.root_agent, root_agent)
        self.assertEqual(root_agent.name, "kestrel_dispatch")
        self.assertEqual(root_agent.model, "gemini-3.8-flash")
        self.assertEqual(
            root_agent.tools, [lookup_parcel, check_delay_credit]
        )

    def test_lookup_parcel_known_and_normalized(self) -> None:
        res = lookup_parcel(" kc-88412 ")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["tracking_id"], "KC-88412")
        self.assertEqual(res["hub"], "Hub 4 - Chicago")
        self.assertEqual(res["status_code"], "DELAYED_HUB")
        self.assertEqual(res["delay_hours"], 9)

    def test_lookup_parcel_unknown_returns_error_dict(self) -> None:
        res = lookup_parcel("KC-00000")
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["tracking_id"], "KC-00000")
        self.assertIn("error_message", res)
        self.assertIn("KC-00000", res["error_message"])

    def test_delay_credit_auto_approved(self) -> None:
        res = check_delay_credit("KC-88412", 9)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["eligible"])
        self.assertEqual(res["credit_usd"], 45.0)
        self.assertFalse(res["requires_human_approval"])

    def test_delay_credit_requires_human_approval(self) -> None:
        res = check_delay_credit("KC-77204", 14)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["eligible"])
        self.assertEqual(res["credit_usd"], 80.0)
        self.assertTrue(res["requires_human_approval"])

    def test_delay_credit_ineligible_and_errors(self) -> None:
        on_time = check_delay_credit("KC-90318", 0)
        self.assertEqual(on_time["status"], "ok")
        self.assertFalse(on_time["eligible"])
        self.assertEqual(on_time["credit_usd"], 0.0)

        neg = check_delay_credit("KC-88412", -2)
        self.assertEqual(neg["status"], "error")
        self.assertIn("error_message", neg)

        missing = check_delay_credit("KC-99999", 8)
        self.assertEqual(missing["status"], "error")
        self.assertIn("error_message", missing)

    def test_tool_schema_annotations_and_docstrings(self) -> None:
        for fn in (lookup_parcel, check_delay_credit):
            sig = inspect.signature(fn)
            self.assertNotEqual(
                sig.return_annotation, inspect.Parameter.empty
            )
            for param in sig.parameters.values():
                self.assertNotEqual(
                    param.annotation, inspect.Parameter.empty
                )
                self.assertNotIn(
                    param.kind,
                    (
                        inspect.Parameter.VAR_POSITIONAL,
                        inspect.Parameter.VAR_KEYWORD,
                    ),
                )
            doc = inspect.getdoc(fn) or ""
            self.assertIn("Args:", doc)
            self.assertIn("Returns:", doc)

    def test_inspect_events_dry_run_formatting(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            summary = inspect_events.run_dry(inspect_events.DEFAULT_PROMPT)
        out = buf.getvalue()
        self.assertEqual(summary["yielded_events"], 5)
        self.assertEqual(summary["session_events"], 6)
        self.assertIn("function_call", out)
        self.assertIn("function_response", out)
        self.assertIn("final_response", out)
        for line in out.splitlines():
            self.assertLessEqual(len(line), 76, f"Line too wide: {line!r}")

    def test_starter_width_syntax_and_privacy_hygiene(self) -> None:
        files = [
            STARTER_DIR / "kestrel_dispatch" / "__init__.py",
            STARTER_DIR / "kestrel_dispatch" / "agent.py",
            STARTER_DIR / "inspect_events.py",
            STARTER_DIR / "test_kestrel_tools.py",
            STARTER_DIR / ".env.example",
            STARTER_DIR / "adk-anatomy-and-events-card.md",
            STARTER_DIR / "cleanup.sh",
        ]
        forbidden_domain = "kestrel" + "couriers" + ".com"
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(forbidden_domain, text.lower())
            for lineno, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.name}:{lineno} exceeds 76 chars ({len(line)})",
                )

        env_ex = (STARTER_DIR / ".env.example").read_text(encoding="utf-8")
        self.assertNotIn("kestrel-paa-lab", env_ex)
        self.assertIn("GOOGLE_GENAI_USE_ENTERPRISE=TRUE", env_ex)

        for py_path in (
            STARTER_DIR / "kestrel_dispatch" / "__init__.py",
            STARTER_DIR / "kestrel_dispatch" / "agent.py",
            STARTER_DIR / "inspect_events.py",
            STARTER_DIR / "test_kestrel_tools.py",
        ):
            res = subprocess.run(
                [sys.executable, "-m", "py_compile", str(py_path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        sh = subprocess.run(
            ["bash", "-n", str(STARTER_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(sh.returncode, 0, sh.stderr)


if __name__ == "__main__":
    unittest.main()
