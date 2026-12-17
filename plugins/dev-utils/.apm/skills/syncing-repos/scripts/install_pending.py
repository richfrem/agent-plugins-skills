#!/usr/bin/env python3
"""Install every plugin that sync-state.json marks as needing it, check the result, then record it.

Purpose: Installs only plugins whose folder changed since their recorded install. Global plugins with the same
targets go into ONE `apm install`, because APM repeats its slow end-of-run processing on every run. After an install
the deployed skills are compared with the source; a plugin whose installed skills are still old stays pending.
`--clean` rebuilds the global APM state from ~/.apm/apm.yml and then deletes the files APM's previous lockfile says it
deployed and the new one does not (renamed or removed skills). Files APM never recorded, or that were edited since,
are kept. The old state is put back if the install fails and deleted if it succeeds.
Key Input Dependencies: `apm` on PATH, `sync_state.py`, manifest `apm_scope` / `apm_targets`, ~/.apm/.
Usage: python3 install_pending.py [--repo NAME] [--clean] [--dry-run] [--manifest PATH] [--state PATH]
Functions: targets_for, commands_for, owned_files, remove_stale, record, clean_install, install_pending, main
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync_state as ss  # noqa: E402

DEFAULT_TARGETS = "claude,copilot,agy,codex"
STATE_PARTS = ("apm.lock.yaml", "apm_modules")
# Only files in these folders may be deleted; shared config such as settings.json never qualifies.
ASSET_DIRS = {"skills", "agents", "commands", "rules", "instructions", "prompts", "workflows"}


def targets_for(entry: dict) -> str:
    return ",".join(entry.get("apm_targets") or DEFAULT_TARGETS.split(","))


def commands_for(jobs: list[tuple[dict, dict, list[str]]]) -> list[tuple[list[str], str | None, list[tuple[str, str]]]]:
    """Return [(argv, cwd, [(repo, plugin) covered])]: one global command per target set, one local command per repo."""
    cmds, groups = [], {}
    for entry, state_repo, pending in jobs:
        path, t = entry["path"], targets_for(entry)
        if entry["apm_scope"] == "local":
            cmds.append((["apm", "install", "--target", t, "--force"], path, [(entry["name"], n) for n in pending]))
            continue
        sources, covered = groups.setdefault(t, ([], []))
        for name in pending:
            unit = state_repo["plugins"][name]
            rel = unit["path"]
            sources.append(unit.get("source") or (path if rel == "." else str(Path(path) / rel)))
            covered.append((entry["name"], name))
    for t, (sources, covered) in groups.items():
        cmds.append((["apm", "install", "--global", *sources, "--target", t, "--force"], None, covered))
    return cmds


def owned_files(lock: Path) -> dict[str, str]:
    """Home-relative path -> sha256 of every user-scope file the lockfile's `deployments` list records."""
    owned: dict[str, str] = {}
    item: dict[str, str] = {}
    active = False

    def flush() -> None:
        digest = item.get("content_hash", "")
        if item.get("value") and item.get("scope") == "user" and digest.startswith("sha256:"):
            owned[item["value"].strip("\"'")] = digest[7:]

    if lock.is_file():
        for line in lock.read_text(encoding="utf-8").splitlines():
            if re.match(r"[A-Za-z_]", line):
                active = line.startswith("deployments:")
            elif active:
                if line.startswith("- "):
                    flush()
                    item = {}
                m = re.match(r"[- ] (value|scope|content_hash): (.+)$", line)
                if m:
                    item[m.group(1)] = m.group(2).strip()
        flush()
    return owned


def remove_stale(old: dict[str, str], new: dict[str, str], home: Path) -> tuple[int, list[str]]:
    """Delete unmodified files in `old` but not `new`; return (number deleted, paths kept because they differ)."""
    removed, kept = 0, []
    for rel in sorted(set(old) - set(new)):
        parts = Path(rel).parts
        f = home / rel
        if Path(rel).is_absolute() or ".." in parts or not ASSET_DIRS & set(parts[:-1]):
            continue
        parents = [home.joinpath(*parts[:i]) for i in range(len(parts) - 1, 1, -1)]
        # Through a linked folder this would delete the live copy the link points to.
        if f.is_symlink() or any(p.is_symlink() for p in parents) or not f.is_file():
            continue
        if hashlib.sha256(f.read_bytes()).hexdigest() != old[rel]:
            kept.append(rel)
            continue
        f.unlink()
        removed += 1
        for p in parents:
            if p.name in ASSET_DIRS or any(p.iterdir()):
                break
            p.rmdir()
    return removed, kept


def record(state: dict, entries: dict, covered: list[tuple[str, str]], home: Path | None = None) -> int:
    """Mark installed plugins as installed, except those whose deployed skills are still old; return how many are."""
    stale = 0
    for rname, name in covered:
        unit = state["repos"][rname]["plugins"][name]
        entry = entries[rname]
        # A remote source (owner/repo#ref) need not match the local clone, so only local sources are compared.
        is_local = not unit.get("source") or unit["source"].startswith(entry["path"].replace("\\", "/").rstrip("/"))
        same = ss.content_matches_installed(entry["path"], unit["path"], entry["apm_scope"], home, skills_only=True) \
            if is_local else None
        if same is False:
            stale += 1
            unit.update(needs_install=True, installed_content_commit="outdated", content_matches_installed=False)
            print(f"   OLD VERSION STILL INSTALLED: {rname}/{name} (stays pending; try --clean)", flush=True)
        else:
            ss.mark_installed(state, rname, [name])
            print(f"   installed {rname}/{name}", flush=True)
    return stale


