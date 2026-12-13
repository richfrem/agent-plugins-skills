#!/usr/bin/env python3
"""Tests that audit.py accepts pure APM packages (apm.yml), agents/, and tests/ or evals/."""

import tempfile
import unittest
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit


class TestAuditApmAlignment(unittest.TestCase):
    def test_pure_apm_package_with_agents_and_tests_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "apm-pkg"
            skill = plugin / ".apm" / "skills" / "demo-skill"
            (skill / "references").mkdir(parents=True)
            (skill / "agents").mkdir()
            (skill / "tests").mkdir()
            (plugin / "apm.yml").write_text("name: demo-pkg\nversion: 1.0.0\n", encoding="utf-8")
            (plugin / "README.md").write_text("# Demo\n\n```\n├── apm.yml\n└── .apm/\n```\n", encoding="utf-8")
            (skill / "SKILL.md").write_text("---\nname: demo-skill\ndescription: Demo.\n---\n# Demo\n", encoding="utf-8")
            (skill / "tests" / "test_demo.py").write_text("def test_ok(): pass\n", encoding="utf-8")

            self.assertTrue(audit.audit_plugin(str(plugin)))

    def test_missing_both_manifests_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "no-manifest"
            plugin.mkdir()
            self.assertFalse(audit.audit_plugin(str(plugin)))


if __name__ == "__main__":
    unittest.main()
