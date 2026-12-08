#!/usr/bin/env python3
"""
Plug-and-Play Independence & Isolation Test for agent-orchestration
===================================================================

Verifies:
1. Copy with symlinks dereferenced into an isolated temporary directory.
2. Full execution of plugin test suite in isolation (no external sibling plugins present).
3. No module imports code from a sibling plugin.

Purpose:
    Tests for isolation.

Key Input Dependencies:
    os, pathlib, re, shutil, subprocess, sys, tempfile, unittest
"""

import sys
import os
import re
import shutil
import tempfile
import subprocess
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent


class TestPluginIsolation(unittest.TestCase):

    def setUp(self):
        """Create the temporary fixtures each test needs."""
        self.temp_isolated_dir = tempfile.mkdtemp(prefix="isolated_orchestration_")
        self.dest_plugin = Path(self.temp_isolated_dir) / "agent-orchestration"

        # Copy plugin with symlinks dereferenced (symlinks=False copies target file content)
        shutil.copytree(PLUGIN_ROOT, self.dest_plugin, symlinks=False)

    def tearDown(self):
        """Remove the temporary fixtures."""
        shutil.rmtree(self.temp_isolated_dir, ignore_errors=True)

    def test_run_tests_in_standalone_isolation(self):
        """Run the plugin's core test suites in the isolated directory."""
        tests_to_run = [
            "tests/test_loop_strategies.py",
            "tests/test_validate_manifest.py",
            "tests/test_graph_runner.py"
        ]
        cmd = [sys.executable, "-m", "pytest"] + tests_to_run + ["-v"]
        res = subprocess.run(
            cmd,
            cwd=self.dest_plugin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        self.assertEqual(
            res.returncode, 0,
            f"Test suite failed when running in isolated directory:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )

    def test_no_imports_from_sibling_plugins(self):
        """No module may import another plugin's code; optional integrations are looked up at run time."""
        banned = re.compile(r"^\s*(from|import)\s+(agent_agentic_os|control_plane)\b")
        violations = [
            f"{p.relative_to(self.dest_plugin)}:{n}: {line.strip()}"
            for p in self.dest_plugin.rglob("*.py")
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1)
            if banned.match(line)
        ]
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
