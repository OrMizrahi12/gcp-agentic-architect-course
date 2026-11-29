#!/usr/bin/env python3
"""Preflight validator for Claude Code on Google Cloud environment settings.

Stdlib-only. Checks Google-managed Agent Platform (CLAUDE_CODE_USE_VERTEX=1)
or Anthropic-managed (CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1) configuration,
region/endpoint compatibility, pinned GA model IDs, deprecated env vars, and
Application Default Credentials (ADC) presence without printing secret values.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
REGION_RE = re.compile(r"^(global|us|eu|[a-z]+-[a-z]+[0-9]+)$")
WORKSPACE_ID_RE = re.compile(r"^wrkspc_[A-Za-z0-9_-]{6,}$")

# Models verified 2026-11-26 from Google Cloud & Anthropic official docs.
CLAUDE_5_PLUS_RE = re.compile(r"^claude-(?:opus|sonnet|haiku|fable|mythos)-5(?:-[0-9]+)?(?:\[1m\])?$")
CLAUDE_4_6_PLUS_RE = re.compile(
    r"^claude-(?:opus|sonnet|haiku|fable|mythos)-(?:4-[6-9]|5(?:-[0-9]+)?)(?:\[1m\])?$"
)
PRE_4_6_VERTEX_RE = re.compile(
    r"^claude-(?:opus|sonnet|haiku)-4(?:-[0-5])?@[0-9]{8}$"
)
PRE_4_6_HYPHEN_RE = re.compile(
    r"^claude-(?:opus|sonnet|haiku)-4(?:-[0-5])?-[0-9]{8}$"
)

SHUTDOWN_MODELS = {
    "claude-sonnet-4-5@20250929": "deprecated 2026-09-29, shutdown 2026-11-30 on Google Cloud",
    "claude-sonnet-4-5-20250929": "deprecated 2026-09-29, shutdown 2026-11-30 on Google Cloud",
    "claude-opus-4-5@20251101": "deprecated 2026-11-23, shutdown 2027-01-22 on Google Cloud",
    "claude-3-haiku@20240307": "shut down 2026-08-23 on Google Cloud",
    "claude-3-5-haiku@20241022": "shut down 2026-07-05 on Google Cloud",
}

PLACEHOLDER_VALUES = {
    "your-project-id",
    "my-project-id",
    "project-id",
    "example-project",
    "wrkspc_01exampleworkspace",
    "wrkspc_01abcdefghijklmn",
}


@dataclass
class CheckResult:
    offering: str = "unconfigured"
    passed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse simple shell export KEY=VALUE lines without executing shell code."""
    parsed: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        parsed[key] = val
    return parsed


def is_single_region(region: str) -> bool:
    return bool(REGION_RE.match(region)) and region not in ("global", "us", "eu")


def is_valid_model_id(model_id: str, offering: str) -> tuple[bool, str]:
    """Validate pinned model ID format for the chosen Google Cloud offering."""
    if not model_id or model_id in ("opus", "sonnet", "haiku", "fable", "default"):
        return False, f"unpinned alias {model_id!r}; pin an exact model ID instead"
    if CLAUDE_4_6_PLUS_RE.match(model_id):
        return True, "dateless pinned snapshot ID (Claude 4.6+)"
    if offering == "google-managed":
        if PRE_4_6_VERTEX_RE.match(model_id):
            return True, "dated Vertex/Agent Platform model ID (@YYYYMMDD)"
        if PRE_4_6_HYPHEN_RE.match(model_id):
            return (
                False,
                f"uses hyphen date ({model_id}); pre-4.6 models on Google-managed Agent Platform require '@' before YYYYMMDD",
            )
    elif offering == "anthropic-managed":
        if PRE_4_6_HYPHEN_RE.match(model_id):
            return True, "dated Claude API model ID (-YYYYMMDD)"
        if PRE_4_6_VERTEX_RE.match(model_id):
            return (
                False,
                f"uses '@' date ({model_id}); Anthropic-managed uses Claude API hyphen IDs (-YYYYMMDD)",
            )
    return False, f"unrecognized Claude model ID format: {model_id!r}"


def check_adc(env: dict[str, str], home: Path | None = None) -> tuple[bool, str]:
    """Check whether ADC credentials exist on disk without reading secret contents."""
    gac = env.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if gac:
        p = Path(gac).expanduser()
        if p.is_file():
            return True, f"GOOGLE_APPLICATION_CREDENTIALS file found ({p.name})"
        return False, f"GOOGLE_APPLICATION_CREDENTIALS points to missing file: {p}"

    base_home = home or Path.home()
    adc_path = base_home / ".config" / "gcloud" / "application_default_credentials.json"
    if adc_path.is_file():
        return True, "gcloud Application Default Credentials file found"
    return (
        False,
        "No ADC file found. Run: gcloud auth application-default login",
    )


