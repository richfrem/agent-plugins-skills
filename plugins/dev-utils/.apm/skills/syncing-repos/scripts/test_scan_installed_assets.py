"""Tests for scan_installed_assets.py.

Purpose: Verifies cross-platform global and local harness scanning, git-tracked vs untracked detection, and advisor findings.
Key Input Dependencies: `scan_installed_assets.py` in the same directory; `git` CLI on PATH.
Functions: _git, test_scan_global_and_project_advisor, test_apm_yml_audit_findings, test_cli_json_and_text_output
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import scan_installed_assets as sia


def _git(cwd: Path, *args: str) -> None:
    """Run git in `cwd`."""
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_scan_global_and_project_advisor(tmp_path: Path) -> None:
    """Scanner detects global backups/unbacked skills, tracked vs untracked project assets, and shadowing."""
    home = tmp_path / "home"
    projects = tmp_path / "Projects"
    home.mkdir()
    projects.mkdir()

    # Global harness skills: one backed, one backup, one unbacked, one .system
    for name in ("my-skill", "my-skill.backup-20261201", "stale-skill"):
        d = home / ".claude" / "skills" / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
    sys_dir = home / ".codex" / "skills" / ".system" / "builtin"
    sys_dir.mkdir(parents=True)
    (sys_dir / "SKILL.md").write_text("# builtin\n", encoding="utf-8")

    # Manifest repo with global scope, but untracked local .claude/skills shadowing global
    repo_a = projects / "repo-a"
    repo_a.mkdir()
    _git(repo_a, "init", "-b", "main")
    _git(repo_a, "config", "user.name", "Test")
    _git(repo_a, "config", "user.email", "test@example.com")
    src_skill = repo_a / "skills" / "my-skill"
    src_skill.mkdir(parents=True)
    (src_skill / "SKILL.md").write_text("# my-skill\n", encoding="utf-8")
    _git(repo_a, "add", "skills/my-skill/SKILL.md")
    _git(repo_a, "commit", "-m", "add skill")

    # Untracked local copy inside repo-a
    shadow = repo_a / ".claude" / "skills" / "my-skill"
    shadow.mkdir(parents=True)
    (shadow / "SKILL.md").write_text("# shadow\n", encoding="utf-8")

    # Unregistered project with hooks
    repo_b = projects / "unregistered-repo"
    (repo_b / ".github" / "workflows").mkdir(parents=True)
    (repo_b / ".github" / "workflows" / "ci.yml").write_text("name: ci\n", encoding="utf-8")
    (repo_b / ".claude" / "hooks").mkdir(parents=True)
    (repo_b / ".claude" / "hooks" / "pre.sh").write_text("#!/bin/sh\n", encoding="utf-8")

    manifest_file = tmp_path / "repos-manifest.json"
    manifest_file.write_text(
        json.dumps({"repos": [{"name": "repo-a", "path": str(repo_a), "apm_install": True}]}),
        encoding="utf-8",
    )

    report = sia.scan_all(projects_root=projects, manifest_path=manifest_file, home_dir=home)
    targets = {f["target"]: f for f in report["findings"]}
    assert ".claude:my-skill.backup-20261201" in targets
    assert ".claude:stale-skill" in targets
    assert ".codex:.system" not in targets
    assert str(repo_a.resolve()) in targets
    assert "shadow" in targets[str(repo_a.resolve())]["message"]
    assert str(repo_b.resolve()) in targets


def test_apm_yml_audit_findings(tmp_path: Path) -> None:
    """Scanner flags missing local paths, apm_install=false repos, and GitHub duplicates in ~/.apm/apm.yml."""
    home = tmp_path / "home"
    (home / ".apm").mkdir(parents=True)
    existing_repo = tmp_path / "Projects" / "plain-repo"
    existing_repo.mkdir(parents=True)
    (home / ".apm" / "apm.yml").write_text(
        f"dependencies:\n  apm:\n    - {tmp_path / 'Projects' / 'missing-repo'}\n    - {existing_repo}\n    - owner/plain-repo\n",
        encoding="utf-8",
    )
    manifest = tmp_path / "repos-manifest.json"
    manifest.write_text(
        json.dumps({"repos": [{"name": "plain-repo", "path": str(existing_repo), "apm_install": False}]}),
        encoding="utf-8",
    )
    report = sia.scan_all(projects_root=tmp_path / "Projects", manifest_path=manifest, home_dir=home)
    targets = {f["target"] for f in report["findings"]}
    assert f"apm.yml:{tmp_path / 'Projects' / 'missing-repo'}" in targets
    assert f"apm.yml:{existing_repo}" in targets
    assert "apm.yml:owner/plain-repo" in targets


def test_cli_json_and_text_output(tmp_path: Path, capsys: Any) -> None:
    """CLI emits valid JSON and text summaries."""
    manifest_file = tmp_path / "missing.json"
    rc_text = sia.main(["--manifest", str(manifest_file), "--home-dir", str(tmp_path), "--format", "text"])
    assert rc_text == 0
    assert "Manifest:" in capsys.readouterr().out

    rc_json = sia.main(["--manifest", str(manifest_file), "--home-dir", str(tmp_path), "--format", "json"])
    assert rc_json == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["manifest_found"] is False
