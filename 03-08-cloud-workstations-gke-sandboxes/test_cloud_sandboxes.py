"""Offline validation suite for Lesson 3.8 (Cloud Workstations & GKE Sandboxes).

Runs with Python standard library only ($0.00, no cloud credentials required):
    python3 -B -m unittest discover -v
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent


def _extract_heredoc(text: str, marker_prefix: str) -> str:
    pattern = re.compile(
        re.escape(marker_prefix) + r".*?<<'EOF'\n(.*?)\nEOF",
        re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        raise AssertionError(f"Could not locate heredoc for {marker_prefix!r}")
    return match.group(1)


def _extract_configmap_python(yaml_text: str) -> str:
    lines = yaml_text.splitlines()
    start = None
    for idx, line in enumerate(lines):
        if line.strip() == "run_agent_task.py: |":
            start = idx + 1
            break
    if start is None:
        raise AssertionError("Missing run_agent_task.py in ConfigMap")
    block = []
    for line in lines[start:]:
        if line.startswith("---"):
            break
        if line.startswith("    "):
            block.append(line[4:])
        elif line == "":
            block.append("")
        else:
            break
    return "\n".join(block)


class TestWorkstationAssets(unittest.TestCase):
    def test_dockerfile_rules_and_no_home_build_trap(self) -> None:
        dockerfile = (KIT_DIR / "workstation" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("ARG CODE_OSS_BASE", dockerfile)
        self.assertIn("FROM ${CODE_OSS_BASE}", dockerfile)
        self.assertIn("/google/scripts/refresh-preinstalled-apt-keys.sh", dockerfile)
        self.assertIn("HOME=/opt/antigravity", dockerfile)
        self.assertIn("/usr/local/bin/agy", dockerfile)
        self.assertIn(
            "COPY 210_setup-kestrel-agent.sh /etc/workstation-startup.d/210_setup-kestrel-agent.sh",
            dockerfile,
        )
        # Ensure no COPY/RUN installs directly into /home/user at build time
        for line in dockerfile.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            self.assertNotIn("/home/user", stripped, "Dockerfile must not write to /home/user at build time")

    def test_cloudbuild_config(self) -> None:
        cb = (KIT_DIR / "workstation" / "cloudbuild.yaml").read_text(encoding="utf-8")
        self.assertIn("cloud-workstations-images/predefined/code-oss:latest", cb)
        self.assertIn("CLOUD_LOGGING_ONLY", cb)
        self.assertIn("${_IMAGE_URI}", cb)

    def test_startup_script_embeds_valid_settings_and_validator(self) -> None:
        script_text = (KIT_DIR / "workstation" / "210_setup-kestrel-agent.sh").read_text(encoding="utf-8")
        self.assertIn("/google/samples/agents/keepalive/gemini", script_text)

        settings_raw = _extract_heredoc(script_text, 'cat > "${AGY_DIR}/settings.json"')
        settings = json.loads(settings_raw)
        self.assertTrue(settings["enableTerminalSandbox"])
        self.assertEqual(settings["toolPermission"], "proceed-in-sandbox")
        self.assertFalse(settings["allowNonWorkspaceAccess"])

        validator_code = _extract_heredoc(script_text, 'cat > "${WORKSPACE_DIR}/tracking_validator.py"')
        ast.parse(validator_code)
        ns: dict = {}
        exec(compile(validator_code, "tracking_validator.py", "exec"), ns)
        fn = ns["is_valid_tracking_id"]
        self.assertTrue(fn("KSL-NY-402918"))
        self.assertTrue(fn("KSL-LA-001204"))
        self.assertFalse(fn("BAD-00-123"))
        self.assertFalse(fn("DROP TABLE parcels;"))

    def test_provision_script_hardening_flags(self) -> None:
        prov = (KIT_DIR / "workstation" / "provision_workstation.sh").read_text(encoding="utf-8")
        required_flags = [
            "--enable-private-ip-google-access",
            "--enable-private-endpoint",
            "--disable-public-ip-addresses",
            "--idle-timeout=1800",
            "--idle-action=suspend",
            "--pool-size=0",
            "--shielded-secure-boot",
            "--shielded-vtpm",
            "--shielded-integrity-monitoring",
            "CLOUD_WORKSTATIONS_CONFIG_DISABLE_SUDO=true",
            "roles/artifactregistry.reader",
            "roles/workstations.user",
            "roles/workstations.operationViewer",
            "gcloud workstations ssh",
        ]
        for flag in required_flags:
            self.assertIn(flag, prov, f"Missing expected hardening flag: {flag}")


class TestGkeSandboxManifests(unittest.TestCase):
    def test_agent_sandbox_pod_manifest_six_docs_and_hardening(self) -> None:
        yaml_text = (KIT_DIR / "gke" / "agent-sandbox-pod.yaml").read_text(encoding="utf-8")
        docs = [d.strip() for d in re.split(r"(?m)^---\s*$", yaml_text) if d.strip() and "apiVersion:" in d]
        self.assertEqual(len(docs), 6, "Expected 6 Kubernetes manifests in agent-sandbox-pod.yaml")

        expected_snippets = [
            "pod-security.kubernetes.io/enforce: restricted",
            "automountServiceAccountToken: false",
            "name: kestrel-sandbox-default-deny",
            "name: kestrel-sandbox-scoped-egress",
            "- 10.0.0.0/8",
            "- 172.16.0.0/12",
            "- 192.168.0.0/16",
            "- 169.254.0.0/16",
            "runtimeClassName: gvisor",
            "sandbox.gke.io/runtime: gvisor",
            "runAsNonRoot: true",
            "type: RuntimeDefault",
            "allowPrivilegeEscalation: false",
            "readOnlyRootFilesystem: true",
            "- ALL",
            "sizeLimit: 256Mi",
        ]
        for snippet in expected_snippets:
            self.assertIn(snippet, yaml_text, f"Missing security control in GKE manifest: {snippet}")

        # Verify embedded Python script syntax and validator logic
        py_code = _extract_configmap_python(yaml_text)
        ast.parse(py_code)
        self.assertIn("169.254.169.254", py_code)
        self.assertIn("/etc/kestrel-escape-test", py_code)
        self.assertIn("/workspace/audit-report.txt", py_code)

        # Optional YAML library parse when PyYAML is available
        try:
            import yaml  # type: ignore
        except ImportError:
            yaml = None
        if yaml is not None:
            parsed = [d for d in yaml.safe_load_all(yaml_text) if d is not None]
            kinds = [d["kind"] for d in parsed]
            self.assertEqual(
                kinds,
                ["Namespace", "ServiceAccount", "NetworkPolicy", "NetworkPolicy", "ConfigMap", "Pod"],
            )

    def test_agent_sandbox_crd_template(self) -> None:
        crd_text = (KIT_DIR / "gke" / "agent-sandbox-crd-template.yaml").read_text(encoding="utf-8")
        self.assertIn("apiVersion: extensions.agents.x-k8s.io/v1beta1", crd_text)
        self.assertIn("kind: SandboxTemplate", crd_text)
        self.assertIn("kind: SandboxWarmPool", crd_text)
        self.assertIn("runtimeClassName: gvisor", crd_text)
        self.assertIn("automountServiceAccountToken: false", crd_text)
        self.assertIn("runAsNonRoot: true", crd_text)
        self.assertIn("allowPrivilegeEscalation: false", crd_text)

        try:
            import yaml  # type: ignore
        except ImportError:
            yaml = None
        if yaml is not None:
            parsed = [d for d in yaml.safe_load_all(crd_text) if d is not None]
            self.assertEqual([d["kind"] for d in parsed], ["SandboxTemplate", "SandboxWarmPool"])


class TestShellScriptsAndCleanup(unittest.TestCase):
    def test_bash_syntax_all_scripts(self) -> None:
        scripts = [
            KIT_DIR / "workstation" / "210_setup-kestrel-agent.sh",
            KIT_DIR / "workstation" / "provision_workstation.sh",
            KIT_DIR / "gke" / "deploy_gke_sandbox.sh",
            KIT_DIR / "cleanup.sh",
        ]
        for script in scripts:
            self.assertTrue(script.is_file(), f"Missing script {script}")
            self.assertTrue(os.access(script, os.X_OK), f"Script must be executable: {script}")
            proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, f"bash -n failed on {script}: {proc.stderr}")

    def test_cleanup_dry_run_bottom_up_order(self) -> None:
        env = dict(os.environ, PROJECT_ID="example-sandbox-project", REGION="us-central1")
        proc = subprocess.run(
            ["bash", str(KIT_DIR / "cleanup.sh"), "--dry-run"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        ws_idx = out.index("gcloud workstations delete ")
        cfg_idx = out.index("gcloud workstations configs delete ")
        cls_idx = out.index("gcloud workstations clusters delete ")
        gke_idx = out.index("gcloud container clusters delete ")
        vpc_idx = out.index("gcloud compute networks delete ")
        self.assertLess(ws_idx, cfg_idx, "Workstation must be deleted before config")
        self.assertLess(cfg_idx, cls_idx, "Config must be deleted before cluster")
        self.assertLess(cls_idx, gke_idx, "Cloud Workstations teardown precedes GKE cluster")
        self.assertLess(gke_idx, vpc_idx, "GKE cluster teardown precedes VPC deletion")
        self.assertIn("return hourly cost to $0", out)


if __name__ == "__main__":
    unittest.main()
