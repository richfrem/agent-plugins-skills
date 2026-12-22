#!/usr/bin/env python3
"""
Purpose:
    Deterministic Step 0 repository scoping scanner for `building-ontologies`.
    Inspects a reference repository read-only (Git branch, short SHA, folder
    file counts, key manifests, and priority-ranked high-signal files) so the
    user scoping table is grounded before launching extraction workers.

Key Input Dependencies:
    - Python standard library only.
    - Optional git binary for branch/SHA discovery.

Usage:
    python3 discover_repo.py --repo-root <path/to/repo> [--max-files 40] [--json]

Index:
    SKIP_DIRS                          directories excluded from recursive file walk
    PRIORITY_KEYWORDS                  high-signal path/filename keywords for ranking
    METADATA_FILES                     authoritative root/project manifest filenames
    _git_info                          read current branch and short commit SHA
    _score_path                        rank a repo-relative path by signal priority
    discover_repo                      scan repo tree and return structured scope summary
    main                               CLI entry point
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SKIP_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".terraform", ".terragrunt-cache", "coverage", ".pytest_cache", "temp", "outputs", "search-index",
})
METADATA_FILES = frozenset({
    "README.md", "AGENTS.md", "CLAUDE.md", "package.json", "pyproject.toml",
    "Cargo.toml", "go.mod", "docker-compose.yml", "docker-compose.yaml",
    "apm.yml", "action.yml", "Chart.yaml", "Containerfile", "Dockerfile",
    "versions.tf", "main.tf", "main.bicep", "terragrunt.hcl",
})
PRIORITY_KEYWORDS = (
    "guardrail", "policy", "network", "bastion", "oidc", "auth", "rbac",
    "ingress", "gateway", "cosmos", "search", "redis", "openai", "foundry",
    "terraform", "terragrunt", "bicep", "workflow", "deploy", "architecture",
    "adr", "skill", "schema", "contract", "readme", "agents", "claude",
)


# Read current branch name and short HEAD SHA for `repo_root`.
def _git_info(repo_root: Path) -> tuple[str | None, str | None]:
    """Return `(branch, short_sha)` or `(None, None)` if not a Git checkout."""
    try:
        branch = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "--abbrev-ref", "HEAD"],
            text=True, stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
        sha = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            text=True, stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
        return branch, sha
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired):
        return None, None


# Score a repo-relative file path by high-signal domain keywords and extension.
def _score_path(rel: str) -> int:
    """Return integer priority score for `rel` (higher = more signal)."""
    low = rel.lower()
    score = sum(3 for kw in PRIORITY_KEYWORDS if kw in low)
    if Path(rel).name in METADATA_FILES:
        score += 5
    if low.endswith((".tf", ".bicep", ".hcl", ".md")):
        score += 2
    if ".github/workflows/" in low or "/.apm/skills/" in low:
        score += 3
    if any(skip in low for skip in (".lock", "test", "fixture", "asset", ".png", ".svg", ".jpg")):
        score -= 4
    return score


# Scan `repo_root` and return structured scoping summary.
def discover_repo(repo_root: Path, max_files: int = 40) -> dict[str, Any]:
    """Walk `repo_root` deterministically and rank high-signal files for Step 0."""
    root = repo_root.resolve()
    branch, sha = _git_info(root)
    folders: Counter[str] = Counter()
    found_meta: list[str] = []
    scored_files: list[tuple[int, str]] = []
    total = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".pytest"))
        for fname in sorted(filenames):
            full = Path(dirpath) / fname
            if full.is_symlink():
                continue
            rel = str(full.relative_to(root))
            total += 1
            top = rel.split("/", 1)[0] if "/" in rel else "."
            folders[top] += 1
            if fname in METADATA_FILES:
                found_meta.append(rel)
            scored_files.append((_score_path(rel), rel))

    scored_files.sort(key=lambda item: (-item[0], item[1]))
    return {
        "repo": root.name,
        "branch": branch,
        "revision": sha,
        "total_files": total,
        "folder_counts": dict(folders.most_common()),
        "metadata_files": sorted(found_meta),
        "ranked_files": [{"path": rel, "score": sc} for sc, rel in scored_files[:max_files]],
    }


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Run deterministic repository scoping scan."""
    parser = argparse.ArgumentParser(description="Deterministic Step 0 repository scoping scanner.")
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--max-files", type=int, default=40)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = discover_repo(args.repo_root, max_files=args.max_files)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
