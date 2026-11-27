"""Comprehensive unit tests for Lesson L10.2 Lab Rehearsal 2.

Verified under BOTH:
  - python3 -m unittest -v test_lab2_rehearsal.py
  - uv run --with "google-adk[eval]==2.15.1" --with pytest pytest -v
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
import subprocess
import sys
import unittest
import warnings

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from broken import agent as broken_agent  # noqa: E402
from broken import tools as broken_tools  # noqa: E402
from fixed import agent as fixed_agent  # noqa: E402
from fixed import tools as fixed_tools  # noqa: E402
import grade_lab2  # noqa: E402

HAS_ADK = fixed_agent.HAS_ADK and grade_lab2.HAS_ADK_EVAL

FORBIDDEN_DOMAINS = (
    "kestrel" + "couriers.com",
)


class TestLab2Rehearsal(unittest.TestCase):
    """Verify broken (0/100) vs fixed (100/100), live ADK, width, leaks."""

    def test_broken_repo_fails_all_three_bugs_zero_of_100(self) -> None:
        b1 = grade_lab2.grade_bug1("broken")
        b2 = grade_lab2.grade_bug2("broken")
        b3 = grade_lab2.grade_bug3("broken")
        self.assertEqual(sum(c.points for c in b1), 0)
        self.assertEqual(sum(c.points for c in b2), 0)
        self.assertEqual(sum(c.points for c in b3), 0)

        proc = subprocess.run(
            [
                sys.executable,
                str(LAB_DIR / "grade_lab2.py"),
                "--target",
                "broken",
                "--step",
                "all",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("FINAL SCORE (broken): 0/100 FAIL", proc.stdout)

    def test_fixed_repo_passes_all_three_bugs_100_of_100(self) -> None:
        b1 = grade_lab2.grade_bug1("fixed")
        b2 = grade_lab2.grade_bug2("fixed")
        b3 = grade_lab2.grade_bug3("fixed")
        self.assertEqual(sum(c.points for c in b1), 35)
        self.assertEqual(sum(c.points for c in b2), 35)
        self.assertEqual(sum(c.points for c in b3), 30)

        proc = subprocess.run(
            [
                sys.executable,
                str(LAB_DIR / "grade_lab2.py"),
                "--target",
                "fixed",
                "--step",
                "all",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("FINAL SCORE (fixed): 100/100 PASS", proc.stdout)

    def test_bug1_tool_contracts_broken_vs_fixed(self) -> None:
        bad_hold = broken_tools.lookup_customs_hold("KC-44102")
        self.assertEqual(bad_hold.get("duty_cents"), "4500")
        self.assertNotIn("amount_usd", bad_hold)
        self.assertEqual(broken_tools.lookup_customs_hold("KC-99999"), {})

        good_hold = fixed_tools.lookup_customs_hold("KC-44102")
        self.assertIsInstance(good_hold["amount_usd"], float)
        self.assertEqual(good_hold["amount_usd"], 45.0)
        good_miss = fixed_tools.lookup_customs_hold("KC-99999")
        self.assertEqual(good_miss["status"], "NOT_FOUND")
        self.assertEqual(good_miss["error_code"], "PARCEL_UNKNOWN")

    def test_bug2_bounds_and_plugin_callbacks_offline(self) -> None:
        self.assertEqual(broken_agent.build_run_config().max_llm_calls, 0)
        self.assertIsNone(
            broken_agent.get_runtime_metadata()["loop_max_iterations"]
        )
        self.assertEqual(fixed_agent.build_run_config().max_llm_calls, 6)
        self.assertEqual(
            fixed_agent.get_runtime_metadata()["loop_max_iterations"], 3
        )
        with self.assertRaises(ValueError):
            fixed_agent.build_run_config(max_llm_calls=0)

        class _T:
            def __init__(self, name: str) -> None:
                self.name = name

        class _C:
            def __init__(self, iid: str) -> None:
                self.invocation_id = iid

        async def _check() -> None:
            plg = fixed_agent.CustomsLoopBreakerPlugin(
                max_identical_calls=2
            )
            ctx = _C("inv-offline-1")
            poll = _T("poll_broker_clearance")
            write = _T("release_customs_hold")
            self.assertIsNone(
                await plg.before_tool_callback(
                    tool=poll, tool_args={"parcel_id": "KC-44102"},
                    tool_context=ctx,
                )
            )
            self.assertIsNone(
                await plg.before_tool_callback(
                    tool=poll, tool_args={"parcel_id": "KC-44102"},
                    tool_context=ctx,
                )
            )
            c3 = await plg.before_tool_callback(
                tool=poll, tool_args={"parcel_id": "KC-44102"},
                tool_context=ctx,
            )
            self.assertIsNotNone(c3)
            self.assertEqual(c3["escalation_code"], "LOOP_BREAKER_TRIPPED")
            self.assertIsNotNone(
                await plg.before_model_callback(
                    callback_context=ctx, llm_request={}
                )
            )
            self.assertIsNone(
                await plg.before_tool_callback(
                    tool=write,
                    tool_args={"parcel_id": "KC-44102", "amount_usd": 45.0},
                    tool_context=ctx,
                )
            )
            w2 = await plg.before_tool_callback(
                tool=write,
                tool_args={"parcel_id": "KC-44102", "amount_usd": 45.0},
                tool_context=ctx,
            )
            self.assertIsNotNone(w2)
            self.assertEqual(
                w2["escalation_code"], "NON_IDEMPOTENT_RETRY_REFUSED"
            )
            await plg.after_run_callback(invocation_context=ctx)

        asyncio.run(_check())

    def test_shell_scripts_syntax_and_dry_run(self) -> None:
        scripts = (
            LAB_DIR / "cleanup.sh",
            LAB_DIR / "broken" / "fix_iam.sh",
            LAB_DIR / "fixed" / "fix_iam.sh",
        )
        for sh in scripts:
            chk = subprocess.run(
                ["bash", "-n", str(sh)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, f"{sh}: {chk.stderr}")

        dry_fix = subprocess.run(
            ["bash", str(LAB_DIR / "fixed" / "fix_iam.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("principal://", dry_fix.stdout)
        self.assertIn("roles/secretmanager.secretAccessor", dry_fix.stdout)
        self.assertIn("roles/aiplatform.user", dry_fix.stdout)
        self.assertIn("roles/cloudtrace.agent", dry_fix.stdout)
        self.assertIn("--no-allow-unauthenticated", dry_fix.stdout)
        self.assertIn("--session_service_uri", dry_fix.stdout)
        for idx, line in enumerate(dry_fix.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                76,
                f"fix_iam.sh --dry-run:{idx} ({len(line)}): {line}",
            )

        dry_clean = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry_clean.stdout)

    def test_files_and_cli_outputs_width_and_leaks(self) -> None:
        text_files = [
            p
            for p in LAB_DIR.rglob("*")
            if p.is_file()
            and "__pycache__" not in p.parts
            and ".pytest_cache" not in p.parts
            and p.suffix in {".py", ".md", ".sh", ".json"}
        ]
        hebrew_re = re.compile(r"[\u0590-\u05FF]")
        b_word = "bon" + "us"
        b_re = re.compile(r"\b" + b_word + r"\b", re.IGNORECASE)
        for path in text_files:
            raw = path.read_text(encoding="utf-8")
            self.assertIsNone(hebrew_re.search(raw), f"Hebrew in {path}")
            self.assertIsNone(b_re.search(raw), f"Forbidden word in {path}")
            low = raw.lower()
            for tok in FORBIDDEN_DOMAINS:
                self.assertNotIn(tok, low, f"Bad domain {tok!r} in {path}")
            for idx, line in enumerate(raw.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.relative_to(LAB_DIR)}:{idx} ({len(line)}): "
                    f"{line}",
                )

        for target in ("broken", "fixed"):
            for step in ("triage", "bug1", "bug2", "bug3", "all"):
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(LAB_DIR / "grade_lab2.py"),
                        "--target",
                        target,
                        "--step",
                        step,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                for idx, line in enumerate(proc.stdout.splitlines(), 1):
                    self.assertLessEqual(
                        len(line),
                        76,
                        f"CLI {target}/{step}:{idx} ({len(line)}): {line}",
                    )

    @unittest.skipUnless(HAS_ADK, "google-adk[eval]==2.15.1 not installed")
    def test_live_adk_2_15_1_eval_app_plugins_and_limit_error(self) -> None:
        from google.adk.agents.invocation_context import (
            LlmCallsLimitExceededError,
        )
        from google.adk.models.base_llm import BaseLlm
        from google.adk.models.llm_response import LlmResponse
        from google.adk.sessions import InMemorySessionService
        from google.genai import types

        # 1) Live TrajectoryEvaluator: EXACT fails (0.0), ANY_ORDER passes
        self.assertEqual(grade_lab2._eval_parallel_trajectory("EXACT"), 0.0)
        self.assertEqual(
            grade_lab2._eval_parallel_trajectory("ANY_ORDER"), 1.0
        )

        # 2) Broken Runner(plugins=...) emits DeprecationWarning;
        #    Fixed App(plugins=[...]) + Runner(app=app) emits ZERO warnings!
        with warnings.catch_warnings(record=True) as w_broken:
            warnings.simplefilter("always")
            broken_agent.build_runner(use_loop=False)
        broken_deps = [
            str(w.message)
            for w in w_broken
            if issubclass(w.category, DeprecationWarning)
            and "plugins" in str(w.message).lower()
        ]
        self.assertGreaterEqual(len(broken_deps), 1)

        with warnings.catch_warnings(record=True) as w_fixed:
            warnings.simplefilter("always")
            fixed_runner_check = fixed_agent.build_runner(use_loop=False)
        fixed_deps = [
            str(w.message)
            for w in w_fixed
            if issubclass(w.category, DeprecationWarning)
        ]
        self.assertEqual(fixed_deps, [])
        self.assertEqual(fixed_runner_check.app.name, fixed_agent.APP_NAME)
        self.assertEqual(len(fixed_runner_check.app.plugins), 1)

        # 3) Verify LoopAgent max_iterations (broken None vs fixed 3)
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            bad_loop = broken_agent.build_loop_agent()
            good_loop = fixed_agent.build_loop_agent()
        self.assertIsNone(bad_loop.max_iterations)
        self.assertEqual(good_loop.max_iterations, 3)

        # 4) Live Runner execution with looping stub LLM
        class _LoopingStubLlm(BaseLlm):
            model: str = "stub-customs-llm"
            vary_args: bool = False
            counter: int = 0

            async def generate_content_async(
                self, llm_request: object, stream: bool = False
            ):
                del llm_request, stream
                self.counter += 1
                pid = (
                    f"KC-{44100 + self.counter}"
                    if self.vary_args
                    else "KC-44102"
                )
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part.from_function_call(
                                name="poll_broker_clearance",
                                args={"parcel_id": pid},
                            )
                        ],
                    ),
                    turn_complete=True,
                )

        async def _run_live() -> None:
            svc = InMemorySessionService()
            # 4a) Identical loop stopped on call 3 by CustomsLoopBreaker
            with warnings.catch_warnings(record=True) as w_run:
                warnings.simplefilter("always")
                runner1 = fixed_agent.build_runner(
                    session_service=svc,
                    model=_LoopingStubLlm(vary_args=False),
                    use_loop=False,
                )
            self.assertEqual(
                [
                    w
                    for w in w_run
                    if issubclass(w.category, DeprecationWarning)
                ],
                [],
            )
            await svc.create_session(
                app_name=fixed_agent.APP_NAME, user_id="u1", session_id="s1"
            )
            texts: list[str] = []
            async for ev in runner1.run_async(
                user_id="u1",
                session_id="s1",
                new_message=types.Content(
                    role="user",
                    parts=[types.Part.from_text(text="Poll KC-44102")],
                ),
                run_config=fixed_agent.build_run_config(max_llm_calls=6),
            ):
                if ev.content and ev.content.parts:
                    for part in ev.content.parts:
                        if part.text:
                            texts.append(part.text)
            self.assertIn("LOOP_BREAKER_TRIPPED", " ".join(texts))

            # 4b) Varying-arg loop hits RunConfig(max_llm_calls=6)
            runner2 = fixed_agent.build_runner(
                session_service=svc,
                model=_LoopingStubLlm(vary_args=True),
                plugin=fixed_agent.CustomsLoopBreakerPlugin(
                    max_identical_calls=10
                ),
                use_loop=False,
            )
            await svc.create_session(
                app_name=fixed_agent.APP_NAME, user_id="u1", session_id="s2"
            )
            with self.assertRaises(LlmCallsLimitExceededError):
                async for _ in runner2.run_async(
                    user_id="u1",
                    session_id="s2",
                    new_message=types.Content(
                        role="user",
                        parts=[types.Part.from_text(text="Poll endlessly")],
                    ),
                    run_config=fixed_agent.build_run_config(
                        max_llm_calls=6
                    ),
                ):
                    pass

        asyncio.run(_run_live())


if __name__ == "__main__":
    unittest.main()
