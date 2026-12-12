#!/usr/bin/env python3
"""Run `apm install` for every plugin that sync-state.json marks as needing install, then record the result.

Purpose: First run (empty state) installs everything in the manifest, global and local, which creates the
baseline. Later runs install only plugins whose folder changed since their recorded install. Each success
stores the installed commit and time; failures stay pending.
Key Input Dependencies: `apm` on PATH, `sync_state.py`, manifest `apm_scope` / `apm_targets`.
Usage: python3 install_pending.py [--repo NAME] [--dry-run] [--manifest PATH] [--state PATH]
Functions: targets_for, commands_for, install_pending, main
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_state as ss  # noqa: E402

DEFAULT_TARGETS = "claude,copilot,agy,codex"


def targets_for(entry: dict) -> str:
    return ",".join(entry.get("apm_targets") or DEFAULT_TARGETS.split(","))


def commands_for(entry: dict, state_repo: dict, pending: list[str]) -> list[tuple[list[str], str | None, list[str]]]:
    """Return [(argv, cwd, plugin names covered)]. Global installs per plugin; local installs once per repo."""
    path, t = entry["path"], targets_for(entry)
    if (entry.get("apm_scope") or "local") == "local":
        return [(["apm", "install", "--target", t, "--force"], path, pending)]
    cmds = []
    for name in pending:
        unit = state_repo["plugins"][name]
        rel = unit["path"]
        src = unit.get("source") or (path if rel == "." else str(Path(path) / rel))
        cmds.append((["apm", "install", "--global", src, "--target", t, "--force"], None, [name]))
    return cmds


def install_pending(manifest: Path, state_path: Path, only: str | None = None, dry_run: bool = False,
                    allow_first_run: bool = False) -> int:
    if not shutil.which("apm"):
        print("apm not on PATH; skipping APM installs")
        return 0
    state = ss.refresh(manifest, state_path, write=not dry_run)
    m = ss.load_json(manifest, {"repos": []})
    entries = {e["name"]: e for e in (m["repos"] if isinstance(m, dict) else m)}
    failures = 0
    for rname, r in sorted(state["repos"].items()):
        if only and rname != only:
            continue
        pending = [n for n, p in sorted(r.get("plugins", {}).items()) if p.get("needs_install")]
        if not pending:
            continue
        entry = entries[rname]
        if not entry.get("apm_scope"):
            print(f"[{rname}] SKIPPED: no apm_scope in the manifest ({len(pending)} plugin(s) pending). "
                  "Set apm_scope to global or local first; guessing would install in the wrong place.")
            continue
        never = [n for n in pending if not r["plugins"][n].get("installed_content_commit")]
        if never and not allow_first_run:
            print(f"[{rname}] SKIPPED: {len(never)} plugin(s) have no recorded install ({', '.join(never)}). "
                  "Installing them all is slow. Run `sync_state.py baseline REPO` if they are already installed, "
                  "`sync_state.py mark-installed REPO PLUGIN ...` for the up-to-date ones, "
                  "or pass --allow-first-run to install all of them.")
            continue
        for argv, cwd, names in commands_for(entries[rname], r, pending):
            print(f"[{rname}] {' '.join(names)}: {' '.join(argv)}" + (f"  (cwd {cwd})" if cwd else ""), flush=True)
            if dry_run:
                continue
            res = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
            if res.returncode == 0:
                ss.mark_installed(state, rname, names)
                ss.atomic_write(state_path, state)
                print("   installed", flush=True)
            else:
                failures += 1
                tail = (res.stderr or res.stdout).strip().splitlines()[-1:] or [""]
                print(f"   FAILED (stays pending): {tail[0][:160]}", flush=True)
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-first-run", action="store_true",
                    help="also install plugins that have no recorded install (slow: minutes per plugin)")
    ap.add_argument("--manifest", type=Path, default=ss.DEFAULT_MANIFEST)
    ap.add_argument("--state", type=Path, default=ss.DEFAULT_STATE)
    a = ap.parse_args(argv)
    return install_pending(a.manifest, a.state, a.repo, a.dry_run, a.allow_first_run)


if __name__ == "__main__":
    sys.exit(main())
