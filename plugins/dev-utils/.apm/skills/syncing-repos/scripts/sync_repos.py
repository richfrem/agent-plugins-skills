#!/usr/bin/env python3
"""Fast-forward every managed repo and update ~/.config/syncing-repos/sync-state.json.

Purpose: One pass over the manifest: `git pull --ff-only` every repo (dirty repos too: git itself refuses only when local edits would be overwritten, and the repo is reported), then refresh the sync state so
`sync_state.py pending` lists only the plugins whose content changed since their last install.
Key Input Dependencies: `~/.config/syncing-repos/repos-manifest.json`, local clones, `sync_state.py`.
Usage: python3 sync_repos.py [--repo NAME] [--install] [--dry-run] [--manifest PATH] [--state PATH]
Functions: sync_repo, main
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_pending as ip  # noqa: E402
import sync_state as ss  # noqa: E402


def g(path: str, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", path, *a], capture_output=True, text=True, timeout=120)


def sync_repo(entry: dict) -> tuple[str, str]:
    path, branch = entry["path"], entry.get("branch", "main")
    if entry.get("enabled") is False:
        return "disabled", ""
    if not os.path.isdir(path):
        return "MISSING PATH", path
    dirty = len(g(path, "status", "--porcelain").stdout.strip().splitlines())
    if g(path, "branch", "--show-current").stdout.strip() != branch:
        c = g(path, "checkout", branch)
        if c.returncode:
            return "SKIPPED checkout failed", c.stderr.strip()[:80]
    before = g(path, "rev-parse", "HEAD").stdout.strip()
    p = g(path, "pull", "--ff-only", "origin", branch)
    if p.returncode:
        why = ((p.stderr or p.stdout).strip().splitlines() or [""])[-1][:100]
        return ("REFUSED (local changes in the way)" if dirty else "FAILED pull"), f"{dirty} local change(s): {why}"
    after = g(path, "rev-parse", "HEAD").stdout.strip()
    note = f" [{dirty} uncommitted file(s) kept]" if dirty else ""
    return ("up to date", note) if before == after else ("UPDATED", f"{before[:7]}..{after[:7]}{note}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo")
    ap.add_argument("--install", action="store_true", help="then apm-install the plugins that need it")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--manifest", type=Path, default=ss.DEFAULT_MANIFEST)
    ap.add_argument("--state", type=Path, default=ss.DEFAULT_STATE)
    a = ap.parse_args(argv)
    m = ss.load_json(a.manifest, {"repos": []})
    repos = m["repos"] if isinstance(m, dict) else m
    for entry in repos:
        if a.repo and entry["name"] != a.repo:
            continue
        status, detail = sync_repo(entry)
        print(f"{entry['name']:45} {status:26} {detail}")
        if not status.startswith(("SKIPPED", "FAILED", "REFUSED", "MISSING", "disabled")):
            ss.refresh(a.manifest, a.state, entry["name"], record_sync=True)
    print()
    print(ss.format_status(ss.load_json(a.state, {"repos": {}}), pending_only=True))
    if a.install:
        return ip.install_pending(a.manifest, a.state, a.repo, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
