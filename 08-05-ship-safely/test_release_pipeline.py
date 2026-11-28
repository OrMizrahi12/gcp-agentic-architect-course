#!/usr/bin/env python3
"""Unit tests for Kestrel Dispatch safe-release pack (Lesson 8.5).

Verified under BOTH:
  python3 -m unittest test_release_pipeline.py -v
  uv run --with pyyaml --with pytest pytest -v test_release_pipeline.py
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - stdlib fallback when pyyaml absent
    yaml = None

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import release_ops as ops  # noqa: E402

CLOUDDEPLOY_YAML = LAB_DIR / "clouddeploy.yaml"
SKAFFOLD_YAML = LAB_DIR / "skaffold.yaml"
SVC_STAGING_YAML = LAB_DIR / "service-staging.yaml"
SVC_PROD_YAML = LAB_DIR / "service-prod.yaml"
RELEASE_OPS_PY = LAB_DIR / "release_ops.py"
CARD_MD = LAB_DIR / "release-safety-card.md"
CLEANUP_SH = LAB_DIR / "cleanup.sh"

FORBIDDEN_PATTERNS = (
    r"AIza[A-Za-z0-9_-]{20,}",
    r"BEGIN PRIVATE KEY",
    r"kestrelcouriers\.com",
    r"billing\.cloud\.google\.com",
    r"[\u0590-\u05ff]",
)


class TestReleaseManifestSchemas(unittest.TestCase):
    """Validate clouddeploy.yaml, skaffold.yaml, and Cloud Run services."""

    def test_clouddeploy_yaml_structure(self) -> None:
        raw = CLOUDDEPLOY_YAML.read_text(encoding="utf-8")
        if yaml is not None:
            docs = list(yaml.safe_load_all(raw))
            self.assertEqual(len(docs), 3)
            pipe, staging_t, prod_t = docs
            self.assertEqual(
                pipe["apiVersion"], "deploy.cloud.google.com/v1"
            )
            self.assertEqual(pipe["kind"], "DeliveryPipeline")
            self.assertEqual(
                pipe["metadata"]["name"], "kestrel-dispatch-pipeline"
            )
            stages = pipe["serialPipeline"]["stages"]
            self.assertEqual(len(stages), 2)

            s_stage, p_stage = stages
            self.assertEqual(s_stage["targetId"], "kestrel-staging")
            self.assertEqual(s_stage["profiles"], ["staging"])
            self.assertTrue(s_stage["strategy"]["standard"]["verify"])

            self.assertEqual(p_stage["targetId"], "kestrel-prod")
            self.assertEqual(p_stage["profiles"], ["prod"])
            canary = p_stage["strategy"]["canary"]
            cr_cfg = canary["runtimeConfig"]["cloudRun"]
            self.assertTrue(cr_cfg["automaticTrafficControl"])
            pcts = canary["canaryDeployment"]["percentages"]
            self.assertEqual(pcts, [10, 50])
            # Cloud Run canary MUST omit 100 (handled by stable phase).
            self.assertNotIn(100, pcts)
            self.assertTrue(canary["canaryDeployment"]["verify"])

            # requireApproval belongs on kind: Target, not stage.
            self.assertNotIn("requireApproval", p_stage)
            self.assertEqual(staging_t["kind"], "Target")
            self.assertEqual(
                staging_t["metadata"]["name"], "kestrel-staging"
            )
            self.assertFalse(staging_t["requireApproval"])
            self.assertEqual(prod_t["kind"], "Target")
            self.assertEqual(prod_t["metadata"]["name"], "kestrel-prod")
            self.assertTrue(prod_t["requireApproval"])
        else:
            self.assertIn("kind: DeliveryPipeline", raw)
            self.assertIn("name: kestrel-dispatch-pipeline", raw)
            self.assertIn("automaticTrafficControl: true", raw)
            self.assertIn("requireApproval: true", raw)
            self.assertIn("verify: true", raw)

    def test_skaffold_and_cloud_run_manifests(self) -> None:
        skaf_raw = SKAFFOLD_YAML.read_text(encoding="utf-8")
        stg_raw = SVC_STAGING_YAML.read_text(encoding="utf-8")
        prd_raw = SVC_PROD_YAML.read_text(encoding="utf-8")
        if yaml is not None:
            skaf = yaml.safe_load(skaf_raw)
            self.assertEqual(skaf["apiVersion"], "skaffold/v4beta7")
            self.assertEqual(skaf["kind"], "Config")
            profile_names = [p["name"] for p in skaf["profiles"]]
            self.assertEqual(profile_names, ["staging", "prod"])
            self.assertIn("cloudrun", skaf["deploy"])
            self.assertTrue(skaf["verify"])
            verify_args = " ".join(skaf["verify"][0]["container"]["args"])
            self.assertIn("$CLOUD_RUN_SERVICE_URLS", verify_args)
            self.assertIn("$CLOUD_RUN_REVISION", verify_args)

            for doc_raw, svc_name, env_val in (
                (stg_raw, "kestrel-dispatch-staging", "staging"),
                (prd_raw, "kestrel-dispatch-prod", "prod"),
            ):
                doc = yaml.safe_load(doc_raw)
                self.assertEqual(
                    doc["apiVersion"], "serving.knative.dev/v1"
                )
                self.assertEqual(doc["kind"], "Service")
                self.assertEqual(doc["metadata"]["name"], svc_name)
                # Cloud Deploy canary requires NO traffic stanza.
                self.assertNotIn("traffic", doc["spec"])
                tspec = doc["spec"]["template"]["spec"]
                self.assertIn(
                    "kestrel-dispatch-run-sa@", tspec["serviceAccountName"]
                )
                container = tspec["containers"][0]
                self.assertEqual(
                    container["image"], "kestrel-dispatch-image"
                )
                env_map = {e["name"]: e["value"] for e in container["env"]}
                self.assertEqual(env_map["KESTREL_ENV"], env_val)
        else:
            self.assertIn("apiVersion: skaffold/v4beta7", skaf_raw)
            self.assertIn("kestrel-dispatch-image", stg_raw)
            self.assertIn("kestrel-dispatch-image", prd_raw)
            self.assertNotIn("\ntraffic:", prd_raw)


class TestReleaseSafetyGuards(unittest.TestCase):
    """Test digest pinning, separation of duties, traffic math, rollback."""

    def test_digest_pinning_rejects_latest_and_tags(self) -> None:
        self.assertEqual(
            ops.validate_pinned_digest(ops.DEFAULT_IMAGE), ops.DEFAULT_IMAGE
        )
        bad_images = (
            "us-central1-docker.pkg.dev/kestrel-paa-lab/repo/img:latest",
            "us-central1-docker.pkg.dev/kestrel-paa-lab/repo/img:v1.2.0",
            "us-central1-docker.pkg.dev/kestrel-paa-lab/repo/img",
            "us-central1-docker.pkg.dev/p/r/img@sha256:1234",
            "",
        )
        for bad in bad_images:
            with self.assertRaises(ValueError):
                ops.validate_pinned_digest(bad)

    def test_separation_of_duties_approval(self) -> None:
        proj = ops.DEFAULT_PROJECT
        ci_sa = f"kestrel-ci-sa@{proj}.iam.gserviceaccount.com"
        ops_sa = f"kestrel-ops@{proj}.iam.gserviceaccount.com"
        human = "release-lead@superpositionacademy.com"

        ok_rel, _ = ops.check_approval_permission(
            ci_sa, ["roles/clouddeploy.releaser"], releaser_principal=ci_sa
        )
        self.assertFalse(ok_rel)

        ok_ops, _ = ops.check_approval_permission(
            ops_sa, ["roles/clouddeploy.operator"], releaser_principal=ci_sa
        )
        self.assertFalse(ok_ops)

        # Even if CI SA were wrongly granted approver, self-approval blocks.
        ok_self, _ = ops.check_approval_permission(
            ci_sa, ["roles/clouddeploy.approver"], releaser_principal=ci_sa
        )
        self.assertFalse(ok_self)

        ok_human, msg = ops.check_approval_permission(
            human, ["roles/clouddeploy.approver"], releaser_principal=ci_sa
        )
        self.assertTrue(ok_human)
        self.assertIn("APPROVED", msg)

    def test_traffic_split_math(self) -> None:
        self.assertEqual(
            ops.validate_traffic_split({"rev-a": 90, "rev-b": 10}), 100
        )
        self.assertEqual(ops.validate_traffic_split({"rev-a": 100}), 100)
        for bad in (
            {},
            {"rev-a": 90, "rev-b": 20},
            {"rev-a": 50, "rev-b": 40},
            {"rev-a": -10, "rev-b": 110},
            {"rev-a": 101},
        ):
            with self.assertRaises(ValueError):
                ops.validate_traffic_split(bad)

    def test_end_to_end_demo_state_transitions_and_width(self) -> None:
        lines, state = ops.run_pipeline_steps(step="all", mode="demo")
        self.assertEqual(state.status, "ROLLED_BACK_100_STABLE")
        self.assertEqual(state.rebuilds, 0)
        self.assertEqual(state.traffic, {ops.DEFAULT_STABLE_REV: 100})
        statuses = [h["status"] for h in state.history]
        self.assertEqual(
            statuses,
            [
                "STAGING_VERIFIED",
                "APPROVED",
                "CANARY_10_REGRESSION",
                "ROLLED_BACK_100_STABLE",
            ],
        )
        for idx, ln in enumerate(lines, 1):
            self.assertLessEqual(
                len(ln), 76, f"Demo output line {idx} > 76 chars: {ln!r}"
            )

    def test_cli_rejects_latest_tag_exit_code(self) -> None:
        res = subprocess.run(
            [
                sys.executable,
                str(RELEASE_OPS_PY),
                "--mode",
                "demo",
                "--step",
                "stage",
                "--image",
                "us-central1-docker.pkg.dev/p/r/dispatch:latest",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn(":latest", res.stderr)


class TestCleanupWidthAndHygiene(unittest.TestCase):
    """Verify bash syntax, cleanup dry-run, <=76-col formatting, 0 leaks."""

    def test_cleanup_bash_syntax_and_dry_run(self) -> None:
        chk = subprocess.run(
            ["bash", "-n", str(CLEANUP_SH)], capture_output=True, text=True
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        dry = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("delivery-pipelines delete", dry.stdout)
        self.assertIn("--force", dry.stdout)
        self.assertIn("$0.00/hr", dry.stdout)

    def test_card_and_starter_line_width_and_zero_leaks(self) -> None:
        files = (
            CLOUDDEPLOY_YAML,
            SKAFFOLD_YAML,
            SVC_STAGING_YAML,
            SVC_PROD_YAML,
            RELEASE_OPS_PY,
            CARD_MD,
            CLEANUP_SH,
        )
        for path in files:
            text = path.read_text(encoding="utf-8")
            for idx, ln in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{path.name}:{idx} >76 ({len(ln)}): {ln!r}",
                )
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, text, flags=re.I),
                    f"Forbidden pattern {pat!r} found in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()
