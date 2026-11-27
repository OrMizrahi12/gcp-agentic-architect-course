#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson L4.3 starter assets.

Spins up an in-process HTTP server on 127.0.0.1 to verify payload shape,
IAM Bearer header enforcement, JSON parsing, PII redaction, HTTP 404
perimeter probe handling, 22 pt terminal width (<= 76 chars), shell syntax,
and leak hygiene without burning cloud GPU quota.
"""

from __future__ import annotations

import http.server
import json
import socketserver
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from typing import Any

ASSET_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ASSET_DIR))

import kestrel_private_agent as kpa  # noqa: E402


class _RecordingServer(socketserver.TCPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_cls: type) -> None:
        super().__init__(server_address, handler_cls)
        self.captured_requests: list[dict[str, Any]] = []
        self.force_status: int | None = None


class _MockVllmHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:
        srv: _RecordingServer = self.server  # type: ignore[assignment]
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8")
        srv.captured_requests.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization", ""),
                "body": json.loads(raw_body) if raw_body else {},
            }
        )
        if srv.force_status is not None:
            self.send_response(srv.force_status)
            self.end_headers()
            self.wfile.write(b"Not Found")
            return

        if not self.headers.get("Authorization", "").startswith("Bearer "):
            self.send_response(401)
            self.end_headers()
            return

        reply = {
            "id": "chatcmpl-unit-01",
            "model": kpa.DEFAULT_MODEL,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": (
                            "```json\n"
                            '{"parcel_id":"KC-77409",'
                            '"routing_queue":"COLD_CHAIN_ESC",'
                            '"hold_reason":"Missing signed HS-3004 invoice",'
                            '"pii_redacted":true,'
                            '"confidence":0.95}\n'
                            "```"
                        ),
                    },
                }
            ],
            "usage": {"prompt_tokens": 110, "completion_tokens": 38},
        }
        data = json.dumps(reply).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class TestPrivateSelfHostAssets(unittest.TestCase):
    def setUp(self) -> None:
        self.srv = _RecordingServer(("127.0.0.1", 0), _MockVllmHandler)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()

    def test_01_live_loopback_call_and_bearer_auth(self) -> None:
        res = kpa.call_private_endpoint(
            base_url=f"http://127.0.0.1:{self.port}",
            token="mock-iam-oidc-token-xyz",
            manifest=kpa.SAMPLE_MANIFEST,
        )
        self.assertEqual(res["http_status"], 200)
        self.assertTrue(res["pii_safe"])
        self.assertEqual(res["triage"]["parcel_id"], "KC-77409")
        self.assertEqual(res["triage"]["routing_queue"], "COLD_CHAIN_ESC")

        self.assertEqual(len(self.srv.captured_requests), 1)
        req = self.srv.captured_requests[0]
        self.assertEqual(req["path"], "/v1/chat/completions")
        self.assertEqual(req["auth"], "Bearer mock-iam-oidc-token-xyz")
        self.assertEqual(req["body"]["model"], "google/gemma-4-E4B-it")
        self.assertFalse(req["body"]["skip_special_tokens"])
        self.assertIn("enable_thinking", req["body"]["chat_template_kwargs"])

    def test_02_pii_leak_detector_catches_raw_fields(self) -> None:
        leaked = {"parcel_id": "KC-77409", "hold_reason": "Call Dana Mercer"}
        self.assertFalse(kpa.check_no_pii_leaked(leaked))
        leaked_tax = {"parcel_id": "KC-77409", "hold_reason": "TIN-884-21-9034"}
        self.assertFalse(kpa.check_no_pii_leaked(leaked_tax))
        clean = {"parcel_id": "KC-77409", "hold_reason": "Missing invoice copy"}
        self.assertTrue(kpa.check_no_pii_leaked(clean))

    def test_03_probe_public_detects_404_network_perimeter_block(self) -> None:
        self.srv.force_status = 404
        probe = kpa.probe_public_block(
            base_url=f"http://127.0.0.1:{self.port}/v1",
            token="valid-iam-token",
        )
        self.assertEqual(probe["http_status"], 404)
        self.assertTrue(probe["blocked"])
        self.assertEqual(probe["verdict"], "BLOCKED_AT_PERIMETER_BEFORE_IAM")

    def test_04_url_and_audience_normalization(self) -> None:
        url = "https://kestrel-gemma4-private-abc.run.app/"
        self.assertEqual(
            kpa.normalize_base_url(url),
            "https://kestrel-gemma4-private-abc.run.app/v1",
        )
        self.assertEqual(
            kpa.service_audience("https://kestrel-gemma4-private-abc.run.app/v1"),
            "https://kestrel-gemma4-private-abc.run.app",
        )

    def test_05_adk_config_and_terminal_width_le_76(self) -> None:
        cfg = kpa.build_adk_agent_config("https://kestrel-gemma4-private.run.app")
        self.assertEqual(cfg["litellm_model"], "openai/google/gemma-4-E4B-it")
        self.assertTrue(cfg["base_url"].endswith("/v1"))

        snippet = kpa.format_adk_snippet(cfg)
        for line in snippet.splitlines():
            self.assertLessEqual(len(line), 76, f"ADK line >76 chars: {line}")

        res = kpa.call_private_endpoint(
            base_url=f"http://127.0.0.1:{self.port}/v1",
            token="tok",
            manifest=kpa.SAMPLE_MANIFEST,
        )
        report = kpa.format_triage_report(res, "https://kestrel-gemma4.run.app/v1")
        for line in report.splitlines():
            self.assertLessEqual(len(line), 76, f"Report line >76 chars: {line}")

    def test_06_cli_self_test_and_show_adk_exit_zero(self) -> None:
        p1 = subprocess.run(
            [sys.executable, str(ASSET_DIR / "kestrel_private_agent.py"), "--self-test"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p1.returncode, 0, p1.stderr)
        self.assertIn("PASS (0 raw PII)", p1.stdout)

        p2 = subprocess.run(
            [sys.executable, str(ASSET_DIR / "kestrel_private_agent.py"), "--show-adk"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertIn("LiteLlm(", p2.stdout)

    def test_07_decision_card_width_and_exam_traps(self) -> None:
        card = (ASSET_DIR / "self-host-decision-card.md").read_text(encoding="utf-8")
        for idx, line in enumerate(card.splitlines(), 1):
            self.assertLessEqual(len(line), 76, f"Card line {idx} >76 chars: {line}")
        for trap in ("TRAP 1", "TRAP 2", "TRAP 3", "TRAP 4"):
            self.assertIn(trap, card)

    def test_08_deploy_script_syntax_and_dry_run_modes(self) -> None:
        deploy_sh = ASSET_DIR / "deploy_private_model.sh"
        chk = subprocess.run(["bash", "-n", str(deploy_sh)], capture_output=True, text=True)
        self.assertEqual(chk.returncode, 0, chk.stderr)

        cr = subprocess.run(
            ["bash", str(deploy_sh), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cr.returncode, 0, cr.stderr)
        self.assertIn("--ingress=internal", cr.stdout)
        self.assertIn("--no-allow-unauthenticated", cr.stdout)
        self.assertIn("--no-gpu-zonal-redundancy", cr.stdout)
        self.assertIn("google/gemma-4-E4B-it", cr.stdout)

        psc = subprocess.run(
            ["bash", str(deploy_sh), "--mode", "vertex-psc", "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(psc.returncode, 0, psc.stderr)
        self.assertIn("enablePrivateServiceConnect", psc.stdout)
        self.assertIn("serviceAttachment", psc.stdout)

    def test_09_cleanup_script_syntax_dry_run_and_undeploy_order(self) -> None:
        cleanup_sh = ASSET_DIR / "cleanup.sh"
        chk = subprocess.run(["bash", "-n", str(cleanup_sh)], capture_output=True, text=True)
        self.assertEqual(chk.returncode, 0, chk.stderr)

        dry = subprocess.run(
            ["bash", str(cleanup_sh), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("gcloud run services delete", dry.stdout)
        self.assertIn("undeploy-model", dry.stdout)
        self.assertIn("$0.00/hr", dry.stdout)
        self.assertLess(
            dry.stdout.index("undeploy-model"),
            dry.stdout.index("endpoints delete"),
        )

    def test_10_zero_forbidden_leaks_in_starter_assets(self) -> None:
        forbidden = (
            "kestrelcouriers.com",
            "AIzaSy",
            "sk-proj-",
            "ghp_",
            "BEGIN PRIVATE KEY",
        )
        for path in ASSET_DIR.iterdir():
            if path.is_file() and path.suffix in (".py", ".sh", ".md"):
                content = path.read_text(encoding="utf-8")
                low = content.lower()
                for token in forbidden:
                    if path.name == "test_private_agent.py":
                        continue
                    self.assertNotIn(
                        token.lower(),
                        low,
                        f"Forbidden token {token!r} found in {path.name}",
                    )


if __name__ == "__main__":
    unittest.main()
