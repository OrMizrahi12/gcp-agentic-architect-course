"""Offline validation tests for Lesson 3.6 Kestrel Couriers Skill Registry bundles.

Verifies Google Cloud Skill Registry async payload rules (YAML frontmatter,
archive limits, revision markers), shell script syntax, dry-run cleanup safety,
and exam-facts card coverage without calling paid cloud APIs ($0.00).
"""

from __future__ import annotations

import io
import re
import subprocess
import unittest
import zipfile
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


def parse_frontmatter(md_text: str) -> tuple[dict[str, str], str]:
    """Parse minimal YAML frontmatter delimited by --- lines."""
    lines = md_text.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        raise ValueError("Missing opening YAML frontmatter delimiter '---'")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("Missing closing YAML frontmatter delimiter '---'")
    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if not line.strip():
            continue
        key, sep, val = line.partition(":")
        if not sep:
            raise ValueError(f"Malformed frontmatter line: {line!r}")
        meta[key.strip()] = val.strip()
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def build_zip_bytes(skill_dir: Path) -> bytes:
    """Pack SKILL.md into an in-memory ZIP archive matching publish_and_cleanup.sh."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(skill_dir / "SKILL.md", arcname="SKILL.md")
    return buf.getvalue()


class TestSkillRegistryBundles(unittest.TestCase):
    def test_v1_and_v2_frontmatter_rules(self) -> None:
        for version, expected_marker in (
            ("v1", "REVISION_MARKER: v1 (SLA-01..03)"),
            ("v2", "REVISION_MARKER: v2 (SLA-01..04)"),
        ):
            skill_path = KIT_DIR / version / "SKILL.md"
            self.assertTrue(skill_path.is_file(), f"Missing {skill_path}")
            text = skill_path.read_text(encoding="utf-8")
            meta, body = parse_frontmatter(text)

            name = meta.get("name", "")
            desc = meta.get("description", "")
            self.assertEqual(name, "kestrel-parcel-review")
            self.assertLessEqual(len(name), 64)
            self.assertRegex(name, NAME_RE)
            self.assertFalse(name.startswith("gcp-"))
            self.assertTrue(1 <= len(desc) <= 1024)
            self.assertLessEqual(len(body), 500_000)
            self.assertIn(expected_marker, body)

    def test_v2_adds_sla_04_hazmat_check(self) -> None:
        v1_body = (KIT_DIR / "v1" / "SKILL.md").read_text(encoding="utf-8")
        v2_body = (KIT_DIR / "v2" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("SLA-04", v1_body)
        self.assertIn("SLA-04 Hazardous-Goods Manifest Verification", v2_body)
        self.assertIn("hazmat_class", v2_body)

    def test_zip_payload_limits(self) -> None:
        for version in ("v1", "v2"):
            raw = build_zip_bytes(KIT_DIR / version)
            self.assertGreater(len(raw), 0)
            self.assertLessEqual(len(raw), 10 * 1024 * 1024)
            with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
                infos = zf.infolist()
                self.assertEqual([i.filename for i in infos], ["SKILL.md"])
                self.assertLessEqual(len(infos), 10_000)
                total_unzipped = sum(i.file_size for i in infos)
                self.assertLessEqual(total_unzipped, 500 * 1024 * 1024)
                self.assertLessEqual(total_unzipped / len(raw), 100.0)
                for info in infos:
                    self.assertFalse(info.filename.startswith(("/", "\\")))
                    self.assertNotIn("..", Path(info.filename).parts)
                    self.assertLessEqual(len(Path(info.filename).parts), 8)

    def test_shell_scripts_syntax_and_dry_run_cleanup(self) -> None:
        for script_name in ("publish_and_cleanup.sh", "cleanup.sh"):
            script_path = KIT_DIR / script_name
            self.assertTrue(script_path.is_file())
            res = subprocess.run(
                ["bash", "-n", str(script_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        dry = subprocess.run(
            ["bash", str(KIT_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("DRY_RUN_OK", dry.stdout)
        self.assertIn("$0.00/hr", dry.stdout)

    def test_exam_facts_card_covers_three_layers_and_traps(self) -> None:
        card = (KIT_DIR / "skill-registry-vs-agent-registry-card.md").read_text(
            encoding="utf-8"
        )
        for token in (
            "Local / Git Skill Files",
            "Skill Registry",
            "Agent Registry",
            "aiplatform.googleapis.com",
            "agentregistry.googleapis.com",
            "ENABLED_BLOCKING",
            "roles/aiplatform.viewer",
            "Trap 1",
            "Trap 2",
            "Trap 3",
        ):
            self.assertIn(token, card)


if __name__ == "__main__":
    unittest.main()
