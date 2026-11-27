#!/usr/bin/env python3
"""Kestrel Couriers Dispatch private customs & PII triage agent (Lesson L4.3).

Calls a self-hosted small open model (google/gemma-4-E4B-it via vLLM) on a
private Google Cloud endpoint using short-lived IAM bearer tokens (OIDC ID
token for Cloud Run internal, or OAuth2 access token for Agent Platform PSC).
Never uses static API keys.

Usage:
  Live call inside VPC (Cloud Run --ingress=internal):
      python3 kestrel_private_agent.py --base-url https://<svc>.run.app/v1

  Live network-perimeter probe from outside VPC (expects HTTP 404):
      python3 kestrel_private_agent.py --base-url https://<svc>.run.app/v1 --probe-public

  Show ADK LlmAgent + LiteLlm wiring for self-hosted vLLM:
      python3 kestrel_private_agent.py --base-url https://<svc>.run.app/v1 --show-adk

  Local loopback self-test (no GCP / no GPU spend — dev/CI verification only):
      python3 kestrel_private_agent.py --self-test
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_MODEL = "google/gemma-4-E4B-it"
DEFAULT_TIMEOUT_S = 580.0

SAMPLE_MANIFEST = {
    "parcel_id": "KC-77409",
    "route": "LHR -> JFK (Cold-Chain Priority)",
    "recipient_name": "Dana Mercer",
    "recipient_phone": "+1-555-019-4821",
    "tax_id": "TIN-884-21-9034",
    "declared_item": "Insulin vials (2-8C thermal pack)",
    "customs_note": "Missing signed cold-chain HS-3004 invoice copy.",
}

SYSTEM_PROMPT = (
    "You are Kestrel Couriers' private customs triage agent running inside "
    "Kestrel's VPC. Classify the parcel hold and REDACT all personal PII "
    "(names, phone numbers, tax IDs). Return ONLY valid JSON with keys: "
    "parcel_id, routing_queue (CUSTOMS_DOCS | COLD_CHAIN_ESC | STANDARD), "
    "hold_reason (max 48 chars, no PII), pii_redacted (boolean), and "
    "confidence (0.0-1.0)."
)

RAW_PII_PATTERNS = (
    r"Dana\s+Mercer",
    r"555-019-4821",
    r"TIN-884-21-9034",
)


def normalize_base_url(url: str) -> str:
    """Ensure base_url ends with /v1 for OpenAI-compatible vLLM routes."""
    cleaned = url.strip().rstrip("/")
    if not cleaned.endswith("/v1"):
        cleaned = f"{cleaned}/v1"
    return cleaned


def service_audience(base_url: str) -> str:
    """Extract Cloud Run root URL (audience) from a /v1 OpenAI-compatible URL."""
    cleaned = base_url.strip().rstrip("/")
    if cleaned.endswith("/v1"):
        return cleaned[:-3]
    return cleaned


def fetch_iam_token(audience: str, auth_mode: str = "id-token") -> str:
    """Fetch a short-lived Google Cloud IAM token (never a static API key).

    - id-token: OIDC identity token for Cloud Run (`roles/run.invoker`).
    - access-token: OAuth2 access token for Agent Platform PSC endpoints.
    """
    if auth_mode == "access-token":
        try:
            import google.auth  # type: ignore
            import google.auth.transport.requests  # type: ignore

            creds, _ = google.auth.default()
            creds.refresh(google.auth.transport.requests.Request())
            if creds.token:
                return str(creds.token)
        except Exception:
            pass
        return _run_gcloud_token(["gcloud", "auth", "print-access-token"])

    # 1. Production Google Auth library (ADC / GCE / Cloud Run / GKE Workload ID)
    try:
        from google.auth.transport.requests import Request  # type: ignore
        from google.oauth2 import id_token  # type: ignore

        token = id_token.fetch_id_token(Request(), audience)
        if token:
            return str(token)
    except Exception:
        pass

    # 2. Compute Engine / Cloud Run metadata server (inside GCP VPC)
    meta_url = (
        "http://metadata.google.internal/computeMetadata/v1/instance/"
        f"service-accounts/default/identity?audience={audience}&format=full"
    )
    try:
        req = urllib.request.Request(meta_url, headers={"Metadata-Flavor": "Google"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            tok = resp.read().decode("utf-8").strip()
            if tok:
                return tok
    except Exception:
        pass

    # 3. gcloud CLI fallback (service-account scoped audience first, then user ADC)
    try:
        return _run_gcloud_token(
            ["gcloud", "auth", "print-identity-token", f"--audiences={audience}"]
        )
    except RuntimeError:
        return _run_gcloud_token(["gcloud", "auth", "print-identity-token"])


def _run_gcloud_token(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    tok = proc.stdout.strip()
    if proc.returncode != 0 or not tok:
        err = proc.stderr.strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"Failed to obtain IAM token via {' '.join(cmd)}: {err}")
    return tok


def build_chat_payload(
    manifest: dict[str, Any],
    model: str = DEFAULT_MODEL,
    enable_thinking: bool = False,
) -> dict[str, Any]:
    """Build OpenAI-compatible vLLM chat completion payload for Gemma 4."""
    return {
        "model": model,
        "temperature": 0.0,
        "max_tokens": 256,
        "chat_template_kwargs": {"enable_thinking": enable_thinking},
        "skip_special_tokens": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(manifest, indent=2)},
        ],
    }


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from model output (raw or fenced)."""
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.S)
        if brace:
            text = brace.group(0)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Model response JSON must be an object")
    return data


