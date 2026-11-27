#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson 4.6 (State, Callbacks & Plugins)."""

from __future__ import annotations

import asyncio
import inspect
import io
import re
import subprocess
import sys
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))


def _ensure_adk_importable() -> None:
    """Stub google.adk / google.genai classes only when absent locally."""
    try:
        import google.adk.agents.llm_agent  # noqa: F401
        import google.adk.apps  # noqa: F401
        import google.adk.plugins.base_plugin  # noqa: F401
        import google.genai.types  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    class _StubPart:
        def __init__(self, text: str = ""):
            self.text = text

        @classmethod
        def from_text(cls, *, text: str) -> "_StubPart":
            return cls(text=text)

    class _StubContent:
        def __init__(self, role: str = "user", parts: list | None = None):
            self.role = role
            self.parts = parts or []

    class _StubLlmRequest:
        def __init__(self, contents: list | None = None):
            self.contents = contents or []

    class _StubLlmResponse:
        def __init__(self, content: Any = None):
            self.content = content

    class _StubBaseAgent:
        def __init__(self, **kwargs: Any):
            for k, v in kwargs.items():
                setattr(self, k, v)

    class _StubApp:
        def __init__(self, *, name: str, root_agent: Any, plugins=None):
            self.name = name
            self.root_agent = root_agent
            self.plugins = list(plugins or [])

    class _StubBasePlugin:
        def __init__(self, name: str):
            self.name = name

    class _StubContext:
        def __init__(
            self,
            state: dict[str, Any] | None = None,
            agent_name: str = "kestrel_dispatch",
        ):
            self.state = {} if state is None else state
            self.agent_name = agent_name

    class _StubBaseTool:
        def __init__(self, name: str):
            self.name = name

    mods = (
        "google",
        "google.genai",
        "google.genai.types",
        "google.adk",
        "google.adk.agents",
        "google.adk.agents.base_agent",
        "google.adk.agents.callback_context",
        "google.adk.agents.llm_agent",
        "google.adk.apps",
        "google.adk.models",
        "google.adk.models.llm_request",
        "google.adk.models.llm_response",
        "google.adk.plugins",
        "google.adk.plugins.base_plugin",
        "google.adk.tools",
        "google.adk.tools.base_tool",
        "google.adk.tools.tool_context",
    )
    for m in mods:
        sys.modules.setdefault(m, types.ModuleType(m))

    sys.modules["google.genai"].types = sys.modules["google.genai.types"]
    sys.modules["google.genai.types"].Content = _StubContent
    sys.modules["google.genai.types"].Part = _StubPart
    sys.modules["google.adk.agents.base_agent"].BaseAgent = _StubBaseAgent
    sys.modules["google.adk.agents.llm_agent"].Agent = _StubBaseAgent
    sys.modules["google.adk.agents.callback_context"].CallbackContext = (
        _StubContext
    )
    sys.modules["google.adk.apps"].App = _StubApp
    sys.modules["google.adk.models.llm_request"].LlmRequest = (
        _StubLlmRequest
    )
    sys.modules["google.adk.models.llm_response"].LlmResponse = (
        _StubLlmResponse
    )
    sys.modules["google.adk.plugins.base_plugin"].BasePlugin = (
        _StubBasePlugin
    )
    sys.modules["google.adk.tools.base_tool"].BaseTool = _StubBaseTool
    sys.modules["google.adk.tools.tool_context"].ToolContext = _StubContext


_ensure_adk_importable()

from google.genai import types as genai_types  # noqa: E402
import kestrel_dispatch  # noqa: E402
import run_demo  # noqa: E402
from kestrel_dispatch.agent import (  # noqa: E402
    DISPATCH_INSTRUCTION,
    app,
    billing_helper,
    governance_plugin,
    root_agent,
)
from kestrel_dispatch.audit_plugin import (  # noqa: E402
    KestrelGovernancePlugin,
)
from kestrel_dispatch.callbacks import (  # noqa: E402
    after_tool_audit_stamp,
    enforce_refund_cap_before_tool,
    guard_card_before_model,
)
from kestrel_dispatch.state_and_tools import (  # noqa: E402
    REFUND_LEDGER,
    issue_refund,
    lookup_and_store_state,
    snapshot_state_scopes,
)


class _DummyCtx:
    def __init__(
        self,
        state: dict[str, Any] | None = None,
        agent_name: str = "kestrel_dispatch",
    ):
        self.state = {} if state is None else state
        self.agent_name = agent_name