def validate_environment(
    env: dict[str, str],
    *,
    check_adc_files: bool = True,
    home: Path | None = None,
) -> CheckResult:
    """Validate Claude Code on Google Cloud environment variables and ADC."""
    res = CheckResult()
    use_vertex = env.get("CLAUDE_CODE_USE_VERTEX", "").strip() == "1"
    use_anthropic_gcp = env.get("CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD", "").strip() == "1"

    if use_vertex and use_anthropic_gcp:
        res.offering = "conflict"
        res.warnings.append(
            "Both CLAUDE_CODE_USE_VERTEX=1 and CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1 are set; "
            "Anthropic-managed takes precedence, so unset the unused flag to avoid routing confusion."
        )
        res.offering = "anthropic-managed"
    elif use_anthropic_gcp:
        res.offering = "anthropic-managed"
    elif use_vertex:
        res.offering = "google-managed"
    else:
        res.errors.append(
            "Neither CLAUDE_CODE_USE_VERTEX=1 (Google-managed Agent Platform) nor "
            "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1 (Anthropic-managed) is set."
        )
        return res

    # Deprecated variable check
    if env.get("ANTHROPIC_SMALL_FAST_MODEL", "").strip():
        res.warnings.append(
            "ANTHROPIC_SMALL_FAST_MODEL is deprecated; set ANTHROPIC_DEFAULT_HAIKU_MODEL instead."
        )

    if res.offering == "google-managed":
        res.passed.append("Offering: Google-managed Agent Platform (CLAUDE_CODE_USE_VERTEX=1)")

        project_id = env.get("ANTHROPIC_VERTEX_PROJECT_ID", "").strip()
        if not project_id:
            res.errors.append("ANTHROPIC_VERTEX_PROJECT_ID is unset (required for Agent Platform).")
        elif project_id.lower() in PLACEHOLDER_VALUES:
            res.errors.append(
                f"ANTHROPIC_VERTEX_PROJECT_ID is still a placeholder ({project_id!r}); set your real GCP project ID."
            )
        elif not PROJECT_ID_RE.match(project_id):
            res.errors.append(
                f"ANTHROPIC_VERTEX_PROJECT_ID={project_id!r} is not a valid GCP project ID (6-30 lowercase letters, digits, hyphens)."
            )
        else:
            res.passed.append(f"ANTHROPIC_VERTEX_PROJECT_ID={project_id} (valid GCP project ID)")

        region = env.get("CLOUD_ML_REGION", "").strip()
        if not region:
            res.errors.append(
                "CLOUD_ML_REGION is unset (Claude Code silently falls back to us-east5, which cannot serve Claude 5+ models)."
            )
        elif not REGION_RE.match(region):
            res.errors.append(
                f"CLOUD_ML_REGION={region!r} is invalid (contains unsupported characters; Claude Code treats it as unset and falls back to us-east5)."
            )
        else:
            endpoint_kind = (
                "global endpoint (lowest base rate)"
                if region == "global"
                else "multi-region endpoint (+10% premium on Claude 4.5+)"
                if region in ("us", "eu")
                else "single-region endpoint (+10% premium; Claude 4.6 and earlier ONLY)"
            )
            res.passed.append(f"CLOUD_ML_REGION={region} ({endpoint_kind})")

        # Validate pinned models
        primary = env.get("ANTHROPIC_MODEL", "").strip()
        sonnet = env.get("ANTHROPIC_DEFAULT_SONNET_MODEL", "").strip()
        opus = env.get("ANTHROPIC_DEFAULT_OPUS_MODEL", "").strip()
        haiku = env.get("ANTHROPIC_DEFAULT_HAIKU_MODEL", "").strip()

        if not primary:
            res.warnings.append(
                "ANTHROPIC_MODEL is unset; unpinned Agent Platform sessions default to claude-opus-5-5 "
                "(2x Sonnet 5.5 token rate). Pin ANTHROPIC_MODEL explicitly."
            )
        if not haiku and not sonnet:
            res.warnings.append(
                "Neither ANTHROPIC_DEFAULT_HAIKU_MODEL nor ANTHROPIC_DEFAULT_SONNET_MODEL is pinned; "
                "default small/fast model claude-sonnet-4-5@20250929 shuts down 2026-11-30."
            )

        for var_name, val in (
            ("ANTHROPIC_MODEL", primary),
            ("ANTHROPIC_DEFAULT_SONNET_MODEL", sonnet),
            ("ANTHROPIC_DEFAULT_OPUS_MODEL", opus),
            ("ANTHROPIC_DEFAULT_HAIKU_MODEL", haiku),
        ):
            if not val:
                continue
            ok, msg = is_valid_model_id(val, "google-managed")
            if not ok:
                res.errors.append(f"{var_name}={val!r}: {msg}")
            else:
                res.passed.append(f"{var_name}={val} ({msg})")
            if val in SHUTDOWN_MODELS:
                res.errors.append(f"{var_name}={val} is scheduled for shutdown ({SHUTDOWN_MODELS[val]}).")
            if region and is_single_region(region) and CLAUDE_5_PLUS_RE.match(val):
                res.errors.append(
                    f"{var_name}={val} is a Claude 5+ model and is NOT served on single-region endpoint {region!r}; "
                    "use CLOUD_ML_REGION=global, us, or eu (or pin a Claude 4.6/4.5 model for single-region)."
                )

        if env.get("DISABLE_PROMPT_CACHING", "").strip() == "1":
            res.warnings.append(
                "DISABLE_PROMPT_CACHING=1 disables automatic prompt caching (higher token cost and latency)."
            )
        else:
            res.passed.append("Prompt caching enabled (default 5-minute TTL)")

    else:
        res.passed.append(
            "Offering: Anthropic-managed on Google Cloud (CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1)"
        )
        project_id = (
            env.get("ANTHROPIC_GOOGLE_CLOUD_PROJECT", "").strip()
            or env.get("GOOGLE_CLOUD_PROJECT", "").strip()
        )
        if not project_id:
            res.errors.append(
                "ANTHROPIC_GOOGLE_CLOUD_PROJECT (or GOOGLE_CLOUD_PROJECT) is required for Anthropic-managed."
            )
        elif project_id.lower() in PLACEHOLDER_VALUES or not PROJECT_ID_RE.match(project_id):
            res.errors.append(f"Invalid Anthropic-managed GCP project ID: {project_id!r}")
        else:
            res.passed.append(f"ANTHROPIC_GOOGLE_CLOUD_PROJECT={project_id}")

        ws = env.get("ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID", "").strip()
        base_url = env.get("ANTHROPIC_GOOGLE_CLOUD_BASE_URL", "").strip()
        if not ws and not base_url:
            res.errors.append(
                "ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID (wrkspc_...) is required unless ANTHROPIC_GOOGLE_CLOUD_BASE_URL is set."
            )
        elif ws:
            if ws.lower() in PLACEHOLDER_VALUES or not WORKSPACE_ID_RE.match(ws):
                res.errors.append(
                    f"ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID={ws!r} must be a real workspace ID starting with 'wrkspc_'."
                )
            else:
                res.passed.append(f"ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID={ws[:11]}... (format valid)")

        for var_name in (
            "ANTHROPIC_MODEL",
            "ANTHROPIC_DEFAULT_SONNET_MODEL",
            "ANTHROPIC_DEFAULT_OPUS_MODEL",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL",
        ):
            val = env.get(var_name, "").strip()
            if not val:
                continue
            ok, msg = is_valid_model_id(val, "anthropic-managed")
            if not ok:
                res.errors.append(f"{var_name}={val!r}: {msg}")
            else:
                res.passed.append(f"{var_name}={val} ({msg})")
            if val in SHUTDOWN_MODELS:
                res.errors.append(f"{var_name}={val} is scheduled for shutdown ({SHUTDOWN_MODELS[val]}).")

    if check_adc_files:
        adc_ok, adc_msg = check_adc(env, home=home)
        if adc_ok:
            res.passed.append(f"ADC: {adc_msg}")
        else:
            res.errors.append(f"ADC: {adc_msg}")

    return res


