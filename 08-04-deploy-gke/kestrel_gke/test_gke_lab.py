"""Comprehensive unit tests for Lesson 8.4 (Deploy to GKE).

Passes under BOTH:
  - python3 -m unittest -v test_gke_lab.py
  - uv run --with pyyaml --with pytest pytest -v test_gke_lab.py
"""

from __future__ import annotations

import os
import re
import subprocess
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - stdlib-only unittest path
    yaml = None

from kestrel_dispatch.agent import check_delay_credit, lookup_parcel

LAB_DIR = Path(__file__).resolve().parent
MANIFESTS_DIR = LAB_DIR / "manifests"
EXPECTED_MANIFESTS = [
    "namespace.yaml",
    "serviceaccount.yaml",
    "deployment.yaml",
    "service.yaml",
    "hpa.yaml",
    "networkpolicy.yaml",
]
HEBREW_RE = re.compile(r"[\u0590-\u05FF]")
FORBIDDEN_LEAKS = [
    "begin private key",
    "private_key_id",
    "google_application_credentials",
    "kestrelcouriers.com",
]


def _load_yaml(path: Path) -> dict | None:
    if yaml is None:
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path.name} did not parse to mapping"
    return data


def _parse_cpu_milli(val: str) -> int:
    s = str(val).strip()
    return int(s[:-1]) if s.endswith("m") else int(float(s) * 1000)


def _parse_mem_mib(val: str) -> int:
    s = str(val).strip()
    if s.endswith("Gi"):
        return int(float(s[:-2]) * 1024)
    if s.endswith("Mi"):
        return int(float(s[:-2]))
    raise ValueError(f"Unsupported memory quantity: {val}")


