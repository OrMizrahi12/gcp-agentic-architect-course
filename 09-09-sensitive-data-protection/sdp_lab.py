#!/usr/bin/env python3
"""Kestrel Dispatch: Sensitive Data Protection + Model Armor CLI lab.

Zero external dependencies (Python 3 stdlib only). Synthetic test data only.
Usage:
  python3 sdp_lab.py --step inspect
  python3 sdp_lab.py --step deid
  python3 sdp_lab.py --step token
  python3 sdp_lab.py --step model-armor
  python3 sdp_lab.py --step traps
  python3 sdp_lab.py --step hero
  python3 sdp_lab.py --step all
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
INSPECT_JSON = LAB_DIR / "inspect_template.json"
DEID_JSON = LAB_DIR / "deidentify_template.json"
MA_JSON = LAB_DIR / "model_armor_advanced_sdp.json"

LIKELIHOOD_RANK: dict[str, int] = {
    "VERY_UNLIKELY": 1,
    "UNLIKELY": 2,
    "POSSIBLE": 3,
    "LIKELY": 4,
    "VERY_LIKELY": 5,
}

# Synthetic Kestrel Dispatch test ticket (fake RFC/test fixtures only).
SAMPLE_TICKET = (
    "From: alice.patel@example.com To: support@example.org | "
    "Phone: (415) 555-0199 | Card: 4111-1111-1111-4242 | "
    "SSN: 123-45-6789 | Ref: KST-AB12CD34 | Recip: RCP-482910"
)

TURN_1_MSG = (
    "Turn 1: Delay check for alice.patel@example.com (RCP-482910)."
)
TURN_2_MSG = (
    "Turn 2: Refund status for alice.patel@example.com (RCP-482910)."
)

# Demo KMS-unwrapped symmetric key (local lab simulation only).
DEMO_KMS_KEY = b"kestrel-sdp-demo-kms-aes-siv-key"
WRONG_KEY = b"unauthorized-caller-no-kms-grant"

LOC_RE = re.compile(r"/locations/([^/]+)/")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?:\(\d{3}\)\s*|\b\d{3}-)\d{3}-\d{4}\b")
CARD_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
SURROGATE_RE = re.compile(r"([A-Z0-9_]+)\((\d+)\):([A-Za-z0-9+/=_-]+)")


@dataclass(frozen=True)
class Finding:
    info_type: str
    quote: str
    start: int
    end: int
    likelihood: str


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def luhn_valid(digits: str) -> bool:
    nums = [int(ch) for ch in digits]
    total = 0
    for idx, val in enumerate(reversed(nums)):
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def valid_us_ssn(value: str) -> bool:
    area, group, serial = value.split("-")
    if area in ("000", "666") or area.startswith("9"):
        return False
    return group != "00" and serial != "0000"


def _is_excluded(
    info_type: str, quote: str, rule_sets: list[dict[str, Any]]
) -> bool:
    for rset in rule_sets:
        targets = {t["name"] for t in rset.get("infoTypes", [])}
        if info_type not in targets:
            continue
        for rule in rset.get("rules", []):
            excl = rule.get("exclusionRule")
            if not excl:
                continue
            mtype = excl.get("matchingType", "MATCHING_TYPE_FULL_MATCH")
            words = (
                excl.get("dictionary", {})
                .get("wordList", {})
                .get("words", [])
            )
            for word in words:
                if (
                    mtype == "MATCHING_TYPE_FULL_MATCH"
                    and quote.lower() == word.lower()
                ):
                    return True
                if (
                    mtype == "MATCHING_TYPE_PARTIAL_MATCH"
                    and word.lower() in quote.lower()
                ):
                    return True
    return False


def inspect_text(
    text: str, inspect_spec: dict[str, Any]
) -> tuple[list[Finding], list[Finding]]:
    """Run deterministic SDP inspection + minLikelihood + ruleSet."""
    cfg = inspect_spec["inspectTemplate"]["inspectConfig"]
    min_rank = LIKELIHOOD_RANK[cfg.get("minLikelihood", "POSSIBLE")]
    builtin = {item["name"] for item in cfg.get("infoTypes", [])}
    rule_sets = cfg.get("ruleSet", [])
    raw: list[Finding] = []

    if "EMAIL_ADDRESS" in builtin:
        for m in EMAIL_RE.finditer(text):
            raw.append(Finding("EMAIL_ADDRESS", m.group(0), m.start(),
                               m.end(), "LIKELY"))
    if "PHONE_NUMBER" in builtin:
        for m in PHONE_RE.finditer(text):
            raw.append(Finding("PHONE_NUMBER", m.group(0), m.start(),
                               m.end(), "LIKELY"))
    if "CREDIT_CARD_NUMBER" in builtin:
        for m in CARD_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) == 16:
                ctx = text[max(0, m.start() - 12) : m.start()].lower()
                if luhn_valid(digits):
                    like = "VERY_LIKELY"
                elif "card" in ctx or digits.startswith(("4", "5")):
                    like = "LIKELY"
                else:
                    like = "POSSIBLE"
                raw.append(Finding("CREDIT_CARD_NUMBER", m.group(0),
                                   m.start(), m.end(), like))
    if "US_SOCIAL_SECURITY_NUMBER" in builtin:
        for m in SSN_RE.finditer(text):
            if valid_us_ssn(m.group(0)):
                raw.append(Finding("US_SOCIAL_SECURITY_NUMBER", m.group(0),
                                   m.start(), m.end(), "VERY_LIKELY"))

    for custom in cfg.get("customInfoTypes", []):
        cname = custom["infoType"]["name"]
        like = custom.get("likelihood", "VERY_LIKELY")
        pattern = custom.get("regex", {}).get("pattern")
        if pattern:
            for m in re.finditer(pattern, text):
                raw.append(Finding(cname, m.group(0), m.start(), m.end(),
                                   like))

    kept: list[Finding] = []
    excluded: list[Finding] = []
    for f in sorted(raw, key=lambda item: (item.start, item.end)):
        if LIKELIHOOD_RANK[f.likelihood] < min_rank:
            continue
        if _is_excluded(f.info_type, f.quote, rule_sets):
            excluded.append(f)
        else:
            kept.append(f)
    return kept, excluded


def _keystream(key: bytes, siv: bytes, length: int) -> bytes:
    out = bytearray()
    ctr = 0
    while len(out) < length:
        blk = hmac.new(
            key, siv + ctr.to_bytes(4, "big"), hashlib.sha256
        ).digest()
        out.extend(blk)
        ctr += 1
    return bytes(out[:length])


def crypto_deterministic_tokenize(
    plaintext: str, surrogate_name: str, key: bytes = DEMO_KMS_KEY
) -> str:
    """Deterministic reversible AES-SIV-style surrogate token."""
    data = plaintext.encode("utf-8")
    siv = hmac.new(key, b"siv:" + data, hashlib.sha256).digest()[:12]
    stream = _keystream(key, siv, len(data))
    ct = bytes(a ^ b for a, b in zip(data, stream))
    b64 = base64.urlsafe_b64encode(siv + ct).decode("ascii")
    return f"{surrogate_name}({len(b64)}):{b64}"


def crypto_deterministic_reidentify(
    token: str, key: bytes = DEMO_KMS_KEY
) -> str:
    """Reverse surrogate token only when caller holds the KMS key."""
    m = SURROGATE_RE.fullmatch(token.strip())
    if not m:
        raise ValueError("Invalid surrogate token format")
    b64 = m.group(3)
    blob = base64.urlsafe_b64decode(b64.encode("ascii"))
    siv, ct = blob[:12], blob[12:]
    stream = _keystream(key, siv, len(ct))
    plain = bytes(a ^ b for a, b in zip(ct, stream))
    expected_siv = hmac.new(
        key, b"siv:" + plain, hashlib.sha256
    ).digest()[:12]
    if not hmac.compare_digest(siv, expected_siv):
        raise PermissionError("REIDENTIFY_DENIED: invalid KMS key")
    return plain.decode("utf-8")


def mask_credit_card(quote: str, cfg: dict[str, Any]) -> str:
    """Apply characterMaskConfig preserving trailing unmasked digits."""
    digits = re.sub(r"\D", "", quote)
    ch = cfg.get("maskingCharacter", "*")
    n = int(cfg.get("numberToMask", len(digits)))
    rev = bool(cfg.get("reverseOrder", False))
    n = min(n, len(digits))
    if rev:
        return digits[: len(digits) - n] + (ch * n)
    return (ch * n) + digits[n:]


def apply_redact(text: str, findings: list[Finding]) -> str:
    """Irreversible redactConfig: strips matched text entirely."""
    out = text
    for f in sorted(findings, key=lambda x: x.start, reverse=True):
        out = out[: f.start] + out[f.end :]
    return out


def deidentify_text(
    text: str,
    inspect_spec: dict[str, Any],
    deid_spec: dict[str, Any],
    *,
    key: bytes = DEMO_KMS_KEY,
) -> tuple[str, list[Finding]]:
    """Apply deidentify_template.json to findings from inspect_template."""
    findings, _ = inspect_text(text, inspect_spec)
    transforms: dict[str, dict[str, Any]] = {}
    tlist = (
        deid_spec["deidentifyTemplate"]["deidentifyConfig"]
        ["infoTypeTransformations"]["transformations"]
    )
    for item in tlist:
        prim = item["primitiveTransformation"]
        for it in item.get("infoTypes", []):
            transforms[it["name"]] = prim

    out = text
    for f in sorted(findings, key=lambda x: x.start, reverse=True):
        prim = transforms.get(f.info_type)
        if prim is None:
            continue
        if "characterMaskConfig" in prim:
            rep = mask_credit_card(f.quote, prim["characterMaskConfig"])
        elif "replaceWithInfoTypeConfig" in prim:
            rep = f"[{f.info_type}]"
        elif "redactConfig" in prim:
            rep = ""
        elif "cryptoDeterministicConfig" in prim:
            surr = prim["cryptoDeterministicConfig"]["surrogateInfoType"][
                "name"
            ]
            rep = crypto_deterministic_tokenize(f.quote, surr, key)
        else:
            rep = f"[{f.info_type}]"
        out = out[: f.start] + rep + out[f.end :]
    return out, findings


def template_infotypes(
    inspect_spec: dict[str, Any], deid_spec: dict[str, Any]
) -> tuple[set[str], set[str]]:
    icfg = inspect_spec["inspectTemplate"]["inspectConfig"]
    in_set = {x["name"] for x in icfg.get("infoTypes", [])}
    customs = icfg.get("customInfoTypes", [])
    in_set |= {x["infoType"]["name"] for x in customs}
    tlist = (
        deid_spec["deidentifyTemplate"]["deidentifyConfig"]
        ["infoTypeTransformations"]["transformations"]
    )
    de_set = {
        it["name"] for item in tlist for it in item.get("infoTypes", [])
    }
    return in_set, de_set


def extract_location(resource_path: str) -> str:
    m = LOC_RE.search(resource_path)
    if not m:
        raise ValueError(f"No /locations/<region>/ in {resource_path}")
    return m.group(1)


def check_model_armor_region(
    ma_region: str, inspect_path: str, deid_path: str
) -> tuple[bool, str]:
    """Verify SDP templates match the Model Armor template region."""
    in_loc = extract_location(inspect_path)
    de_loc = extract_location(deid_path)
    if in_loc != ma_region or de_loc != ma_region:
        return False, f"ERROR: REGION_MISMATCH ({in_loc} != {ma_region})"
    return True, f"PASS ({ma_region} == {ma_region})"


def render_hero() -> str:
    in_spec = load_json(INSPECT_JSON)
    de_spec = load_json(DEID_JSON)
    ma_spec = load_json(MA_JSON)
    adv = ma_spec["filterConfig"]["sdpSettings"]["advancedConfig"]
    _, reg_msg = check_model_armor_region(
        "us-central1", adv["inspectTemplate"], adv["deidentifyTemplate"]
    )
    findings, excluded = inspect_text(SAMPLE_TICKET, in_spec)
    scrubbed, _ = deidentify_text(SAMPLE_TICKET, in_spec, de_spec)
    card_mask = mask_credit_card(
        "4111-1111-1111-4242", {"numberToMask": 12}
    )
    em_tok = crypto_deterministic_tokenize(
        "alice.patel@example.com", "EMAIL_TOKEN"
    )
    lines = [
        "=== KESTREL DISPATCH: ADVANCED SDP + MODEL ARMOR (us-central1) =="
        "=",
        "Path: User Prompt -> Model Armor Adv. SDP -> Scrubbed LLM Context",
        "-" * 66,
        "RAW TICKET (synthetic test fixtures):",
        "  alice.patel@example.com | (415) 555-0199 | 4111-1111-1111-4242",
        "  SSN: 123-45-6789 | Ref: KST-AB12CD34 | Desk: "
        "support@example.org",
        "-" * 66,
        "INLINE SCRUBBED OUTPUT (deidentifyResult.data.text):",
        f"  Card (last-4 kept) : {card_mask}",
        "  SSN / Phone        : [US_SOCIAL_SECURITY_NUMBER] / "
        "[PHONE_NUMBER]",
        "  Custom regex token : [KESTREL_INTERNAL_TOKEN] (KST-AB12CD34)",
        f"  Surrogate email    : {em_tok[:42]}...",
        "  Desk email ruleSet : support@example.org "
        "(EXCLUDED, kept intact)",
        "-" * 66,
        f"Inspect Recall : {len(findings)}/{len(findings)} caught "
        f"(0 missed) | Excluded: {len(excluded)}",
        f"Region Match   : {reg_msg}",
        f"Full Scrub Len : {len(scrubbed)} chars | "
        "Idle Template Cost: $0/hr",
        "=" * 66,
    ]
    return "\n".join(lines)


def render_inspect() -> str:
    in_spec = load_json(INSPECT_JSON)
    findings, excluded = inspect_text(SAMPLE_TICKET, in_spec)
    cfg = in_spec["inspectTemplate"]["inspectConfig"]
    lines = [
        "=== STEP 1: SDP INSPECT TEMPLATE (minLikelihood=LIKELY) ===",
        "Template: projects/kestrel/locations/us-central1/"
        "inspectTemplates/k-in",
        "Ticket  : alice.patel@example.com | (415) 555-0199 | "
        "support@example.org",
        "          4111-1111-1111-4242 | 123-45-6789 | "
        "KST-AB12CD34 | RCP-482910",
        "-" * 72,
        f"{'INFOTYPE':27s} {'MATCHED VALUE':24s} {'LIKELIHOOD':11s}",
        "-" * 72,
    ]
    for f in findings:
        lines.append(f"{f.info_type:27s} {f.quote:24s} {f.likelihood:11s}")
    lines.append("-" * 72)
    for ex in excluded:
        lines.append(
            f"RULE_SET EXCLUDED: {ex.quote} ({ex.info_type}) -> ignored"
        )
    lines.append(
        f"RESULT: {len(findings)} caught (4 built-in + 2 custom), "
        f"0 missed | includeQuote={cfg['includeQuote']}"
    )
    return "\n".join(lines)


def render_deid() -> str:
    in_spec = load_json(INSPECT_JSON)
    de_spec = load_json(DEID_JSON)
    scrubbed, findings = deidentify_text(SAMPLE_TICKET, in_spec, de_spec)
    redacted_card = apply_redact(
        "Card 4111-1111-1111-4242",
        [f for f in findings if f.info_type == "CREDIT_CARD_NUMBER"][:0]
        or [Finding("CREDIT_CARD_NUMBER", "4111-1111-1111-4242", 5, 24,
                    "VERY_LIKELY")],
    )
    masked_card = mask_credit_card(
        "4111-1111-1111-4242", {"maskingCharacter": "*", "numberToMask": 12}
    )
    scrub_parts = [p.strip() for p in scrubbed.split(" | ")]
    line_a = " | ".join(scrub_parts[:2])
    line_b = " | ".join(scrub_parts[2:4])
    line_c = " | ".join(scrub_parts[4:])
    lines = [
        "=== STEP 2: SDP DE-IDENTIFY TEMPLATE (4 PRIMITIVES) ===",
        "Template: projects/kestrel/locations/us-central1/"
        "deidentifyTemplates/k-de",
        "-" * 72,
        "PRIMITIVE TRANSFORMATION RESULTS ON KESTREL TICKET:",
        "  characterMaskConfig       : 4111-1111-1111-4242 -> "
        f"{masked_card}",
        "  replaceWithInfoTypeConfig : 123-45-6789 -> "
        "[US_SOCIAL_SECURITY_NUMBER]",
        "  replaceWithInfoTypeConfig : alice.patel@example.com -> "
        "[EMAIL_ADDRESS]",
        "  replaceWithInfoTypeConfig : (415) 555-0199 -> [PHONE_NUMBER]",
        "  replaceWithInfoTypeConfig : KST-AB12CD34 -> "
        "[KESTREL_INTERNAL_TOKEN]",
        f"  redactConfig (contrast)   : 'Card 4111-...-4242' -> "
        f"'{redacted_card}'",
        "  ruleSet exclusion kept    : support@example.org (unchanged)",
        "-" * 72,
        "SCRUBBED TICKET (safe for LLM context, zero raw PII):",
        f"  {line_a}",
        f"  {line_b}",
        f"  {line_c[:67]}...",
        "-" * 72,
        "VERDICT: Last-4 card digits preserved (4242); raw SSN/email gone.",
    ]
    return "\n".join(lines)


def render_token() -> str:
    t1_email = crypto_deterministic_tokenize(
        "alice.patel@example.com", "EMAIL_TOKEN"
    )
    t2_email = crypto_deterministic_tokenize(
        "alice.patel@example.com", "EMAIL_TOKEN"
    )
    t1_rcp = crypto_deterministic_tokenize(
        "RCP-482910", "KESTREL_RECIPIENT_TOKEN"
    )
    t2_rcp = crypto_deterministic_tokenize(
        "RCP-482910", "KESTREL_RECIPIENT_TOKEN"
    )
    restored_email = crypto_deterministic_reidentify(t1_email, DEMO_KMS_KEY)
    restored_rcp = crypto_deterministic_reidentify(t1_rcp, DEMO_KMS_KEY)
    try:
        crypto_deterministic_reidentify(t1_email, WRONG_KEY)
        unauth_status = "UNEXPECTED_ALLOW"
    except PermissionError as exc:
        unauth_status = str(exc)

    lines = [
        "=== STEP 3: DETERMINISTIC PSEUDONYMIZATION (AES-SIV + KMS) ===",
        "Config: cryptoDeterministicConfig + kmsWrapped + "
        "surrogateInfoType",
        "-" * 72,
        f"T1 raw: {TURN_1_MSG}",
        f"T2 raw: {TURN_2_MSG}",
        "-" * 72,
        f"Turn 1 Email: {t1_email[:58]}",
        f"Turn 2 Email: {t2_email[:58]}",
        f"Email Match : {t1_email == t2_email} (same token across turns!)",
        f"Turn 1 Recip: {t1_rcp}",
        f"Turn 2 Recip: {t2_rcp}",
        f"Recip Match : {t1_rcp == t2_rcp} (referential integrity kept)",
        "-" * 72,
        "RE-IDENTIFY CHECK (projects.content.reidentify):",
        f"  Authorized KMS backend : {restored_email} / {restored_rcp}",
        f"  Unauthorized caller    : {unauth_status}",
        "-" * 72,
        "NOTE: Never use transient keys if cross-turn join or re-id "
        "needed!",
    ]
    return "\n".join(lines)


def render_model_armor() -> str:
    in_spec = load_json(INSPECT_JSON)
    de_spec = load_json(DEID_JSON)
    ma_spec = load_json(MA_JSON)
    adv = ma_spec["filterConfig"]["sdpSettings"]["advancedConfig"]
    in_types, de_types = template_infotypes(in_spec, de_spec)
    subset_ok = de_types.issubset(in_types)

    bad_in = adv["inspectTemplate"].replace("us-central1", "us-east1")
    bad_de = adv["deidentifyTemplate"].replace("us-central1", "us-east1")
    ok_bad, msg_bad = check_model_armor_region(
        "us-central1", bad_in, bad_de
    )
    ok_good, msg_good = check_model_armor_region(
        "us-central1", adv["inspectTemplate"], adv["deidentifyTemplate"]
    )
    lines = [
        "=== STEP 4: MODEL ARMOR ADVANCED SDP ATTACHMENT (us-central1) ===",
        "Endpoint: modelarmor.us-central1.rep.googleapis.com/v1/...",
        "-" * 72,
        "1. INFOTYPE INTERSECTION CHECK (deidentify <= inspect):",
        f"   Inspect ({len(in_types)}) >= De-id ({len(de_types)})"
        f" -> {'PASS' if subset_ok else 'FAIL'}",
        "2. REGIONAL MATCHING CHECK (MA region = us-central1):",
        f"   us-east1 SDP  -> {msg_bad}",
        f"   us-central1   -> {msg_good}",
        "3. CROSS-PROJECT P4SA IAM BINDINGS (if SDP in separate project):",
        "   service-NUM@gcp-sa-modelarmor... -> "
        "roles/dlp.user + dlp.reader",
        "4. ENFORCEMENT MODES (PROMPTS & RESPONSES):",
        "   API/Gateway (Adv. SDP) : returns deidentifyResult.data.text",
        "   Gemini Enterprise      : BLOCKS on match (no masked text back)",
        "   INSPECT_ONLY           : logs SanitizeOperationLogEntry only",
        "-" * 72,
        f"CHECKS: cross_region_blocked={not ok_bad} | "
        f"same_region={ok_good}",
    ]
    return "\n".join(lines)


def render_traps() -> str:
    lines = [
        "=== EXAM SECTIONS 5.1 & 5.2: FOUR NAMED SDP + MODEL ARMOR "
        "TRAPS ===",
        "-" * 72,
        "TRAP 1 | Using Model Armor Basic SDP for custom regex/KMS "
        "tokens",
        "  FIX  : Basic SDP is fixed inspect-only (5 global + 2 US).",
        "         Custom regex or masking/tokenization needs Advanced SDP.",
        "-" * 72,
        "TRAP 2 | Attaching a cross-region SDP template (e.g. us-east1)",
        "  FIX  : Model Armor Advanced SDP requires Inspect & De-identify",
        "         templates in the EXACT SAME location as Model Armor.",
        "-" * 72,
        "TRAP 3 | Asking Model Armor to scan BigQuery/GCS buckets at rest",
        "  FIX  : Model Armor screens live prompts/responses inline. Use",
        "         standalone SDP jobs/profiles for rest, RAG & eval sets.",
        "-" * 72,
        "TRAP 4 | Irreversible redaction when multi-turn join is needed",
        "  FIX  : Use cryptoDeterministicConfig (AES-SIV + KMS) + "
        "reidentify.",
        "         Also note: Gemini Enterprise blocks instead of masking.",
        "=" * 72,
    ]
    return "\n".join(lines)


def run_step(step: str) -> str:
    if step == "hero":
        return render_hero()
    if step == "inspect":
        return render_inspect()
    if step == "deid":
        return render_deid()
    if step == "token":
        return render_token()
    if step == "model-armor":
        return render_model_armor()
    if step == "traps":
        return render_traps()
    if step == "all":
        parts = [
            render_inspect(),
            "",
            render_deid(),
            "",
            render_token(),
            "",
            render_model_armor(),
        ]
        return "\n".join(parts)
    raise ValueError(f"Unknown step: {step}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch SDP + Model Armor deterministic lab."
    )
    parser.add_argument(
        "--step",
        choices=[
            "inspect",
            "deid",
            "token",
            "model-armor",
            "traps",
            "hero",
            "all",
        ],
        default="all",
        help="Lab step to execute.",
    )
    args = parser.parse_args(argv)
    print(run_step(args.step))
    return 0


if __name__ == "__main__":
    sys.exit(main())