class _DummyTool:
    def __init__(self, name: str):
        self.name = name


class _DummyRequest:
    def __init__(self, text: str):
        self.contents = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text=text)],
            )
        ]


class TestStateCallbacksPlugins(unittest.TestCase):
    """Validate 4 state scopes, callbacks, plugin precedence, and width."""

    def setUp(self) -> None:
        REFUND_LEDGER.clear()
        governance_plugin.reset_stats()

    def test_four_state_scopes_and_temp_partition(self) -> None:
        ctx = _DummyCtx({"app:refund_cap_usd": 50.0})
        res = lookup_and_store_state(" kc-88412 ", " SMS ", ctx)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(
            res["scopes_written"], ["session", "user:", "app:", "temp:"]
        )
        scopes = snapshot_state_scopes(ctx.state)
        self.assertEqual(scopes["session"]["tracking_id"], "KC-88412")
        self.assertEqual(scopes["user"]["user:notify_channel"], "sms")
        self.assertEqual(scopes["app"]["app:refund_cap_usd"], 50.0)
        self.assertEqual(
            scopes["temp"]["temp:lookup_source"], "kestrel_ledger_v2"
        )

        # Simulate ADK discarding temp: keys at end of invocation
        persisted = {
            k: v for k, v in ctx.state.items() if not k.startswith("temp:")
        }
        after = snapshot_state_scopes(persisted)
        self.assertEqual(after["temp"], {})
        self.assertIn("user:notify_channel", after["user"])
        self.assertIn("app:refund_cap_usd", after["app"])

    def test_instruction_optional_templating_and_output_key(self) -> None:
        self.assertEqual(root_agent.output_key, "last_dispatch_reply")
        self.assertIn("{tracking_id?}", DISPATCH_INSTRUCTION)
        self.assertIn("{user:notify_channel?}", DISPATCH_INSTRUCTION)
        self.assertIn("{app:refund_cap_usd?}", DISPATCH_INSTRUCTION)

    def test_before_tool_callback_blocks_68_and_allows_35(self) -> None:
        sig = list(
            inspect.signature(enforce_refund_cap_before_tool).parameters
        )
        self.assertEqual(sig, ["tool", "args", "tool_context"])

        ctx = _DummyCtx({"app:refund_cap_usd": 50.0})
        tool = _DummyTool("issue_refund")

        # $68 > $50 -> concrete dict short-circuits tool execution
        blocked = enforce_refund_cap_before_tool(
            tool=tool,
            args={"tracking_id": "KC-64210", "amount_usd": 68.0},
            tool_context=ctx,
        )
        self.assertIsInstance(blocked, dict)
        self.assertEqual(blocked["status"], "blocked_by_callback")
        self.assertTrue(blocked["requires_human_approval"])
        self.assertEqual(len(REFUND_LEDGER), 0)

        # $35 <= $50 -> returns None (never {}) so issue_refund executes
        allowed = enforce_refund_cap_before_tool(
            tool=tool,
            args={"tracking_id": "KC-88412", "amount_usd": 35.0},
            tool_context=ctx,
        )
        self.assertIsNone(allowed)
        out = issue_refund("KC-88412", 35.0, "Hub 4 delay", ctx)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["issued_usd"], 35.0)
        self.assertEqual(len(REFUND_LEDGER), 1)

        # after_tool_callback preserves tool_response by returning None
        after_sig = list(
            inspect.signature(after_tool_audit_stamp).parameters
        )
        self.assertEqual(
            after_sig, ["tool", "args", "tool_context", "tool_response"]
        )
        self.assertIsNone(
            after_tool_audit_stamp(
                tool=tool, args={}, tool_context=ctx, tool_response=out
            )
        )

    def test_before_model_callback_blocks_fake_card_and_allows_clean(
        self,
    ) -> None:
        sig = list(inspect.signature(guard_card_before_model).parameters)
        self.assertEqual(sig, ["callback_context", "llm_request"])

        ctx = _DummyCtx()
        req_card = _DummyRequest("Refund to card 4000-0000-0000-0042 now")
        blocked = guard_card_before_model(
            callback_context=ctx, llm_request=req_card
        )
        self.assertIsNotNone(blocked)
        self.assertEqual(ctx.state["last_guard_block"], "callback_card_pii")

        req_ok = _DummyRequest("Check status of parcel KC-88412")
        self.assertIsNone(
            guard_card_before_model(
                callback_context=ctx, llm_request=req_ok
            )
        )

    def test_plugin_precedence_before_callback_and_app_wiring(self) -> None:
        plugin = KestrelGovernancePlugin()
        # Verify BasePlugin kw-only parameter name `tool_args` (not `args`)
        bt_sig = inspect.signature(plugin.before_tool_callback)
        self.assertIn("tool_args", bt_sig.parameters)
        self.assertEqual(
            bt_sig.parameters["tool_args"].kind,
            inspect.Parameter.KEYWORD_ONLY,
        )

        # Case A: Clean request -> Plugin runs FIRST, Agent callback SECOND
        ctx_ok = _DummyCtx({"app:refund_cap_usd": 50.0})
        tool = _DummyTool("issue_refund")
        p_res = asyncio.run(
            plugin.before_tool_callback(
                tool=tool,
                tool_args={"tracking_id": "KC-88412", "amount_usd": 35.0},
                tool_context=ctx_ok,
            )
        )
        self.assertIsNone(p_res)
        cb_res = enforce_refund_cap_before_tool(
            tool=tool,
            args={"tracking_id": "KC-88412", "amount_usd": 35.0},
            tool_context=ctx_ok,
        )
        self.assertIsNone(cb_res)
        self.assertEqual(
            ctx_ok.state["temp:exec_order"],
            [
                "plugin:before_tool:issue_refund",
                "callback:before_tool:issue_refund",
            ],
        )

        # Case B: Card PII -> Plugin short-circuits BEFORE agent callback!
        ctx_pii = _DummyCtx(agent_name="billing_helper")
        req_pii = _DummyRequest("Refund to 4000-0000-0000-0042")
        p_blk = asyncio.run(
            plugin.before_model_callback(
                callback_context=ctx_pii, llm_request=req_pii
            )
        )
        self.assertIsNotNone(p_blk)
        self.assertEqual(plugin.pii_blocks, 1)
        self.assertEqual(plugin.model_calls, 0)
        self.assertEqual(
            ctx_pii.state["temp:exec_order"], ["plugin:before_model"]
        )

        # Check on_tool_error_callback recovery dict
        err_dict = asyncio.run(
            plugin.on_tool_error_callback(
                tool=tool,
                tool_args={},
                tool_context=ctx_ok,
                error=RuntimeError("ledger timeout"),
            )
        )
        self.assertEqual(err_dict["status"], "error")
        self.assertEqual(plugin.tool_errors, 1)

        # App exports root_agent + plugin; billing_helper has 0 local cbs
        self.assertTrue(hasattr(kestrel_dispatch, "agent"))
        self.assertEqual(app.name, "kestrel_dispatch")
        self.assertIs(app.root_agent, root_agent)
        self.assertIn(governance_plugin, app.plugins)
        self.assertIsNone(
            getattr(billing_helper, "before_model_callback", None)
        )

    def test_demo_dry_run_width_and_asset_hygiene(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            data = run_demo.run_dry("all")
        out = buf.getvalue()
        self.assertFalse(data["scenarios"]["1"]["temp_persisted"])
        self.assertEqual(data["scenarios"]["2"]["refund_ledger_count"], 1)
        self.assertEqual(data["scenarios"]["3"]["pii_blocks"], 1)
        for line in out.splitlines():
            self.assertLessEqual(
                len(line), 76, f"Output too wide: {line!r}"
            )

        files = [
            LAB_DIR / ".env.example",
            LAB_DIR / "kestrel_dispatch" / "__init__.py",
            LAB_DIR / "kestrel_dispatch" / "state_and_tools.py",
            LAB_DIR / "kestrel_dispatch" / "callbacks.py",
            LAB_DIR / "kestrel_dispatch" / "audit_plugin.py",
            LAB_DIR / "kestrel_dispatch" / "agent.py",
            LAB_DIR / "run_demo.py",
            LAB_DIR / "test_state_callbacks_plugins.py",
            LAB_DIR / "state-callbacks-plugins-card.md",
            LAB_DIR / "cleanup.sh",
        ]
        forbidden = "kestrel" + "couriers" + ".com"
        email_re = re.compile(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
        )
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(forbidden, text.lower())
            self.assertIsNone(
                email_re.search(text), f"Email found in {path.name}"
            )
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.name}:{idx} exceeds 76 chars ({len(line)}): "
                    f"{line!r}",
                )

        chk = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)


if __name__ == "__main__":
    unittest.main()