class TestKestrelGkeLab(unittest.TestCase):
    """Validate manifests, WIF scripts, agent tools, and cleanliness."""

    def test_all_manifests_exist_and_parse(self) -> None:
        for name in EXPECTED_MANIFESTS:
            path = MANIFESTS_DIR / name
            self.assertTrue(path.is_file(), f"Missing {name}")
            text = path.read_text(encoding="utf-8")
            self.assertIn("apiVersion:", text)
            self.assertIn("kind:", text)
            self.assertIn("metadata:", text)
            if yaml is not None:
                doc = _load_yaml(path)
                assert doc is not None
                self.assertIn("apiVersion", doc)
                self.assertIn("kind", doc)

    def test_namespace_enforces_restricted_pss(self) -> None:
        path = MANIFESTS_DIR / "namespace.yaml"
        text = path.read_text(encoding="utf-8")
        self.assertIn("name: kestrel-agents", text)
        self.assertIn(
            "pod-security.kubernetes.io/enforce: restricted", text
        )
        if yaml is not None:
            doc = _load_yaml(path)
            assert doc is not None
            self.assertEqual(doc["kind"], "Namespace")
            self.assertEqual(doc["metadata"]["name"], "kestrel-agents")
            labels = doc["metadata"]["labels"]
            self.assertEqual(
                labels["pod-security.kubernetes.io/enforce"], "restricted"
            )

    def test_serviceaccount_uses_direct_wif_without_keys(self) -> None:
        path = MANIFESTS_DIR / "serviceaccount.yaml"
        text = path.read_text(encoding="utf-8")
        self.assertIn("name: dispatch-agent-ksa", text)
        self.assertIn("namespace: kestrel-agents", text)
        self.assertNotIn("iam.gke.io/gcp-service-account", text)
        self.assertNotIn("GOOGLE_APPLICATION_CREDENTIALS", text)
        if yaml is not None:
            doc = _load_yaml(path)
            assert doc is not None
            self.assertEqual(doc["kind"], "ServiceAccount")
            self.assertEqual(doc["metadata"]["name"], "dispatch-agent-ksa")
            self.assertNotIn("annotations", doc["metadata"])

    def test_deployment_hardening_probes_env_and_autopilot_ratio(self) -> None:
        path = MANIFESTS_DIR / "deployment.yaml"
        text = path.read_text(encoding="utf-8")
        self.assertIn("serviceAccountName: dispatch-agent-ksa", text)
        self.assertIn("runAsNonRoot: true", text)
        self.assertIn("allowPrivilegeEscalation: false", text)
        self.assertIn("readOnlyRootFilesystem: true", text)
        self.assertIn("GOOGLE_GENAI_USE_ENTERPRISE", text)
        self.assertIn("readinessProbe:", text)
        self.assertIn("livenessProbe:", text)
        self.assertIn("startupProbe:", text)
        self.assertIn("path: /health", text)
        self.assertIn("terminationGracePeriodSeconds:", text)
        self.assertIn("SESSION_SERVICE_URI", text)
        # Anti-patterns must NEVER appear
        self.assertNotIn("GOOGLE_APPLICATION_CREDENTIALS", text)
        self.assertNotIn(".json", text)
        self.assertNotIn("iam.gke.io/gke-metadata-server-enabled", text)

        if yaml is not None:
            doc = _load_yaml(path)
            assert doc is not None
            self.assertEqual(doc["kind"], "Deployment")
            pod_spec = doc["spec"]["template"]["spec"]
            self.assertEqual(
                pod_spec["serviceAccountName"], "dispatch-agent-ksa"
            )
            self.assertTrue(pod_spec["securityContext"]["runAsNonRoot"])
            self.assertEqual(
                pod_spec["securityContext"]["seccompProfile"]["type"],
                "RuntimeDefault",
            )
            self.assertNotIn("nodeSelector", pod_spec)
            container = pod_spec["containers"][0]
            sc = container["securityContext"]
            self.assertFalse(sc["allowPrivilegeEscalation"])
            self.assertTrue(sc["readOnlyRootFilesystem"])
            self.assertEqual(sc["capabilities"]["drop"], ["ALL"])

            req = container["resources"]["requests"]
            lim = container["resources"]["limits"]
            cpu_m = _parse_cpu_milli(req["cpu"])
            mem_mi = _parse_mem_mib(req["memory"])
            self.assertGreaterEqual(cpu_m, 250)
            self.assertGreaterEqual(mem_mi, 512)
            # Autopilot general-purpose CPU:memory ratio is 1:1 to 1:6.5
            ratio_gib_per_vcpu = (mem_mi / 1024.0) / (cpu_m / 1000.0)
            self.assertGreaterEqual(ratio_gib_per_vcpu, 1.0)
            self.assertLessEqual(ratio_gib_per_vcpu, 6.5)
            self.assertGreaterEqual(
                _parse_cpu_milli(lim["cpu"]), cpu_m
            )
            self.assertGreaterEqual(
                _parse_mem_mib(lim["memory"]), mem_mi
            )

            env_map = {e["name"]: e for e in container["env"]}
            self.assertEqual(
                env_map["GOOGLE_GENAI_USE_ENTERPRISE"]["value"], "TRUE"
            )
            self.assertEqual(
                env_map["SERVE_WEB_INTERFACE"]["value"], "false"
            )
            self.assertIn("valueFrom", env_map["SESSION_SERVICE_URI"])
            self.assertEqual(
                container["readinessProbe"]["httpGet"]["path"], "/health"
            )
            self.assertEqual(
                container["livenessProbe"]["httpGet"]["path"], "/health"
            )

    def test_service_is_private_clusterip(self) -> None:
        path = MANIFESTS_DIR / "service.yaml"
        text = path.read_text(encoding="utf-8")
        self.assertIn("type: ClusterIP", text)
        self.assertNotIn("type: LoadBalancer", text)
        if yaml is not None:
            doc = _load_yaml(path)
            assert doc is not None
            self.assertEqual(doc["spec"]["type"], "ClusterIP")

    def test_hpa_and_networkpolicy(self) -> None:
        hpa_path = MANIFESTS_DIR / "hpa.yaml"
        hpa_text = hpa_path.read_text(encoding="utf-8")
        self.assertIn("apiVersion: autoscaling/v2", hpa_text)
        self.assertIn("minReplicas: 2", hpa_text)
        self.assertIn("maxReplicas: 10", hpa_text)
        if yaml is not None:
            hpa = _load_yaml(hpa_path)
            assert hpa is not None
            self.assertEqual(hpa["kind"], "HorizontalPodAutoscaler")
            self.assertEqual(
                hpa["spec"]["scaleTargetRef"]["name"], "kestrel-dispatch"
            )
            self.assertGreater(
                hpa["spec"]["maxReplicas"], hpa["spec"]["minReplicas"]
            )

        np_path = MANIFESTS_DIR / "networkpolicy.yaml"
        np_text = np_path.read_text(encoding="utf-8")
        self.assertIn("kind: NetworkPolicy", np_text)
        self.assertIn("169.254.169.254/32", np_text)
        self.assertIn("169.254.169.252/32", np_text)
        self.assertIn("port: 988", np_text)
        self.assertIn("10.0.0.0/8", np_text)
        if yaml is not None:
            np_doc = _load_yaml(np_path)
            assert np_doc is not None
            self.assertEqual(
                np_doc["spec"]["policyTypes"], ["Ingress", "Egress"]
            )

    def test_shell_scripts_syntax_wif_and_cleanup(self) -> None:
        deploy_sh = LAB_DIR / "deploy_gke.sh"
        cleanup_sh = LAB_DIR / "cleanup.sh"
        for sh in (deploy_sh, cleanup_sh):
            res = subprocess.run(
                ["bash", "-n", str(sh)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                res.returncode, 0, f"bash -n failed on {sh.name}: {res.stderr}"
            )

        env = os.environ.copy()
        env["PROJECT_ID"] = "kestrel-paa-lab"
        env["PROJECT_NUMBER"] = "123456789012"
        iam_run = subprocess.run(
            ["bash", str(deploy_sh), "--dry-run", "iam"],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        expected_principal = (
            "principal://iam.googleapis.com/projects/123456789012/"
            "locations/global/workloadIdentityPools/"
            "kestrel-paa-lab.svc.id.goog/"
            "subject/ns/kestrel-agents/sa/dispatch-agent-ksa"
        )
        self.assertIn(expected_principal, iam_run.stdout)
        self.assertIn("roles/aiplatform.user", iam_run.stdout)

        cluster_run = subprocess.run(
            ["bash", str(deploy_sh), "--dry-run", "cluster"],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        self.assertIn("clusters create-auto", cluster_run.stdout)
        self.assertIn("--enable-private-nodes", cluster_run.stdout)

        clean_run = subprocess.run(
            ["bash", str(cleanup_sh), "--dry-run"],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        self.assertIn("clusters delete", clean_run.stdout)
        self.assertIn("--quiet", clean_run.stdout)
        self.assertIn(expected_principal, clean_run.stdout)
        self.assertIn("$0.00/hr", clean_run.stdout)

    def test_agent_tools_and_container_hygiene(self) -> None:
        delayed = lookup_parcel("KST-4082")
        self.assertEqual(delayed["status"], "DELAYED")
        self.assertEqual(delayed["delay_hours"], 26)
        credit = check_delay_credit("KST-4082", "priority")
        self.assertTrue(credit["eligible"])
        self.assertEqual(credit["credit_usd"], 40.0)
        self.assertTrue(credit["auto_approved"])

        delivered = check_delay_credit("KST-7719", "standard")
        self.assertFalse(delivered["eligible"])
        missing = lookup_parcel("KST-0000")
        self.assertEqual(missing["status"], "not_found")

        dockerfile = (LAB_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER 10001:10001", dockerfile)
        dockerignore = (LAB_DIR / ".dockerignore").read_text(encoding="utf-8")
        self.assertIn("sessions.db", dockerignore)
        reqs = (LAB_DIR / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("google-adk[db]==2.15.1", reqs)

    def test_width_limit_and_zero_leaks(self) -> None:
        files = [
            LAB_DIR / "gke-decision-card.md",
            LAB_DIR / "deploy_gke.sh",
            LAB_DIR / "cleanup.sh",
            LAB_DIR / "Dockerfile",
            LAB_DIR / "main.py",
            LAB_DIR / "kestrel_dispatch" / "agent.py",
            *(MANIFESTS_DIR / n for n in EXPECTED_MANIFESTS),
        ]
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertFalse(
                HEBREW_RE.search(text), f"Hebrew text found in {path.name}"
            )
            low = text.lower()
            for tok in FORBIDDEN_LEAKS:
                self.assertNotIn(
                    tok, low, f"Forbidden token {tok!r} in {path.name}"
                )
            for lineno, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.name}:{lineno} exceeds 76 cols ({len(line)})",
                )


if __name__ == "__main__":
    unittest.main()
