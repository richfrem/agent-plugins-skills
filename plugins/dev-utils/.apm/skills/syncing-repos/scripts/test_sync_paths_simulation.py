"""Code-based end-to-end path simulation tests for syncing-repos scripts.

Purpose: Simulates git-only/non-APM, restructured-origin, mixed APM/non-APM, and dirty-tree sync paths.
Key Input Dependencies: `reconcile_tree.py` and `scan_installed_assets.py` in this directory; `git` CLI.
Functions: _git, _init_repo_pair, test_non_apm_git_only_workspace_path,
    test_restructured_origin_dry_run_then_execute_path, test_mixed_apm_and_plain_repos_advisor_path,
    test_dirty_single_repo_refused_until_stashed_path
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import reconcile_tree as rt
import scan_installed_assets as sia


def _git(cwd: Path, *args: str) -> str:
    """Run git in `cwd` and return stdout."""
    res = subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)
    return res.stdout.strip()


def _init_repo_pair(tmp_path: Path, name: str) -> tuple[Path, Path]:
    """Create a bare origin remote and local clone on `main`."""
    remote = tmp_path / f"{name}.git"
    local = tmp_path / "Projects" / name
    local.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(remote), str(local)], check=True, capture_output=True)
    _git(local, "config", "user.name", "Test")
    _git(local, "config", "user.email", "test@example.com")
    (local / ".gitignore").write_text(".venv/\n.env\n__pycache__/\n", encoding="utf-8")
    (local / "README.md").write_text(f"# {name}\n", encoding="utf-8")
    _git(local, "add", ".gitignore", "README.md")
    _git(local, "commit", "-m", "init")
    _git(local, "push", "-u", "origin", "main")
    return remote, local


def test_non_apm_git_only_workspace_path(tmp_path: Path) -> None:
    """Non-APM users/repos work cleanly with zero APM packages or global skill folders."""
    home = tmp_path / "home"
    home.mkdir()
    _, plain_repo = _init_repo_pair(tmp_path, "plain-app")
    (plain_repo / ".github" / "workflows").mkdir(parents=True)
    (plain_repo / ".github" / "workflows" / "ci.yml").write_text("name: ci\n", encoding="utf-8")
    _git(plain_repo, "add", ".github/workflows/ci.yml")
    _git(plain_repo, "commit", "-m", "add ci")
    _git(plain_repo, "push", "origin", "main")

    manifest = tmp_path / "repos-manifest.json"
    manifest.write_text(
        json.dumps({"repos": [{"name": "plain-app", "path": str(plain_repo), "apm_install": False}]}),
        encoding="utf-8",
    )

    rec = rt.reconcile_repo(plain_repo, execute=False)
    assert rec["ok"] is True
    assert rec["plan"]["remove_untracked"] == []

    report = sia.scan_all(projects_root=tmp_path / "Projects", manifest_path=manifest, home_dir=home)
    assert report["findings"] == []


def test_restructured_origin_dry_run_then_execute_path(tmp_path: Path) -> None:
    """Simulates Option 4: origin/main moves folder while caches and .venv exist locally."""
    remote, local = _init_repo_pair(tmp_path, "restructured")
    (local / "old_mod").mkdir()
    (local / "old_mod" / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(local, "add", "old_mod/app.py")
    _git(local, "commit", "-m", "add old_mod")
    _git(local, "push", "origin", "main")

    (local / ".venv").mkdir()
    (local / ".venv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (local / "old_mod" / "__pycache__").mkdir()
    (local / "old_mod" / "__pycache__" / "app.pyc").write_text("pyc", encoding="utf-8")

    other = tmp_path / "other"
    subprocess.run(["git", "clone", str(remote), str(other)], check=True, capture_output=True)
    _git(other, "config", "user.name", "Other")
    _git(other, "config", "user.email", "other@example.com")
    (other / "src").mkdir()
    _git(other, "mv", "old_mod/app.py", "src/app.py")
    _git(other, "commit", "-m", "move to src")
    _git(other, "push", "origin", "main")

    _git(local, "pull", "--ff-only", "origin", "main")
    dry = rt.reconcile_repo(local, execute=False)
    assert dry["ok"] is True
    assert (local / "old_mod").exists()
    applied = rt.reconcile_repo(local, execute=True)
    assert applied["ok"] is True
    assert not (local / "old_mod").exists()
    assert (local / ".venv" / "pyvenv.cfg").exists()
    assert (local / "src" / "app.py").exists()


def test_mixed_apm_and_plain_repos_advisor_path(tmp_path: Path) -> None:
    """Simulates Option 5 across global-scoped APM, local-scoped APM, and non-APM repos."""
    home = tmp_path / "home"
    home.mkdir()
    _, global_repo = _init_repo_pair(tmp_path, "global-skills")
    (global_repo / "skills" / "alpha").mkdir(parents=True)
    (global_repo / "skills" / "alpha" / "SKILL.md").write_text("# alpha\n", encoding="utf-8")
    _git(global_repo, "add", "skills/alpha/SKILL.md")
    _git(global_repo, "commit", "-m", "alpha")
    _git(global_repo, "push", "origin", "main")

    _, local_repo = _init_repo_pair(tmp_path, "local-consumer")
    (local_repo / ".agents" / "skills" / "alpha").mkdir(parents=True)
    (local_repo / ".agents" / "skills" / "alpha" / "SKILL.md").write_text("# alpha\n", encoding="utf-8")

    # Install alpha globally AND add an unbacked skill
    for name in ("alpha", "orphan-old"):
        d = home / ".claude" / "skills" / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")

    manifest = tmp_path / "repos-manifest.json"
    manifest.write_text(
        json.dumps({
            "repos": [
                {"name": "global-skills", "path": str(global_repo), "apm_install": True, "apm_scope": "global"},
                {"name": "local-consumer", "path": str(local_repo), "apm_install": True, "apm_scope": "local"},
            ]
        }),
        encoding="utf-8",
    )

    report = sia.scan_all(projects_root=tmp_path / "Projects", manifest_path=manifest, home_dir=home)
    targets = {f["target"] for f in report["findings"]}
    assert ".claude:orphan-old" in targets
    assert ".claude:alpha" not in targets
    assert str(local_repo.resolve()) not in targets


def test_dirty_single_repo_refused_until_stashed_path(tmp_path: Path) -> None:
    """Simulates dirty explicit single-repo sync: reconcile refuses until stashed/synced."""
    _, local = _init_repo_pair(tmp_path, "dirty-repo")
    (local / "README.md").write_text("edited locally\n", encoding="utf-8")

    blocked = rt.reconcile_repo(local, execute=False)
    assert blocked["ok"] is False
    assert "uncommitted" in blocked["error"]

    _git(local, "stash", "push", "-m", "wip")
    clean = rt.reconcile_repo(local, execute=False)
    assert clean["ok"] is True