def format_report(res: CheckResult) -> str:
    lines = [
        "=== Claude Code on Google Cloud Preflight Check ===",
        f"Detected offering : {res.offering}",
        "",
    ]
    for item in res.passed:
        lines.append(f"[PASS] {item}")
    for item in res.warnings:
        lines.append(f"[WARN] {item}")
    for item in res.errors:
        lines.append(f"[FAIL] {item}")
    lines.append("")
    if res.ok:
        lines.append(
            f"READY ({len(res.passed)} passed, {len(res.warnings)} warnings, 0 errors)"
        )
    else:
        lines.append(
            f"NOT READY ({len(res.passed)} passed, {len(res.warnings)} warnings, {len(res.errors)} errors)"
        )
    return "\n".join(lines)


def probe_live_vertex_endpoint(
    env: dict[str, str],
    *,
    receipt_path: Path | None = None,
) -> dict[str, object]:
    """Call live Agent Platform rawPredict endpoint with ADC OAuth token (never prints secrets)."""
    project_id = env.get("ANTHROPIC_VERTEX_PROJECT_ID", "").strip()
    region = env.get("CLOUD_ML_REGION", "global").strip() or "global"
    model = env.get("ANTHROPIC_MODEL", "claude-sonnet-5-5").strip() or "claude-sonnet-5-5"
    if region == "global":
        host = "aiplatform.googleapis.com"
    elif region in ("us", "eu"):
        host = f"aiplatform.{region}.rep.googleapis.com"
    else:
        host = f"{region}-aiplatform.googleapis.com"

    endpoint_url = (
        f"https://{host}/v1/projects/{project_id}/locations/{region}"
        f"/publishers/anthropic/models/{model}:rawPredict"
    )
    tok = subprocess.check_output(
        ["gcloud", "auth", "application-default", "print-access-token"],
        text=True,
        stderr=subprocess.DEVNULL,
    ).strip()

    payload = {
        "anthropic_version": "vertex-2023-10-16",
        "max_tokens": 24,
        "messages": [{"role": "user", "content": "Reply OK"}],
    }
    req = urllib.request.Request(
        endpoint_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    t0 = time.monotonic()
    http_status = 0
    raw_body = ""
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            http_status = int(getattr(resp, "status", 200))
            raw_body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        http_status = int(exc.code)
        raw_body = exc.read().decode("utf-8", errors="replace")
    elapsed_s = round(time.monotonic() - t0, 2)

    parsed: dict[str, object] = {}
    try:
        parsed = json.loads(raw_body)
    except Exception:
        parsed = {"raw": raw_body[:300]}

    err_obj = parsed.get("error", {}) if isinstance(parsed, dict) else {}
    err_status = err_obj.get("status", "") if isinstance(err_obj, dict) else ""
    err_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else ""

    receipt: dict[str, object] = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id,
        "region": region,
        "host": host,
        "model": model,
        "endpoint_url": endpoint_url,
        "adc_token_valid": True,
        "http_status": http_status,
        "elapsed_s": elapsed_s,
        "status_label": "OK" if http_status == 200 else (str(err_status) or f"HTTP_{http_status}"),
        "detail": (
            str(parsed.get("content", "")[:200])
            if http_status == 200
            else str(err_msg)[:260]
        ),
    }

    if receipt_path is not None:
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    return receipt


