"""Tests for reconcile_tree.py.

Purpose:
    Verifies sync-state guards, gitignored path protection, disposable cache
    cleanup in dead moved directories, custom policy overrides, and CLI output.

Key Input Dependencies:
    - `reconcile_tree.py` in the same directory.
    - `git` CLI available on PATH.

Functions:
    _git, _init_synced_repo, test_refuses_unsynced_or_feature_branch,
    test_restructured_origin_removes_dead_dir_and_preserves_gitignored,
    test_protected_descendant_in_untracked_dir_is_preserved,
    test_custom_policy_protects_untracked_dir, test_cli_text_format_and_exit_codes
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import reconcile_tree as rt


def _git(cwd: Path, *args: str) -> str:
    """Run git in `cwd` and raise on failure."""
    res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def _init_synced_repo(tmp_path: Path) -> tuple[Path, Path]:
    """Create a bare origin remote and a synced local clone on `main`."""
    remote = tmp_path / "origin.git"
    local = tmp_path / "local"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(remote), str(local)], check=True, capture_output=True)
    _git(local, "config", "user.name", "Test User")
    _git(local, "config", "user.email", "test@example.com")
    (local / ".gitignore").write_text(".venv/\n.env\n__pycache__/\n.DS_Store\n", encoding="utf-8")
    (local / "old_pkg").mkdir()
    (local / "old_pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    _git(local, "add", ".gitignore", "old_pkg/mod.py")
    _git(local, "commit", "-m", "init")
    _git(local, "push", "-u", "origin", "main")
    return remote, local


def test_refuses_unsynced_or_feature_branch(tmp_path: Path) -> None:
    """Reconciliation must refuse to run on feature branches or dirty tracked files."""
    _, local = _init_synced_repo(tmp_path)
    _git(local, "checkout", "-b", "feat/work")
    res_branch = rt.reconcile_repo(local)
    assert res_branch["ok"] is False
    assert "Expected branch 'main'" in res_branch["error"]

    _git(local, "checkout", "main")
    (local / "old_pkg" / "mod.py").write_text("x = 2\n", encoding="utf-8")
    res_dirty = rt.reconcile_repo(local)
    assert res_dirty["ok"] is False
    assert "uncommitted" in res_dirty["error"]


def test_restructured_origin_removes_dead_dir_and_preserves_gitignored(tmp_path: Path) -> None:
    """After origin moves `old_pkg` -> `new_pkg`, dead `old_pkg` caches are removed while `.venv`/`.env` stay."""
    remote, local = _init_synced_repo(tmp_path)
    # Create local gitignored state + caches inside old_pkg before pull.
    (local / ".venv" / "bin").mkdir(parents=True)
    (local / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (local / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (local / "old_pkg" / "__pycache__").mkdir()
    (local / "old_pkg" / "__pycache__" / "mod.cpython-313.pyc").write_text("pyc", encoding="utf-8")
    (local / "old_pkg" / ".DS_Store").write_text("ds", encoding="utf-8")
    (local / "stray.txt").write_text("untracked", encoding="utf-8")

    # Simulate another contributor restructuring origin/main via a second clone.
    other = tmp_path / "other"
    subprocess.run(["git", "clone", str(remote), str(other)], check=True, capture_output=True)
    _git(other, "config", "user.name", "Other")
    _git(other, "config", "user.email", "other@example.com")
    (other / "new_pkg").mkdir()
    _git(other, "mv", "old_pkg/mod.py", "new_pkg/mod.py")
    _git(other, "commit", "-m", "restructure")
    _git(other, "push", "origin", "main")

    _git(local, "pull", "--ff-only", "origin", "main")
    # Git removed tracked old_pkg/mod.py, but old_pkg/ remains because of caches!
    assert (local / "old_pkg").exists()

    dry = rt.reconcile_repo(local, execute=False)
    assert dry["ok"] is True
    assert dry["executed"] is False
    planned_removals = dry["plan"]["remove_dead_dirs"] + dry["plan"]["remove_disposable_caches"]
    assert any(p == "old_pkg" or p.startswith("old_pkg/") for p in planned_removals)
    assert "stray.txt" in dry["plan"]["remove_untracked"]
    assert ".venv" in dry["plan"]["protected_ignored"]
    assert ".env" in dry["plan"]["protected_ignored"]
    assert (local / "old_pkg").exists()

    applied = rt.reconcile_repo(local, execute=True)
    assert applied["ok"] is True
    assert applied["executed"] is True
    assert not (local / "old_pkg").exists()
    assert not (local / "stray.txt").exists()
    assert (local / ".venv" / "bin" / "python").exists()
    assert (local / ".env").exists()
    assert (local / "new_pkg" / "mod.py").exists()


def test_protected_descendant_in_untracked_dir_is_preserved(tmp_path: Path) -> None:
    """An untracked dir containing a protected gitignored file (e.g. `scratch/.env`) must never be deleted."""
    _, local = _init_synced_repo(tmp_path)
    (local / "scratch").mkdir()
    (local / "scratch" / ".env").write_text("TOKEN=keep\n", encoding="utf-8")
    (local / "café-notes.txt").write_text("unicode\n", encoding="utf-8")

    res = rt.reconcile_repo(local, execute=True)
    assert res["ok"] is True
    assert "scratch" not in res["plan"]["remove_untracked"]
    assert "café-notes.txt" in res["plan"]["remove_untracked"]
    assert (local / "scratch" / ".env").exists()
    assert not (local / "café-notes.txt").exists()


def test_custom_policy_protects_untracked_dir(tmp_path: Path) -> None:
    """Custom policy `protected_paths` prevents removal of matching untracked directories."""
    _, local = _init_synced_repo(tmp_path)
    (local / "local_notes").mkdir()
    (local / "local_notes" / "todo.md").write_text("keep me", encoding="utf-8")
    policy_file = tmp_path / "policy.json"
    policy_file.write_text(
        json.dumps({"protected_paths": ["local_notes"], "disposable_caches": []}),
        encoding="utf-8",
    )
    res = rt.reconcile_repo(local, policy_path=policy_file, execute=True)
    assert res["ok"] is True
    assert "local_notes" in res["plan"]["protected_untracked"]
    assert (local / "local_notes" / "todo.md").exists()


def test_cli_text_format_and_exit_codes(tmp_path: Path, capsys: Any) -> None:
    """CLI returns 0 on synced repo with text output and 1 when sync check fails."""
    _, local = _init_synced_repo(tmp_path)
    rc_ok = rt.main(["--repo-path", str(local), "--format", "text"])
    out_ok = capsys.readouterr().out
    assert rc_ok == 0
    assert "[DRY-RUN]" in out_ok

    _git(local, "checkout", "-b", "other")
    rc_err = rt.main(["--repo-path", str(local), "--format", "text"])
    out_err = capsys.readouterr().out
    assert rc_err == 1
    assert "[SKIPPED]" in out_err
