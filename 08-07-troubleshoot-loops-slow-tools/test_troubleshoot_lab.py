"""Unit tests for Lesson L8.7 Kestrel Dispatch Troubleshooting Workbench.

Runs cleanly under BOTH pure Python stdlib (`python3 -m unittest`) AND
live `uv run --with "google-adk==2.15.1" --with pytest pytest -v`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import subprocess
import sys
import unittest
import warnings

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from loop_breaker_plugin import (  # noqa: E402
    HAS_ADK,
    DispatchLoopBreakerPlugin,
    LlmCallsLimitExceededError,
    bounded_backoff_delays,
    build_guarded_adk_app,
    build_safe_run_config,
    parse_stream_chunk_error,
    run_tool_with_timeout,
)
import triage_workbench as wb  # noqa: E402

FORBIDDEN_LEAK_TOKENS = (
    "aiza",
    "sk-live-",
    "ghp_",
    "begin private key",
    "kestrelcouriers.com",
)


class _DummyTool:
    def __init__(self, name: str) -> None:
        self.name = name


class _DummyCtx:
    def __init__(self, invocation_id: str) -> None:
        self.invocation_id = invocation_id


class TestTroubleshootLab(unittest.TestCase):
    """Verify ADK 2.15.1 guards, traces, error decoding, width & hygiene."""

    def test_safe_run_config_defaults_and_validation(self) -> None:
        cfg = build_safe_run_config(max_llm_calls=6, max_workers=4)
        self.assertEqual(cfg.max_llm_calls, 6)
        self.assertIsNotNone(cfg.tool_thread_pool_config)
        self.assertEqual(cfg.tool_thread_pool_config.max_workers, 4)
        with self.assertRaises(ValueError):
            build_safe_run_config(max_llm_calls=0)
        with self.assertRaises(ValueError):
            build_safe_run_config(max_llm_calls=-5)

    def test_loop_breaker_trips_on_third_identical_call(self) -> None:
        async def _run() -> None:
            plugin = DispatchLoopBreakerPlugin(max_identical_tool_calls=2)
            ctx = _DummyCtx("inv-loop-1")
            tool = _DummyTool("check_carrier_api")
            args = {"parcel_id": "KST-4082"}

            r1 = await plugin.before_tool_callback(
                tool=tool, tool_args=args, tool_context=ctx
            )
            r2 = await plugin.before_tool_callback(
                tool=tool, tool_args=args, tool_context=ctx
            )
            r3 = await plugin.before_tool_callback(
                tool=tool, tool_args=args, tool_context=ctx
            )
            self.assertIsNone(r1)
            self.assertIsNone(r2)
            self.assertIsNotNone(r3)
            self.assertEqual(r3["status"], "circuit_open")
            self.assertEqual(
                r3["escalation_code"], "LOOP_BREAKER_TRIPPED"
            )

            # Next model turn short-circuits immediately
            short = await plugin.before_model_callback(
                callback_context=ctx, llm_request={}
            )
            self.assertIsNotNone(short)

            await plugin.after_run_callback(invocation_context=ctx)
            self.assertFalse(
                plugin.get_snapshot("inv-loop-1")["breaker_tripped"]
            )

        asyncio.run(_run())

    def test_non_idempotent_write_retry_refused(self) -> None:
        async def _run() -> None:
            plugin = DispatchLoopBreakerPlugin()
            ctx = _DummyCtx("inv-write-1")
            tool = _DummyTool("issue_delay_credit")
            args = {"parcel_id": "KST-4082", "amount_usd": 25}

            first = await plugin.before_tool_callback(
                tool=tool, tool_args=args, tool_context=ctx
            )
            second = await plugin.before_tool_callback(
                tool=tool, tool_args=args, tool_context=ctx
            )
            self.assertIsNone(first)
            self.assertIsNotNone(second)
            self.assertEqual(second["status"], "retry_refused")
            self.assertEqual(
                second["escalation_code"], "NON_IDEMPOTENT_RETRY_REFUSED"
            )

            async def slow_write() -> dict[str, str]:
                await asyncio.sleep(0.06)
                return {"ok": "yes"}

            res = await run_tool_with_timeout(
                slow_write,
                tool_name="issue_delay_credit",
                timeout_s=0.02,
                idempotent=False,
                max_attempts=3,
            )
            self.assertEqual(res["status"], "retry_refused")
            self.assertEqual(res["attempts"], 1)
            self.assertEqual(
                res["error_code"], "NON_IDEMPOTENT_RETRY_BLOCKED"
            )

        asyncio.run(_run())

    def test_idempotent_timeout_backoff_recovers(self) -> None:
        delays = bounded_backoff_delays(4, base_s=0.5, cap_s=2.0, seed=7)
        self.assertEqual(len(delays), 4)
        self.assertTrue(all(0.0 <= d <= 2.0 for d in delays))

        sim = asyncio.run(wb.simulate_slow_tool_timeout_and_backoff())
        self.assertEqual(sim["read_result"]["status"], "ok")
        self.assertEqual(sim["read_result"]["attempts"], 2)
        self.assertEqual(sim["write_result"]["status"], "retry_refused")

    def test_trace_attribution_and_stream_error_parser(self) -> None:
        before = wb.summarize_trace(wb.BEFORE_SPANS)
        after = wb.summarize_trace(wb.AFTER_SPANS)
        self.assertAlmostEqual(before["total_s"], 4.80)
        self.assertAlmostEqual(before["tool_wall_s"], 3.90)
        self.assertGreater(before["tool_pct"], 80.0)
        self.assertAlmostEqual(after["total_s"], 1.10)
        self.assertLess(after["total_s"], before["total_s"] / 4.0)

        t = parse_stream_chunk_error(
            {"errorCode": "429", "errorMessage": "429 RESOURCE_EXHAUSTED"}
        )
        self.assertEqual(t["kind"], "terminal_runtime_frame")
        self.assertEqual(t["code"], "429")

        e = parse_stream_chunk_error(
            {
                "id": "e1",
                "author": "kestrel_dispatch",
                "error_code": "TIMEOUT",
                "error_message": "slow",
            }
        )
        self.assertEqual(e["kind"], "adk_event_error")

    def test_six_error_signatures_and_cli_width(self) -> None:
        self.assertEqual(len(wb.ERROR_SIGNATURES), 6)
        ids = [c.case_id for c in wb.ERROR_SIGNATURES]
        self.assertEqual(ids, [f"ERR-0{i}" for i in range(1, 7)])

        proc = subprocess.run(
            [
                sys.executable,
                str(LAB_DIR / "triage_workbench.py"),
                "--step",
                "all",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("LOOP_BREAKER_TRIPPED", proc.stdout)
        self.assertIn("vpcServiceControlsUniqueId", proc.stdout)
        self.assertIn("does NOT stop a", proc.stdout)
        for idx, line in enumerate(proc.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                76,
                f"CLI line {idx} > 76 ({len(line)}): {line}",
            )

    def test_card_source_width_cleanup_and_zero_leaks(self) -> None:
        for fname in (
            "troubleshoot-field-card.md",
            "loop_breaker_plugin.py",
            "triage_workbench.py",
            "cleanup.sh",
            "test_troubleshoot_lab.py",
        ):
            text = (LAB_DIR / fname).read_text(encoding="utf-8")
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{fname}:{idx} > 76 ({len(line)}): {line}",
                )

        # Verify cleanup.sh passes bash -n and --dry-run
        chk = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        dry = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)

        # Zero leaks or Hebrew characters across lab files
        for path in LAB_DIR.iterdir():
            if not path.is_file() or path.name == Path(__file__).name:
                continue
            body = path.read_text(encoding="utf-8", errors="ignore")
            low = body.lower()
            for tok in FORBIDDEN_LEAK_TOKENS:
                self.assertNotIn(tok, low, f"Leak {tok!r} in {path.name}")
            for ch in body:
                self.assertFalse(
                    "\u0590" <= ch <= "\u05ff",
                    f"Hebrew char found in {path.name}",
                )

    @unittest.skipUnless(HAS_ADK, "Requires live google-adk==2.15.1")
    def test_real_adk_2_15_1_runner_plugin_and_llm_limit(self) -> None:
        from google.adk.agents.run_config import RunConfig
        from google.adk.models.base_llm import BaseLlm
        from google.adk.models.llm_response import LlmResponse
        from google.adk.plugins.base_plugin import BasePlugin
        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService
        from google.genai import types

        self.assertEqual(RunConfig().max_llm_calls, 500)

        plugin = DispatchLoopBreakerPlugin(
            max_identical_tool_calls=2, max_model_turns=6
        )
        self.assertIsInstance(plugin, BasePlugin)

        def check_carrier_api(parcel_id: str) -> dict[str, str]:
            """Check parcel status at carrier API."""
            return {"parcel_id": parcel_id, "status": "transient_retry"}

        class _LoopingStubLlm(BaseLlm):
            model: str = "stub-loop-llm"
            vary_args: bool = False
            counter: int = 0

            async def generate_content_async(
                self, llm_request: object, stream: bool = False
            ):
                del llm_request, stream
                self.counter += 1
                pid = (
                    f"KST-{4080 + self.counter}"
                    if self.vary_args
                    else "KST-4082"
                )
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part.from_function_call(
                                name="check_carrier_api",
                                args={"parcel_id": pid},
                            )
                        ],
                    ),
                    turn_complete=True,
                )

        async def _run_real_adk() -> None:
            # 1) Plugin stops identical loop on call #3 via App(plugins)
            app = build_guarded_adk_app(
                plugin=plugin,
                model=_LoopingStubLlm(vary_args=False),
                tools=[check_carrier_api],
            )
            sess_svc = InMemorySessionService()
            await sess_svc.create_session(
                app_name=app.name, user_id="u1", session_id="s1"
            )
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                runner = Runner(app=app, session_service=sess_svc)
            dep_msgs = [
                str(w.message)
                for w in caught
                if issubclass(w.category, DeprecationWarning)
                and "plugins" in str(w.message).lower()
            ]
            self.assertEqual(dep_msgs, [])

            texts: list[str] = []
            async for event in runner.run_async(
                user_id="u1",
                session_id="s1",
                new_message=types.Content(
                    role="user",
                    parts=[types.Part.from_text(text="Track KST-4082")],
                ),
                run_config=build_safe_run_config(max_llm_calls=6),
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.text:
                            texts.append(part.text)
            joined = " ".join(texts)
            self.assertIn("LOOP_BREAKER_TRIPPED", joined)

            # 2) Varying-arg loop hits real ADK RunConfig(max_llm_calls=2)
            app2 = build_guarded_adk_app(
                plugin=DispatchLoopBreakerPlugin(
                    max_identical_tool_calls=5, max_model_turns=10
                ),
                model=_LoopingStubLlm(vary_args=True),
                tools=[check_carrier_api],
            )
            await sess_svc.create_session(
                app_name=app2.name, user_id="u1", session_id="s2"
            )
            runner2 = Runner(app=app2, session_service=sess_svc)
            with self.assertRaises(LlmCallsLimitExceededError):
                async for _ in runner2.run_async(
                    user_id="u1",
                    session_id="s2",
                    new_message=types.Content(
                        role="user",
                        parts=[types.Part.from_text(text="Loop forever")],
                    ),
                    run_config=build_safe_run_config(max_llm_calls=2),
                ):
                    pass

        asyncio.run(_run_real_adk())


if __name__ == "__main__":
    unittest.main()