def format_live_probe(receipt: dict[str, object]) -> str:
    status = int(receipt["http_status"])
    lines = [
        "=== Live Agent Platform Endpoint Probe ===",
        f"Host / Region : {receipt['host']} ({receipt['region']})",
        f"Project/Model : {receipt['project_id']} / {receipt['model']}",
        f"ADC OAuth     : VALID | Latency: {receipt['elapsed_s']}s | HTTP {status}",
    ]
    if status == 200:
        lines.append("[PASS] Live inference succeeded on Agent Platform.")
    elif status == 429:
        lines.extend(
            [
                "[GATE] HTTP 429 RESOURCE_EXHAUSTED: Model Garden enabled, but",
                "       project global quota = 0 RPM on anthropic-claude-sonnet.",
                "[NEXT] Allocate quota in Cloud Quotas, then run TASK.md claude -p.",
            ]
        )
    else:
        lines.append(f"[INFO] {receipt['status_label']}: {str(receipt['detail'])[:82]}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env-file",
        type=Path,
        help="Optional shell env file to inspect (merged over clean environment).",
    )
    parser.add_argument(
        "--skip-adc",
        action="store_true",
        help="Skip local ADC file check (useful for dry-run CI validation).",
    )
    parser.add_argument(
        "--probe-live",
        action="store_true",
        help="After preflight passes, probe live Vertex AI rawPredict endpoint with ADC.",
    )
    parser.add_argument(
        "--receipt",
        type=Path,
        help="Optional JSON receipt output path for --probe-live.",
    )
    args = parser.parse_args(argv)

    if args.env_file:
        if not args.env_file.is_file():
            print(f"[FAIL] Env file not found: {args.env_file}", file=sys.stderr)
            return 2
        env = parse_env_file(args.env_file)
        if "GOOGLE_APPLICATION_CREDENTIALS" in os.environ and "GOOGLE_APPLICATION_CREDENTIALS" not in env:
            env["GOOGLE_APPLICATION_CREDENTIALS"] = os.environ["GOOGLE_APPLICATION_CREDENTIALS"]
    else:
        env = dict(os.environ)

    result = validate_environment(env, check_adc_files=not args.skip_adc)
    if args.probe_live:
        if not result.ok:
            print(format_report(result))
            return 1
        rec_path = args.receipt
        if rec_path is None and os.environ.get("L39_RECEIPT_PATH", "").strip():
            rec_path = Path(os.environ["L39_RECEIPT_PATH"].strip())
        receipt = probe_live_vertex_endpoint(env, receipt_path=rec_path)
        print(format_live_probe(receipt))
        return 0
    print(format_report(result))
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
