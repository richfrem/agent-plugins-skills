#!/usr/bin/env python3
"""Reconcile a synced git working tree against origin/<branch> while preserving gitignored files.

Purpose: Removes stale/moved directories left after `git pull` restructures `origin/main` (dry-run default).
Key Input Dependencies: Target git repo (`--repo-path`), optional policy JSON (`assets/cleanup-policy.template.json`).
Usage: python3 reconcile_tree.py --repo-path /path/to/repo [--execute] [--format text|json]
Functions: run_git, load_policy, check_sync_state, get_origin_tree_paths, get_gitignored_paths,
    matches_any_pattern, _dir_only_has_disposable_caches, is_disposable_cache, classify_paths,
    _is_excluded_dir, _is_dead_dir, find_dead_directories, plan_cleanup, _remove_rel_path, execute_cleanup,
    reconcile_repo, format_text_report, build_parser, main
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent.parent / "assets" / "cleanup-policy.template.json"


def run_git(repo_path: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a git command inside `repo_path` and capture UTF-8 output."""
    return subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def load_policy(policy_path: Path | None) -> dict[str, Any]:
    """Load cleanup policy JSON, falling back to the skill template."""
    target = policy_path or DEFAULT_POLICY_PATH
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return {
        "require_synced_branch": bool(data.get("require_synced_branch", True)),
        "dry_run_default": bool(data.get("dry_run_default", True)),
        "protected_paths": [str(p).strip("/") for p in data.get("protected_paths", [])],
        "disposable_caches": [str(p).strip("/") for p in data.get("disposable_caches", [])],
    }


def check_sync_state(repo_path: Path, branch: str, remote: str) -> tuple[bool, str]:
    """Verify `repo_path` is on `branch`, matches `<remote>/<branch>`, and has no tracked diffs."""
    if not (repo_path / ".git").exists():
        return False, f"Not a git repository: {repo_path}"
    head_branch = run_git(repo_path, ["symbolic-ref", "--short", "HEAD"])
    if head_branch.returncode != 0 or head_branch.stdout.strip() != branch:
        current = head_branch.stdout.strip() or "DETACHED"
        return False, f"Expected branch '{branch}', found '{current}'."
    local_sha = run_git(repo_path, ["rev-parse", "HEAD"])
    remote_sha = run_git(repo_path, ["rev-parse", f"{remote}/{branch}"])
    if local_sha.returncode != 0 or remote_sha.returncode != 0:
        return False, f"Unable to resolve HEAD or {remote}/{branch}."
    if local_sha.stdout.strip() != remote_sha.stdout.strip():
        return False, f"HEAD ({local_sha.stdout.strip()[:8]}) is not synced with {remote}/{branch} ({remote_sha.stdout.strip()[:8]})."
    unstaged = run_git(repo_path, ["diff", "--quiet"])
    staged = run_git(repo_path, ["diff", "--cached", "--quiet"])
    if unstaged.returncode != 0 or staged.returncode != 0:
        return False, "Tracked files have uncommitted or staged changes."
    return True, "ok"


def get_origin_tree_paths(repo_path: Path, branch: str, remote: str) -> tuple[set[str], set[str]]:
    """Return `(origin_files, origin_dirs)` from `<remote>/<branch>` using NUL-delimited Git output."""
    res = run_git(repo_path, ["ls-tree", "-r", "-z", "--name-only", f"{remote}/{branch}"])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"Failed to list {remote}/{branch}")
    files: set[str] = set()
    dirs: set[str] = set()
    for raw in res.stdout.split("\0"):
        rel = raw.strip("/").replace("\\", "/")
        if not rel:
            continue
        files.add(rel)
        parts = Path(rel).parts
        for idx in range(1, len(parts)):
            dirs.add(Path(*parts[:idx]).as_posix())
    return files, dirs