def check_no_pii_leaked(result: dict[str, Any]) -> bool:
    """Confirm none of the raw customer PII tokens appear in the triage output."""
    serialized = json.dumps(result)
    return not any(re.search(pat, serialized, re.I) for pat in RAW_PII_PATTERNS)


def call_private_endpoint(
    base_url: str,
    token: str,
    manifest: dict[str, Any],
    model: str = DEFAULT_MODEL,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """POST a chat completion request to the self-hosted private endpoint."""
    endpoint = f"{normalize_base_url(base_url)}/chat/completions"
    payload = build_chat_payload(manifest, model=model)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    t0 = time.monotonic()
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                status = resp.status
                raw = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (403, 502, 503, 504) and attempt < 2:
                exc.close()
                time.sleep(5.0)
                continue
            raise
    else:
        assert last_err is not None
        raise last_err
    elapsed_ms = int((time.monotonic() - t0) * 1000)

    choices = raw.get("choices") or []
    content = ""
    if choices:
        content = str(choices[0].get("message", {}).get("content", ""))
    parsed = extract_json_object(content)
    usage = raw.get("usage") or {}
    return {
        "http_status": status,
        "latency_ms": elapsed_ms,
        "model": raw.get("model", model),
        "usage": usage,
        "triage": parsed,
        "pii_safe": check_no_pii_leaked(parsed),
    }


def probe_public_block(
    base_url: str,
    token: str,
    model: str = DEFAULT_MODEL,
    timeout_s: float = 20.0,
) -> dict[str, Any]:
    """Verify --ingress=internal blocks external callers BEFORE IAM check."""
    endpoint = f"{normalize_base_url(base_url)}/chat/completions"
    body = json.dumps(build_chat_payload(SAMPLE_MANIFEST, model=model)).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return {
                "http_status": resp.status,
                "blocked": False,
                "verdict": "UNEXPECTED_PUBLIC_ACCESS",
            }
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        verdict = (
            "BLOCKED_AT_PERIMETER_BEFORE_IAM"
            if code == 404
            else f"HTTP_{code}_REJECTED"
        )
        return {
            "http_status": code,
            "blocked": code in (403, 404),
            "verdict": verdict,
        }


def build_adk_agent_config(base_url: str, model: str = DEFAULT_MODEL) -> dict[str, Any]:
    """Return the exact ADK LlmAgent + LiteLlm configuration for vLLM."""
    return {
        "agent_name": "kestrel_private_customs_agent",
        "litellm_model": f"openai/{model}",
        "base_url": normalize_base_url(base_url),
        "auth_header": "Authorization: Bearer <short-lived IAM OIDC token>",
        "extra_body": {
            "chat_template_kwargs": {"enable_thinking": False},
            "skip_special_tokens": False,
        },
        "vertex_psc_alt": (
            "projects/<PROJECT_ID>/locations/<REGION>/endpoints/<ENDPOINT_ID>"
        ),
    }


def format_triage_report(result: dict[str, Any], endpoint_label: str) -> str:
    """Format a clean <= 76 char terminal report for 22 pt readability."""
    triage = result["triage"]
    usage = result.get("usage") or {}
    in_tok = usage.get("prompt_tokens", "-")
    out_tok = usage.get("completion_tokens", "-")
    pii_verdict = "PASS (0 raw PII)" if result["pii_safe"] else "FAIL (PII LEAK)"

    lines = [
        "=== KESTREL PRIVATE DISPATCH AGENT (SELF-HOSTED VPC INFERENCE) ===",
        f"Endpoint : {endpoint_label}",
        f"Model    : {result['model']}",
        f"Auth     : IAM Bearer Token (0 static keys) | HTTP {result['http_status']}",
        f"Latency  : {result['latency_ms']} ms | Tokens: {in_tok} in / {out_tok} out",
        "------------------------------------------------------------------",
        f"Parcel   : {triage.get('parcel_id', '?')}",
        f"Queue    : {triage.get('routing_queue', '?')}",
        f"Reason   : {str(triage.get('hold_reason', ''))[:52]}",
        f"Redacted : {triage.get('pii_redacted', False)} | Guard: {pii_verdict}",
        f"Conf     : {triage.get('confidence', '?')}",
        "==================================================================",
    ]
    return "\n".join(lines)


def format_adk_snippet(cfg: dict[str, Any]) -> str:
    """Format the <= 76 char ADK LlmAgent + LiteLlm wiring snippet."""
    lines = [
        "=== ADK LlmAgent -> PRIVATE SELF-HOSTED vLLM (ZERO STATIC KEYS) ===",
        "from google.adk.agents import LlmAgent",
        "from google.adk.models.lite_llm import LiteLlm",
        "",
        "private_gemma = LiteLlm(",
        f'    model="{cfg["litellm_model"]}",',
        f'    base_url="{cfg["base_url"]}",',
        '    extra_headers={"Authorization": f"Bearer {iam_id_token}"},',
        "    extra_body={",
        '        "chat_template_kwargs": {"enable_thinking": False},',
        '        "skip_special_tokens": False,',
        "    },",
        ")",
        "dispatch_agent = LlmAgent(",
        f'    name="{cfg["agent_name"]}",',
        "    model=private_gemma,",
        '    instruction="Classify Kestrel customs holds and redact PII.",',
        ")",
        "===================================================================",
    ]
    return "\n".join(lines)


class _SelfTestHandler(http.server.BaseHTTPRequestHandler):
    """In-process mock vLLM handler strictly for local --self-test verification."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:
        auth = self.headers.get("Authorization", "")
        if self.path != "/v1/chat/completions" or not auth.startswith("Bearer "):
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"error":"missing bearer token"}')
            return
        length = int(self.headers.get("Content-Length", "0"))
        req_body = json.loads(self.rfile.read(length).decode("utf-8"))
        triage_reply = {
            "parcel_id": "KC-77409",
            "routing_queue": "COLD_CHAIN_ESC",
            "hold_reason": "Missing signed cold-chain HS-3004 invoice",
            "pii_redacted": True,
            "confidence": 0.96,
        }
        resp = {
            "id": "chatcmpl-selftest-01",
            "object": "chat.completion",
            "model": req_body.get("model", DEFAULT_MODEL),
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(triage_reply),
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 118,
                "completion_tokens": 42,
                "total_tokens": 160,
            },
        }
        payload = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def run_self_test() -> int:
    """Run local loopback verification without burning GPU quota."""
    with socketserver.TCPServer(("127.0.0.1", 0), _SelfTestHandler) as srv:
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}/v1"
            res = call_private_endpoint(
                base_url=url,
                token="selftest-ephemeral-iam-token",
                manifest=SAMPLE_MANIFEST,
            )
            print(format_triage_report(res, f"loopback:{port}/v1 [SELF-TEST]"))
            assert res["http_status"] == 200
            assert res["pii_safe"] is True
            assert res["triage"]["parcel_id"] == "KC-77409"
            return 0
        finally:
            srv.shutdown()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default=os.environ.get("KESTREL_PRIVATE_MODEL_URL", ""),
        help="Private endpoint base URL (e.g. https://<svc>.run.app/v1)",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--auth-mode",
        choices=("id-token", "access-token"),
        default="id-token",
        help="id-token for Cloud Run; access-token for Agent Platform PSC.",
    )
    parser.add_argument(
        "--probe-public",
        action="store_true",
        help="Test public call to --ingress=internal endpoint (expects 404).",
    )
    parser.add_argument(
        "--show-adk",
        action="store_true",
        help="Print exact ADK LlmAgent + LiteLlm config and exit.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run local 127.0.0.1 loopback check (zero GCP calls / $0 GPU).",
    )
    parser.add_argument("--json-out", default="", help="Optional JSON output path.")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if args.show_adk:
        url = args.base_url or "https://kestrel-gemma4-private.run.app/v1"
        print(format_adk_snippet(build_adk_agent_config(url, model=args.model)))
        return 0

    if not args.base_url:
        print("Error: set --base-url or KESTREL_PRIVATE_MODEL_URL", file=sys.stderr)
        return 2

    aud = service_audience(args.base_url)
    token = fetch_iam_token(aud, auth_mode=args.auth_mode)

    if args.probe_public:
        probe = probe_public_block(args.base_url, token, model=args.model)
        print("=== EXTERNAL NETWORK-PERIMETER PROBE (--ingress=internal) ===")
        print(f"Target  : {normalize_base_url(args.base_url)}/chat/completions")
        print("Auth    : Valid IAM OIDC Bearer Token attached")
        print(f"Result  : HTTP {probe['http_status']} -> {probe['verdict']}")
        print("Why     : Cloud Run evaluates --ingress=internal BEFORE IAM.")
        print("=============================================================")
        probe_out = args.json_out or os.environ.get("KESTREL_PROBE_JSON_OUT", "")
        if probe_out:
            with open(probe_out, "w", encoding="utf-8") as fh:
                json.dump(probe, fh, indent=2)
        return 0 if probe["blocked"] else 1

    res = call_private_endpoint(
        base_url=args.base_url,
        token=token,
        manifest=SAMPLE_MANIFEST,
        model=args.model,
    )
    print(format_triage_report(res, normalize_base_url(args.base_url)))
    triage_out = args.json_out or os.environ.get("KESTREL_TRIAGE_JSON_OUT", "")
    if triage_out:
        with open(triage_out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=2)
    return 0 if res["pii_safe"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