def clean_install(state: dict, entries: dict, state_path: Path, dry_run: bool = False, home: Path | None = None) -> int:
    """Rebuild the global APM state from ~/.apm/apm.yml, then remove files APM deployed before but no longer does."""
    home = home or Path.home()
    apm = home / ".apm"
    if not (apm / "apm.yml").is_file():
        print(f"No global manifest at {apm / 'apm.yml'}; nothing to rebuild.")
        return 1
    aside = apm / "clean-install-old-state"
    if aside.exists():
        print(f"{aside} is left from an interrupted clean install. Move its contents back to {apm}, then retry.")
        return 1
    targets = []
    for e in entries.values():
        if e.get("enabled") is not False and e.get("apm_install") and e.get("apm_scope") == "global":
            targets += [t for t in targets_for(e).split(",") if t not in targets]
    argv = ["apm", "install", "--global", "--target", ",".join(targets) or DEFAULT_TARGETS, "--force"]
    print(f"clean: rebuild every package in {apm / 'apm.yml'}: {' '.join(argv)}", flush=True)
    if dry_run:
        return 0
    old = owned_files(apm / "apm.lock.yaml")
    aside.mkdir()
    ok = False
    try:
        for part in STATE_PARTS:
            if (apm / part).exists():
                (apm / part).rename(aside / part)
        res = subprocess.run(argv, capture_output=True, text=True)
        new = owned_files(apm / "apm.lock.yaml")
        # An empty new lockfile would make every old file look stale.
        ok = res.returncode == 0 and bool(new)
    finally:
        if not ok:
            for part in STATE_PARTS:
                if (aside / part).exists():
                    if (apm / part).is_dir():
                        shutil.rmtree(apm / part)
                    (aside / part).replace(apm / part)
            aside.rmdir()
    if not ok:
        tail = (res.stderr or res.stdout).strip().splitlines()[-1:] or [""]
        print(f"   FAILED (previous APM state put back, nothing removed): {tail[0][:160]}", flush=True)
        return 1
    removed, kept = remove_stale(old, new, home)
    shutil.rmtree(aside)
    print(f"   removed {removed} old file(s) APM no longer installs", flush=True)
    for rel in kept:
        print(f"   KEPT (changed since APM installed it): ~/{rel}", flush=True)
    covered = [(r, n) for r, repo in sorted(state["repos"].items()) for n in sorted(repo.get("plugins", {}))
               if (entries.get(r) or {}).get("apm_scope") == "global"]
    stale = record(state, entries, covered, home)
    ss.atomic_write(state_path, state)
    return 1 if stale else 0


def install_pending(manifest: Path, state_path: Path, only: str | None = None, dry_run: bool = False,
                    allow_first_run: bool = False, clean: bool = False) -> int:
    """Install what is pending (or, with clean, every global package); return 1 if anything failed or is still old."""
    if not shutil.which("apm"):
        print("apm not on PATH; skipping APM installs")
        return 0
    state = ss.refresh(manifest, state_path, write=not dry_run)
    m = ss.load_json(manifest, {"repos": []})
    entries = {e["name"]: e for e in (m["repos"] if isinstance(m, dict) else m)}
    if clean:
        return clean_install(state, entries, state_path, dry_run)
    failures = 0
    jobs = []
    for rname, r in sorted(state["repos"].items()):
        if only and rname != only:
            continue
        pending = [n for n, p in sorted(r.get("plugins", {}).items()) if p.get("needs_install")]
        if not pending or rname not in entries:
            continue
        entry = entries[rname]
        if not entry.get("apm_scope"):
            print(f"[{rname}] SKIPPED: no apm_scope in the manifest ({len(pending)} plugin(s) pending). "
                  "Set apm_scope to global or local first; guessing would install in the wrong place.")
            continue
        never = [n for n in pending if not r["plugins"][n].get("installed_content_commit")]
        if never and not allow_first_run:
            print(f"[{rname}] SKIPPED: {len(never)} plugin(s) have no recorded install ({', '.join(never)}). "
                  "Run `sync_state.py baseline REPO` if they are already installed, "
                  "`sync_state.py mark-installed REPO PLUGIN ...` for the up-to-date ones, "
                  "or pass --allow-first-run to install all of them.")
            continue
        jobs.append((entry, r, pending))
    for argv, cwd, covered in commands_for(jobs):
        print(f"{', '.join('/'.join(c) for c in covered)}: {' '.join(argv)}" + (f"  (cwd {cwd})" if cwd else ""), flush=True)
        if dry_run:
            continue
        res = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
        if res.returncode == 0:
            failures += record(state, entries, covered)
            ss.atomic_write(state_path, state)
        else:
            failures += 1
            tail = (res.stderr or res.stdout).strip().splitlines()[-1:] or [""]
            print(f"   FAILED (all of these stay pending): {tail[0][:160]}", flush=True)
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-first-run", action="store_true",
                    help="also install plugins that have no recorded install")
    ap.add_argument("--clean", action="store_true",
                    help="rebuild every global package and remove old files APM deployed")
    ap.add_argument("--manifest", type=Path, default=ss.DEFAULT_MANIFEST)
    ap.add_argument("--state", type=Path, default=ss.DEFAULT_STATE)
    a = ap.parse_args(argv)
    if a.clean and a.repo:
        ap.error("--clean rebuilds every global package; it cannot be limited with --repo")
    return install_pending(a.manifest, a.state, a.repo, a.dry_run, a.allow_first_run, a.clean)


if __name__ == "__main__":
    sys.exit(main())
