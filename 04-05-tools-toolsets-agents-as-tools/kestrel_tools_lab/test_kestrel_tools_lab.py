#!/usr/bin/env python3
"""Local unit tests for Lesson 4.5 Kestrel Couriers ADK tools lab."""

from __future__ import annotations

import inspect
import json
import re
import subprocess
import sys
import threading
import types
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import yaml

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))


def _to_snake_case(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _ensure_adk_importable() -> None:
    """Stub ADK classes only when google-adk is absent on the host."""
    try:
        import google.adk.agents.llm_agent  # noqa: F401
        import google.adk.tools  # noqa: F401
        import google.adk.tools.openapi_tool  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    class _StubAgent:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    class _StubToolContext:
        def __init__(self, state=None):
            self.state = {} if state is None else state

    class _StubAgentTool:
        def __init__(self, agent, skip_summarization=False, **kwargs):
            self.agent = agent
            self.name = agent.name
            self.description = getattr(agent, "description", "")
            self.skip_summarization = skip_summarization
            self.kwargs = kwargs

    class _StubRestApiTool:
        def __init__(self, name: str):
            self.name = name

    class _StubOpenAPIToolset:
        def __init__(
            self,
            *,
            spec_str=None,
            spec_str_type="json",
            tool_filter=None,
            allow_private_network_access=False,
            **kwargs,
        ):
            self.spec_str_type = spec_str_type
            self.tool_filter = tool_filter
            self.allow_private_network_access = allow_private_network_access
            self.kwargs = kwargs
            doc = (
                yaml.safe_load(spec_str)
                if spec_str_type == "yaml"
                else json.loads(spec_str)
            )
            names = []
            for path_item in doc.get("paths", {}).values():
                for op in path_item.values():
                    if isinstance(op, dict) and "operationId" in op:
                        names.append(_to_snake_case(op["operationId"]))
            self._tools = [_StubRestApiTool(n) for n in names]

        async def get_tools(self, readonly_context=None):
            if self.tool_filter is None:
                return list(self._tools)
            if callable(self.tool_filter):
                return [
                    t for t in self._tools
                    if self.tool_filter(t, readonly_context)
                ]
            return [t for t in self._tools if t.name in self.tool_filter]

    mods = (
        "google",
        "google.adk",
        "google.adk.agents",
        "google.adk.agents.llm_agent",
        "google.adk.tools",
        "google.adk.tools.openapi_tool",
    )
    for m in mods:
        sys.modules.setdefault(m, types.ModuleType(m))
    sys.modules["google.adk.agents.llm_agent"].Agent = _StubAgent
    sys.modules["google.adk.tools"].AgentTool = _StubAgentTool
    sys.modules["google.adk.tools"].ToolContext = _StubToolContext
    sys.modules["google.adk.tools.openapi_tool"].OpenAPIToolset = (
        _StubOpenAPIToolset
    )


_ensure_adk_importable()

import asyncio  # noqa: E402
import inspect_tools_trace  # noqa: E402
import kestrel_dispatch  # noqa: E402
import mock_tracking_api  # noqa: E402
from kestrel_dispatch.agent import (  # noqa: E402
    OPENAPI_SPEC_PATH,
    SAFE_OPENAPI_TOOLS,
    check_refund_cap,
    policy_auditor,
    policy_auditor_tool,
    record_customer_preference,
    root_agent,
    tracking_api_toolset,
)


class _DummyToolContext:
    def __init__(self, state: dict | None = None):
        self.state = {} if state is None else state


class TestMockTrackingApi(unittest.TestCase):
    """Verify local stdlib REST Tracking & SLA API endpoints."""

    def setUp(self) -> None:
        self.server = mock_tracking_api.create_server(
            "127.0.0.1", 0, quiet=True
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def _request(self, method: str, path: str) -> tuple[int, dict]:
        req = urllib.request.Request(f"{self.base}{path}", method=method)
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8")
                return exc.code, json.loads(body)
            finally:
                exc.close()

    def test_health_and_parcel_get(self) -> None:
        code, health = self._request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")

        code, data = self._request("GET", "/parcels/KC-77204")
        self.assertEqual(code, 200)
        self.assertEqual(data["hub_code"], "EWR-02")
        self.assertEqual(data["service_tier"], "Cold-Chain")
        self.assertEqual(data["delay_hours"], 14)
        self.assertEqual(data["base_shipping_usd"], 160.0)

    def test_hub_status_and_404(self) -> None:
        code, hub = self._request("GET", "/hubs/EWR-02/status")
        self.assertEqual(code, 200)
        self.assertTrue(hub["sla_breach_active"])
        self.assertEqual(hub["weather_alert"], "COASTAL_FREEZE")

        code, miss = self._request("GET", "/hubs/LAX-99/status")
        self.assertEqual(code, 404)
        self.assertEqual(miss["status"], "error")

    def test_delete_endpoint_exists_and_mutates_store(self) -> None:
        code, deleted = self._request("DELETE", "/parcels/KC-90318")
        self.assertEqual(code, 200)
        self.assertEqual(deleted["status"], "deleted")

        code, after = self._request("GET", "/parcels/KC-90318")
        self.assertEqual(code, 404)
        self.assertEqual(after["status"], "error")


class TestOpenApiSpecAndToolFilter(unittest.TestCase):
    """Verify OpenAPI YAML parsing and strict exclusion of DELETE."""

    def test_yaml_spec_parses_three_operations(self) -> None:
        spec = yaml.safe_load(OPENAPI_SPEC_PATH.read_text(encoding="utf-8"))
        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertEqual(spec["servers"][0]["url"], "http://127.0.0.1:8091")
        ops = []
        for path_item in spec["paths"].values():
            for op in path_item.values():
                ops.append(op["operationId"])
        self.assertEqual(
            sorted(ops),
            ["deleteParcelRecord", "getHubDelay", "getParcelStatus"],
        )

    def test_tool_filter_excludes_delete_parcel_record(self) -> None:
        exposed = asyncio.run(tracking_api_toolset.get_tools())
        names = [t.name for t in exposed]
        self.assertEqual(sorted(names), sorted(SAFE_OPENAPI_TOOLS))
        self.assertNotIn("delete_parcel_record", names)
        allow_priv = getattr(
            tracking_api_toolset, "allow_private_network_access", True
        )
        self.assertTrue(allow_priv)


class TestFunctionToolsAndAgentWiring(unittest.TestCase):
    """Verify ToolContext state, AgentTool wiring, and 76-col widths."""

    def test_record_preference_and_check_refund_cap_share_temp_state(self):
        ctx = _DummyToolContext()
        pref = record_customer_preference(" kc-77204 ", "SMS", ctx)
        self.assertEqual(pref["status"], "ok")
        self.assertEqual(pref["tracking_id"], "KC-77204")
        self.assertEqual(pref["notify_channel"], "sms")
        self.assertEqual(ctx.state["temp:last_tracking_id"], "KC-77204")
        self.assertEqual(ctx.state["preferred_channel"], "sms")

        # Omit tracking_id -> default "" triggers fallback to temp: state
        cap = check_refund_cap(80.0, ctx)
        self.assertEqual(cap["status"], "ok")
        self.assertEqual(cap["tracking_id"], "KC-77204")
        self.assertTrue(cap["requires_human_approval"])
        self.assertFalse(cap["auto_approved"])
        self.assertEqual(
            ctx.state["last_cap_decision"], "SUPERVISOR_REQUIRED"
        )

        cap_ok = check_refund_cap(45.0, ctx, tracking_id="KC-88412")
        self.assertEqual(cap_ok["status"], "ok")
        self.assertTrue(cap_ok["auto_approved"])
        self.assertFalse(cap_ok["requires_human_approval"])

    def test_invalid_inputs_return_structured_error_dicts(self) -> None:
        ctx = _DummyToolContext()
        bad_chan = record_customer_preference("KC-77204", "pigeon", ctx)
        self.assertEqual(bad_chan["status"], "error")
        self.assertIn("error_message", bad_chan)

        bad_id = record_customer_preference("BAD-1", "sms", ctx)
        self.assertEqual(bad_id["status"], "error")

        bad_amt = check_refund_cap(-10.0, ctx)
        self.assertEqual(bad_amt["status"], "error")
        self.assertIn("error_message", bad_amt)

    def test_signatures_docstrings_and_agent_wiring(self) -> None:
        sig_cap = inspect.signature(check_refund_cap)
        self.assertEqual(sig_cap.parameters["tracking_id"].default, "")
        self.assertIn("tool_context", sig_cap.parameters)
        self.assertIs(kestrel_dispatch.agent.root_agent, root_agent)
        self.assertEqual(root_agent.name, "kestrel_dispatch")
        self.assertEqual(root_agent.model, "gemini-3.8-flash")
        self.assertEqual(policy_auditor.model, "gemini-3.5-flash-lite")
        self.assertIs(policy_auditor_tool.agent, policy_auditor)
        self.assertFalse(policy_auditor_tool.skip_summarization)
        self.assertEqual(len(root_agent.tools), 4)

    def test_code_and_formatter_lines_fit_76_columns(self) -> None:
        py_files = (
            LAB_DIR / "mock_tracking_api.py",
            LAB_DIR / "inspect_tools_trace.py",
            LAB_DIR / "kestrel_dispatch" / "agent.py",
            LAB_DIR / "kestrel_dispatch" / "__init__.py",
            LAB_DIR / "test_kestrel_tools_lab.py",
        )
        for path in py_files:
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1
            ):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.name}:{lineno} exceeds 76 chars ({len(line)})",
                )

        rows = inspect_tools_trace.format_event_lines(
            2,
            "kestrel_dispatch",
            False,
            "function_response",
            json.dumps({"tracking_id": "KC-77204", "delay_hours": 14}),
        )
        for row in rows:
            self.assertLessEqual(len(row), 76)

    def test_cleanup_script_syntax_and_zero_forbidden_domain(self) -> None:
        res = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        forbidden = "kestrel" + "couriers.com"
        for p in LAB_DIR.rglob("*"):
            if p.is_file() and p.suffix in {".py", ".yaml", ".md", ".sh"}:
                text = p.read_text(encoding="utf-8").lower()
                self.assertNotIn(forbidden, text, p.name)


if __name__ == "__main__":
    unittest.main()
