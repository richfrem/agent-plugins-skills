#!/usr/bin/env python3
"""
Unit tests for apm_consumer.py (install-apm-package skill).

Purpose:
    Validates consumer tooling logic without network or a real APM install (run_apm is
    replaced by a recorder):
    1. Unpinned installs are refused; pinned specs are built as owner/repo/plugins/<p>#<ref>
    2. dependency_key handles APM's string and dict (--skill) entry forms
    3. set-ref rewrites refs on both entry forms for --source only
    4. several plugins are installed by one APM command
    5. --checkout installs from a local clone only when its copies are materialized

Key Input Dependencies:
    - ../scripts/apm_consumer.py (module under test)
"""

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import apm_consumer as consumer  # noqa: E402

SRC = "richfrem/agent-plugins-skills"


class TestApmConsumer(unittest.TestCase):
    """Consumer commands against a temporary home directory."""

    def setUp(self) -> None:
        """Redirect the home directory and record APM calls instead of running them."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # POSIX reads HOME, Windows reads USERPROFILE.
        env = mock.patch.dict(os.environ, {"HOME": self.tmp.name, "USERPROFILE": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        # Never run against the real global APM state.
        self.assertEqual(consumer.apm_home(), Path(self.tmp.name) / ".apm")
        self.calls: list[list[str]] = []
        self.real_run = consumer.run_apm
        consumer.run_apm = lambda apm, args, cwd=None: self.calls.append(args) or 0
        (Path(self.tmp.name) / ".apm").mkdir()

    def tearDown(self) -> None:
        """Restore run_apm."""
        consumer.run_apm = self.real_run

    def _write_manifest(self, deps: list) -> None:
        manifest = {"name": "global", "dependencies": {"apm": deps}}
        (consumer.apm_home() / "apm.yml").write_text(yaml.safe_dump(manifest))

    def _args(self, **kw) -> argparse.Namespace:
        base = {"apm": "apm", "source": SRC, "targets": "claude,copilot,agy,codex", "is_global": True,
                "skill": None, "allow_unpinned": False, "ref": None, "plugins": "dev-utils",
                "checkout": None}
        base.update(kw)
        return argparse.Namespace(**base)

    def test_unpinned_install_refused_and_spec_pinned(self) -> None:
        self.assertEqual(consumer.cmd_install(self._args()), 2)
        self.assertEqual(self.calls, [])
        self.assertEqual(consumer.cmd_install(self._args(ref="abc123")), 0)
        self.assertEqual(self.calls[0][:2], ["install", f"{SRC}/plugins/dev-utils#abc123"])
        self.assertIn("--global", self.calls[0])

    def test_checkout_tool_path_matches_repository(self) -> None:
        """checkout_ready finds materialize_copies.py in a clone with the current layout."""
        tool = Path(consumer.__file__).resolve().with_name("materialize_copies.py")
        root = tool.parents[6]
        if not (root / "plugins").is_dir():
            self.skipTest("not running from the source repository")
        self.assertTrue(consumer.checkout_ready(root))

    def test_checkout_install_requires_materialized_clone(self) -> None:
        clone = Path(self.tmp.name) / "clone"
        (clone / "plugins" / "dev-utils").mkdir(parents=True)
        self.assertEqual(consumer.cmd_install(self._args(checkout=str(clone))), 2)  # no materialize tool
        consumer.checkout_ready = lambda checkout: True
        self.assertEqual(consumer.cmd_install(self._args(checkout=str(clone), skill=["managing-adrs"])), 0)
        self.assertEqual(self.calls[-1][:2], ["install", str(clone.resolve() / "plugins" / "dev-utils")])

    def test_dependency_key_forms(self) -> None:
        self.assertEqual(consumer.dependency_key(f"{SRC}/plugins/a#r1"), f"{SRC}/plugins/a")
        self.assertEqual(consumer.dependency_key({"git": f"{SRC}/plugins/b", "ref": "r1"}), f"{SRC}/plugins/b")

    def test_set_ref_rewrites_both_forms_for_source_only(self) -> None:
        self._write_manifest([f"{SRC}/plugins/a#old", {"git": f"{SRC}/plugins/b", "ref": "old", "skills": ["x"]},
                              "other/repo/pkg#keep"])
        self.assertEqual(consumer.cmd_set_ref(self._args(ref="new")), 0)
        deps = yaml.safe_load((consumer.apm_home() / "apm.yml").read_text())["dependencies"]["apm"]
        self.assertEqual(deps[0], f"{SRC}/plugins/a#new")
        self.assertEqual(deps[1]["ref"], "new")
        self.assertEqual(deps[2], "other/repo/pkg#keep")
        self.assertFalse((consumer.apm_home() / "backups").exists())
        self.assertEqual(self.calls[-1], ["install", "--global"])

    def test_several_plugins_use_one_command(self) -> None:
        self.assertEqual(consumer.cmd_install(self._args(plugins="dev-utils, agent-memory", ref="r1")), 0)
        self.assertEqual(self.calls, [["install", f"{SRC}/plugins/dev-utils#r1", f"{SRC}/plugins/agent-memory#r1",
                                       "--target", "claude,copilot,agy,codex", "--global"]])

    def test_empty_plugin_list_is_refused(self) -> None:
        self.assertEqual(consumer.cmd_install(self._args(plugins=" , ", ref="r1")), 2)
        self.assertEqual(self.calls, [])

    def test_failed_install_is_reported(self) -> None:
        consumer.run_apm = lambda apm, args, cwd=None: 3
        self.assertEqual(consumer.cmd_install(self._args(ref="r1")), 1)


if __name__ == "__main__":
    unittest.main()
