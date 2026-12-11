#!/usr/bin/env python3
"""Track per-repo and per-plugin sync/install state in ~/.config/syncing-repos/sync-state.json.

Purpose: Records, for every managed repo, its HEAD commit and when it last changed, and for every APM plugin
inside it, the last commit that touched the plugin folder, when that was, and the commit and time it was last
installed. `pending` then lists only the plugins whose content changed since their last install, so a sync
reinstalls the changed plugins instead of the whole repo.
Key Input Dependencies: `~/.config/syncing-repos/repos-manifest.json` (user config, never written here) and
the local git clones it points to. State file is generated and safe to delete (everything then reads as pending).
Usage: python3 sync_state.py refresh [--repo NAME] | status [--pending-only] [--format table|json] |
       pending | mark-installed REPO [PLUGIN ...] | baseline [REPO]
Functions: load_json, atomic_write, global_deps, global_units, discover_plugins, refresh_repo, refresh, pending_items, mark_installed,
           baseline, format_status, main
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "syncing-repos"
DEFAULT_MANIFEST = CONFIG_DIR / "repos-manifest.json"
DEFAULT_STATE = CONFIG_DIR / "sync-state.json"
GLOBAL_APM_YML = Path.home() / ".apm" / "apm.yml"
ROOT_PLUGIN = "(root)"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def atomic_write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def git(repo: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=60)
    return r.stdout.strip() if r.returncode == 0 else ""


def last_change(repo: str, rel: str) -> tuple[str, str]:
    """Return (commit, iso date) of the newest commit touching `rel` ('.' = whole repo)."""
    out = git(repo, "log", "-1", "--format=%H %cI", "--", rel)
    if not out:
        return "", ""
    commit, _, date = out.partition(" ")
    return commit, date


def discover_plugins(repo_path: str) -> dict[str, str]:
    """Map plugin name -> repo-relative folder. A repo with plugins/*/apm.yml is multi-plugin, else one root package."""
    root = Path(repo_path)
    found = {p.parent.name: f"plugins/{p.parent.name}" for p in sorted(root.glob("plugins/*/apm.yml"))}
    return found or {ROOT_PLUGIN: "."}


def global_deps(apm_yml: Path = GLOBAL_APM_YML) -> list[str]:
    """Dependency strings under `dependencies: apm:` in the global apm.yml (no YAML library needed)."""
    deps, in_apm = [], False
    try:
        lines = apm_yml.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return deps
    for line in lines:
        if line.strip() == "apm:":
            in_apm = True
        elif in_apm and line.strip().startswith("- "):
            deps.append(line.strip()[2:].strip())
        elif in_apm and line.strip() and not line.startswith(" "):
            break
        elif in_apm and line.strip().endswith(":") and not line.strip().startswith("-"):
            break
    return deps


def global_units(entry: dict[str, Any], deps: list[str]) -> dict[str, tuple[str, str]]:
    """Units the user really installed globally for this repo: name -> (repo-relative folder, install source)."""
    root = entry["path"].rstrip("/")
    slug = (entry.get("github_url") or "").removesuffix(".git").split("github.com/")[-1].lower()
    units: dict[str, tuple[str, str]] = {}
    for d in deps:
        if d == root or d.startswith(root + "/"):
            rel = d[len(root):].lstrip("/") or "."
            units[rel.split("/")[-1] if rel != "." else ROOT_PLUGIN] = (rel, d)
        elif slug and d.lower().split("#")[0] == slug:
            units[ROOT_PLUGIN] = (".", d)
    return units


def refresh_repo(entry: dict[str, Any], old: dict[str, Any], record_sync: bool = False,
                 deps: list[str] | None = None) -> dict[str, Any] | None:
    path = entry["path"]
    if not os.path.isdir(os.path.join(path, ".git")) and not git(path, "rev-parse", "--git-dir"):
        return None
    head, head_date = last_change(path, ".")
    new = dict(old)
    new.update(path=path, branch=entry.get("branch", "main"), apm_install=bool(entry.get("apm_install")),
               scope=entry.get("apm_scope", "local") if entry.get("apm_install") else None,
               head_commit=head, head_commit_at=head_date)
    if old.get("head_commit") and old["head_commit"] != head:
        new["previous_commit"] = old["head_commit"]
        new["last_updated_at"] = now_iso()
    new.setdefault("last_updated_at", head_date)
    if record_sync:
        new["last_synced_at"] = now_iso()
    plugins: dict[str, Any] = {}
    if entry.get("apm_install"):
        units = global_units(entry, deps or []) if entry.get("apm_scope") == "global" else {}
        if not units:
            units = {n: (r, "") for n, r in discover_plugins(path).items()}
        for name, (rel, source) in units.items():
            p = dict(old.get("plugins", {}).get(name, {}))
            commit, date = last_change(path, rel)
            p.update(path=rel, source=source, last_changed_commit=commit, last_changed_at=date)
            p["needs_install"] = p.get("installed_content_commit") != commit
            plugins[name] = p
    new["plugins"] = plugins
    return new