def get_gitignored_paths(repo_path: Path) -> list[str]:
    """Return gitignored file/directory paths relative to `repo_path` using NUL-delimited output."""
    res = run_git(repo_path, ["ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "Failed to list gitignored paths")
    return [line.rstrip("/").replace("\\", "/") for line in res.stdout.split("\0") if line]


def matches_any_pattern(rel_path: str, patterns: list[str]) -> bool:
    """Return True if `rel_path` or any of its path segments matches `patterns`."""
    norm = rel_path.strip("/")
    parts = Path(norm).parts
    for pat in patterns:
        if fnmatch.fnmatch(norm, pat) or any(fnmatch.fnmatch(seg, pat) for seg in parts):
            return True
    return False


def _dir_only_has_disposable_caches(
    repo_path: Path,
    rel_dir: str,
    disposable_patterns: list[str],
) -> bool:
    """Return True if every file under `rel_dir` matches `disposable_patterns`."""
    target = repo_path / rel_dir
    if not target.is_dir():
        return False
    for root, _, files in os.walk(target):
        for fname in files:
            rel_file = (Path(root) / fname).relative_to(repo_path).as_posix()
            if not matches_any_pattern(rel_file, disposable_patterns):
                return False
    return True


def is_disposable_cache(
    repo_path: Path,
    rel_path: str,
    disposable_patterns: list[str],
    origin_dirs: set[str],
) -> bool:
    """Return True if `rel_path` is a disposable cache or dead dir containing only caches."""
    if matches_any_pattern(rel_path, disposable_patterns):
        parent = Path(rel_path).parent.as_posix()
        return parent != "." and parent not in origin_dirs
    if rel_path not in origin_dirs and (repo_path / rel_path).is_dir():
        return _dir_only_has_disposable_caches(repo_path, rel_path, disposable_patterns)
    return False


def classify_paths(
    repo_path: Path,
    origin_dirs: set[str],
    policy: dict[str, Any],
) -> dict[str, list[str]]:
    """Classify ignored and untracked paths into protected vs removable buckets."""
    protected_patterns: list[str] = policy["protected_paths"]
    disposable_patterns: list[str] = policy["disposable_caches"]

    ignored_raw = get_gitignored_paths(repo_path)
    protected_ignored: list[str] = []
    disposable_ignored: list[str] = []
    for rel in ignored_raw:
        if matches_any_pattern(rel, protected_patterns):
            protected_ignored.append(rel)
        elif is_disposable_cache(repo_path, rel, disposable_patterns, origin_dirs):
            disposable_ignored.append(rel)
        else:
            protected_ignored.append(rel)

    untracked_res = run_git(repo_path, ["ls-files", "-z", "--others", "--exclude-standard", "--directory"])
    if untracked_res.returncode != 0:
        raise RuntimeError(untracked_res.stderr.strip() or "Failed to list untracked paths")

    all_protected = set(protected_ignored)
    protected_untracked: list[str] = []
    removable_untracked: list[str] = []
    for raw in untracked_res.stdout.split("\0"):
        rel = raw.rstrip("/").replace("\\", "/")
        if not rel:
            continue
        has_protected_descendant = any(p == rel or p.startswith(f"{rel}/") for p in all_protected)
        has_nested_git = (repo_path / rel).is_dir() and (repo_path / rel / ".git").exists()
        if matches_any_pattern(rel, protected_patterns) or has_protected_descendant or has_nested_git:
            protected_untracked.append(rel)
        else:
            removable_untracked.append(rel)

    return {
        "protected_ignored": sorted(protected_ignored),
        "protected_untracked": sorted(protected_untracked),
        "disposable_ignored": sorted(disposable_ignored),
        "removable_untracked": sorted(removable_untracked),
    }


# Check whether a directory is protected, tracked by origin, or already scheduled.
def _is_excluded_dir(
    rel_root: str,
    origin_dirs: set[str],
    protected_set: set[str],
    removable_set: set[str],
) -> bool:
    """Return True if `rel_root` must not be evaluated as an empty dead directory."""
    if rel_root in (".", ".git") or rel_root.startswith(".git/"):
        return True
    if rel_root in origin_dirs or rel_root in protected_set or rel_root in removable_set:
        return True
    if any(rel_root.startswith(f"{p}/") for p in protected_set):
        return True
    return any(rel_root.startswith(f"{r}/") for r in removable_set)


# Check whether a walked directory has no surviving files or subdirectories.
def _is_dead_dir(
    rel_root: str,
    dirs: list[str],
    files: list[str],
    origin_dirs: set[str],
    protected_set: set[str],
    removable_set: set[str],
    dead_dirs: list[str],
) -> bool:
    """Return True if `rel_root` is absent from origin/protected and will be empty after cleanup."""
    if _is_excluded_dir(rel_root, origin_dirs, protected_set, removable_set):
        return False
    if any(f"{rel_root}/{f}" not in removable_set for f in files):
        return False
    return not any(
        f"{rel_root}/{d}" not in dead_dirs and f"{rel_root}/{d}" not in removable_set
        for d in dirs
    )


# Walk the repo bottom-up to locate empty or cache-only dead directories.
def find_dead_directories(
    repo_path: Path,
    origin_dirs: set[str],
    protected_paths: list[str],
    disposable_ignored: list[str],
    removable_untracked: list[str],
) -> list[str]:
    """Find directories absent from `origin_dirs` that will be empty after removing disposable/untracked items."""
    protected_set = set(protected_paths)
    removable_set = set(disposable_ignored) | set(removable_untracked)
    dead_dirs: list[str] = []

    for root, dirs, files in os.walk(repo_path, topdown=False):
        rel_root = Path(root).relative_to(repo_path).as_posix()
        if rel_root in (".", ".git"):
            dirs[:] = [d for d in dirs if d != ".git"]
        if _is_dead_dir(rel_root, dirs, files, origin_dirs, protected_set, removable_set, dead_dirs):
            dead_dirs.append(rel_root)
    return sorted(dead_dirs)


def plan_cleanup(
    repo_path: Path,
    branch: str,
    remote: str,
    policy: dict[str, Any],
) -> dict[str, Any]:
    """Compute a dry-run cleanup plan for `repo_path`."""
    _, origin_dirs = get_origin_tree_paths(repo_path, branch, remote)
    buckets = classify_paths(repo_path, origin_dirs, policy)
    dead_dirs = find_dead_directories(
        repo_path,
        origin_dirs,
        buckets["protected_ignored"] + buckets["protected_untracked"],
        buckets["disposable_ignored"],
        buckets["removable_untracked"],
    )
    return {
        "origin_dir_count": len(origin_dirs),
        "protected_ignored": buckets["protected_ignored"],
        "protected_untracked": buckets["protected_untracked"],
        "remove_untracked": buckets["removable_untracked"],
        "remove_disposable_caches": buckets["disposable_ignored"],
        "remove_dead_dirs": dead_dirs,
    }


def _remove_rel_path(repo_path: Path, rel: str) -> None:
    """Safely remove a relative file, symlink, or directory inside `repo_path` without following symlinks."""
    repo_root = repo_path.resolve()
    target = repo_path / rel
    if target.is_symlink():
        target.unlink()
        return
    resolved = target.resolve()
    if repo_root not in resolved.parents:
        raise ValueError(f"Refusing to delete path outside repo: {resolved}")
    if resolved.is_dir():
        shutil.rmtree(resolved)
    elif resolved.exists():
        resolved.unlink()


def execute_cleanup(repo_path: Path, plan: dict[str, Any]) -> list[str]:
    """Apply `plan` on disk and return the list of removed relative paths."""
    removed: list[str] = []
    for rel in plan["remove_untracked"] + plan["remove_disposable_caches"]:
        if (repo_path / rel).exists() or (repo_path / rel).is_symlink():
            _remove_rel_path(repo_path, rel)
            removed.append(rel)
    for rel in sorted(plan["remove_dead_dirs"], key=len, reverse=True):
        target = repo_path / rel
        if target.exists() and target.is_dir() and not any(target.iterdir()):
            target.rmdir()
            removed.append(rel)
    return removed


def reconcile_repo(
    repo_path: Path,
    branch: str = "main",
    remote: str = "origin",
    policy_path: Path | None = None,
    execute: bool = False,
) -> dict[str, Any]:
    """Validate sync state, plan cleanup, and optionally execute removals."""
    repo = repo_path.resolve()
    policy = load_policy(policy_path)
    if policy["require_synced_branch"]:
        ok, msg = check_sync_state(repo, branch, remote)
        if not ok:
            return {"ok": False, "repo": str(repo), "executed": False, "error": msg}

    plan = plan_cleanup(repo, branch, remote, policy)
    removed = execute_cleanup(repo, plan) if execute else []
    return {
        "ok": True,
        "repo": str(repo),
        "branch": branch,
        "remote": remote,
        "executed": execute,
        "plan": plan,
        "removed": removed,
    }


def format_text_report(result: dict[str, Any]) -> str:
    """Render a concise human-readable summary of `reconcile_repo` output."""
    if not result.get("ok"):
        return f"[SKIPPED] {result.get('repo')}: {result.get('error')}"
    plan = result["plan"]
    mode = "EXECUTED" if result["executed"] else "DRY-RUN"
    lines = [
        f"[{mode}] {result['repo']} ({result['remote']}/{result['branch']})",
        f"  Protected (gitignored): {len(plan['protected_ignored'])}",
        f"  Protected (policy):     {len(plan['protected_untracked'])}",
        f"  Remove untracked:       {len(plan['remove_untracked'])}",
        f"  Remove dead caches:     {len(plan['remove_disposable_caches'])}",
        f"  Remove dead dirs:       {len(plan['remove_dead_dirs'])}",
    ]
    for label, key in (
        ("Untracked", "remove_untracked"),
        ("Dead caches", "remove_disposable_caches"),
        ("Dead dirs", "remove_dead_dirs"),
    ):
        if plan[key]:
            lines.append(f"  {label}: {', '.join(plan[key])}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for `reconcile_tree.py`."""
    parser = argparse.ArgumentParser(description="Reconcile a synced git repo tree against origin/<branch>.")
    parser.add_argument("--repo-path", type=Path, required=True, help="Path to local git repository.")
    parser.add_argument("--branch", default="main", help="Expected synced branch (default: main).")
    parser.add_argument("--remote", default="origin", help="Remote name (default: origin).")
    parser.add_argument("--policy", type=Path, default=None, help="Optional cleanup policy JSON path.")
    parser.add_argument("--execute", action="store_true", help="Actually delete planned files/dirs (default: dry-run).")
    parser.add_argument("--format", choices=("json", "text"), default="json", help="Output format (default: json).")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns 0 on success or 1 when sync preconditions fail."""
    args = build_parser().parse_args(argv)
    result = reconcile_repo(
        repo_path=args.repo_path,
        branch=args.branch,
        remote=args.remote,
        policy_path=args.policy,
        execute=args.execute,
    )
    if args.format == "text":
        print(format_text_report(result))
    else:
        print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