def refresh(manifest: Path = DEFAULT_MANIFEST, state_path: Path = DEFAULT_STATE, only: str | None = None,
            record_sync: bool = False) -> dict[str, Any]:
    m = load_json(manifest, {"repos": []})
    repos = m["repos"] if isinstance(m, dict) else m
    state = load_json(state_path, {"version": 1, "repos": {}})
    state.setdefault("repos", {})
    deps = global_deps()
    for entry in repos:
        name = entry["name"]
        if entry.get("enabled") is False or (only and name != only):
            continue
        updated = refresh_repo(entry, state["repos"].get(name, {}), record_sync, deps)
        if updated is not None:
            state["repos"][name] = updated
    state["generated_at"] = now_iso()
    atomic_write(state_path, state)
    return state


def pending_items(state: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    out = []
    for rname, r in sorted(state.get("repos", {}).items()):
        for pname, p in sorted(r.get("plugins", {}).items()):
            if p.get("needs_install"):
                out.append((rname, pname, p["path"], r.get("scope") or "local"))
    return out


def mark_installed(state: dict[str, Any], repo: str, plugins: list[str] | None = None) -> int:
    r = state["repos"][repo]
    n = 0
    for pname, p in r.get("plugins", {}).items():
        if plugins and pname not in plugins:
            continue
        p.update(installed_content_commit=p["last_changed_commit"], installed_at=now_iso(), needs_install=False)
        n += 1
    return n


def baseline(state: dict[str, Any], repo: str | None = None) -> int:
    return sum(mark_installed(state, name) for name in state["repos"] if not repo or name == repo)


def format_status(state: dict[str, Any], pending_only: bool = False) -> str:
    rows = ["| Repo | Plugin | Scope | Plugin last changed | Last installed | Install? |", "|---|---|---|---|---|---|"]
    for rname, r in sorted(state.get("repos", {}).items()):
        for pname, p in sorted(r.get("plugins", {}).items()):
            if pending_only and not p.get("needs_install"):
                continue
            rows.append(f"| {rname} | {pname} | {r.get('scope')} | {p.get('last_changed_at','')[:10]} | "
                        f"{(p.get('installed_at') or 'never')[:10]} | {'YES' if p.get('needs_install') else 'no'} |")
    repos = state.get("repos", {})
    head = [f"Repos tracked: {len(repos)}; with plugins: {sum(1 for r in repos.values() if r.get('plugins'))}; "
            f"plugins pending install: {len(pending_items(state))}", ""]
    return "\n".join(head + rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["refresh", "status", "pending", "mark-installed", "baseline"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--repo")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE)
    ap.add_argument("--pending-only", action="store_true")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    a = ap.parse_args(argv)
    if a.command == "refresh":
        state = refresh(a.manifest, a.state, a.repo)
    else:
        state = load_json(a.state, None) or refresh(a.manifest, a.state)
    if a.command == "mark-installed":
        if not a.names:
            ap.error("mark-installed needs REPO [PLUGIN ...]")
        print(f"marked {mark_installed(state, a.names[0], a.names[1:])} plugin(s) installed")
        atomic_write(a.state, state)
    elif a.command == "baseline":
        print(f"baselined {baseline(state, a.repo or (a.names[0] if a.names else None))} plugin(s) as installed")
        atomic_write(a.state, state)
    elif a.command == "pending":
        for item in pending_items(state):
            print("\t".join(item))
    elif a.format == "json":
        print(json.dumps(state, indent=2, sort_keys=True))
    else:
        print(format_status(state, a.pending_only))
    return 0


if __name__ == "__main__":
    sys.exit(main())
