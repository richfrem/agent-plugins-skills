#!/usr/bin/env python3
"""Track per-repo and per-plugin sync/install state in ~/.config/syncing-repos/sync-state.json.

Purpose: Records, for every managed repo, its HEAD commit and when it last changed, and for every APM plugin
inside it, the last commit that touched the plugin folder, when that was, and the commit and time it was last
installed. `pending` then lists only the plugins whose content changed since their last install, so a sync
reinstalls the changed plugins instead of the whole repo.
Key Input Dependencies: `~/.config/syncing-repos/repos-manifest.json` (user config, never written here) and
the local git clones it points to, plus the installed skill folders (compared byte for byte with source). State file is generated and safe to delete (everything then reads as pending).
Usage: python3 sync_state.py refresh [--repo NAME] | status [--pending-only] [--format table|json] |
       pending | mark-installed REPO [PLUGIN ...] | baseline [REPO]
Functions: load_json, atomic_write, global_deps, global_units, discover_plugins, refresh_repo, refresh, pending_items, mark_installed,
           baseline, format_status, main
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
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


IGNORED_PARTS = {"__pycache__", ".pytest_cache", "node_modules", ".git", ".venv", "venv", "dist"}
OTHER_APM_DIRS = ("agents", "hooks", "instructions", "commands", "prompts", "rules", "chatmodes")


_LINK = re.compile(rb"\]\([^)\s]*\)")


def _norm(path: Path) -> bytes:
    """File bytes with CRLF folded and, for Markdown, link targets blanked (APM rewrites relative links on install)."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return _LINK.sub(b"](#)", data) if path.suffix.lower() in (".md", ".mdx") else data


def content_matches_installed(repo_path: str, rel: str, scope: str,
                              home: Path | None = None, skills_only: bool = False) -> bool | None:
    """Do the plugin's source skills match what is really installed? True/False, None if it cannot be told.

    Git history only says the folder changed; it cannot see installs done by hand between syncs. This compares every
    source file under `<plugin>/.apm/skills/*` with the installed skill (global: ~/.claude/skills; local: the repo's
    .claude/.github/.agents skills). Line endings and extra installed-only files (generated reports) are ignored;
    a missing or different source file means the plugin is out of date. skills_only compares the skills even when the
    plugin also has agents or hooks: enough to prove a plugin is stale, never enough to prove it is current.
    """
    base = Path(repo_path) / (rel if rel != "." else "") / ".apm" / "skills"
    if not base.is_dir():
        return None
    # Agents, hooks, instructions etc. deploy to harness-specific places we cannot compare: never auto-clear those.
    if not skills_only and any((base.parent / d).is_dir() and any(p.is_file() for p in (base.parent / d).rglob("*")) for d in OTHER_APM_DIRS):
        return None
    roots = [(home or Path.home()) / ".claude" / "skills"] if scope == "global" else \
        [Path(repo_path) / d / "skills" for d in (".claude", ".github", ".agents")]
    roots = [r for r in roots if r.is_dir()]
    if not roots:
        return None
    for skill in sorted(d for d in base.iterdir() if d.is_dir()):
        files = [f for f in skill.rglob("*")
                 if f.is_file() and not (IGNORED_PARTS & set(f.relative_to(skill).parts)) and f.suffix != ".pyc"]
        # A skill is current if ANY installed root holds an identical copy of every source file.
        if not any(all((r / skill.name / f.relative_to(skill)).is_file()
                       and _norm(r / skill.name / f.relative_to(skill)) == _norm(f) for f in files) for r in roots):
            return False
    return True


def github_slug(url: str) -> str:
    """'https://github.com/owner/repo(.git)' -> 'owner/repo' ('' if not GitHub)."""
    m = re.match(r"https?://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", url or "")
    return m.group(1) if m else ""


def remote_last_change(slug: str, rel: str, branch: str) -> tuple[str, str]:
    """(commit, iso date) of the newest commit on origin touching `rel`, via `gh api`; ('', '') if gh/network fails."""
    if not slug or not shutil.which("gh"):
        return "", ""
    path = "" if rel == "." else f"&path={rel}"
    r = subprocess.run(["gh", "api", f"repos/{slug}/commits?sha={branch}{path}&per_page=1",
                        "--jq", '.[0] | "\\(.sha) \\(.commit.committer.date)"'],
                       capture_output=True, text=True, timeout=30)
    out = r.stdout.strip() if r.returncode == 0 else ""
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
            deps.append(line.strip()[2:].strip().strip("\"'").replace("\\", "/"))
        elif in_apm and line.strip() and not line.startswith(" "):
            break
        elif in_apm and line.strip().endswith(":") and not line.strip().startswith("-"):
            break
    return deps


def global_units(entry: dict[str, Any], deps: list[str]) -> dict[str, tuple[str, str]]:
    """Units the user really installed globally for this repo: name -> (repo-relative folder, install source)."""
    root = entry["path"].replace("\\", "/").rstrip("/")
    slug = (entry.get("github_url") or "").removesuffix(".git").split("github.com/")[-1].lower()
    units: dict[str, tuple[str, str]] = {}
    for d in deps:
        if d.lower() == root.lower() or d.lower().startswith(root.lower() + "/"):
            rel = d[len(root):].lstrip("/") or "."
            units[rel.split("/")[-1] if rel != "." else ROOT_PLUGIN] = (rel, d)
        elif slug and d.lower().split("#")[0] == slug:
            units[ROOT_PLUGIN] = (".", d)
    return units


def refresh_repo(entry: dict[str, Any], old: dict[str, Any], record_sync: bool = False,
                 deps: list[str] | None = None, check_remote: bool = False) -> dict[str, Any] | None:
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
            if check_remote:
                rc, rd = remote_last_change(github_slug(entry.get("github_url", "")), rel, entry.get("branch", "main"))
                p.update(remote_last_changed_commit=rc, remote_last_changed_at=rd,
                         remote_ahead=bool(rc and rc != commit and rd > (date or "")))
            if p["needs_install"]:
                # Trust the files, not git history: an install done by hand leaves the plugin up to date.
                same = content_matches_installed(path, rel, entry.get("apm_scope") or "local")
                p["content_matches_installed"] = same
                p["content_checked_at"] = now_iso()
                if same:
                    p.update(installed_content_commit=commit, needs_install=False,
                             installed_at=p.get("installed_at") or now_iso(), verified_by="content")
            plugins[name] = p
    new["plugins"] = plugins
    return new


def refresh(manifest: Path = DEFAULT_MANIFEST, state_path: Path = DEFAULT_STATE, only: str | None = None,
            record_sync: bool = False, check_remote: bool = False, write: bool = True) -> dict[str, Any]:
    m = load_json(manifest, {"repos": []})
    repos = m["repos"] if isinstance(m, dict) else m
    state = load_json(state_path, {"version": 1, "repos": {}})
    state.setdefault("repos", {})
    deps = global_deps()
    for entry in repos:
        name = entry["name"]
        if entry.get("enabled") is False or (only and name != only):
            continue
        updated = refresh_repo(entry, state["repos"].get(name, {}), record_sync, deps, check_remote)
        if updated is not None:
            state["repos"][name] = updated
    state["generated_at"] = now_iso()
    if write:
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
    ap.add_argument("--remote", action="store_true",
                    help="also ask GitHub (gh api) for each plugin's newest origin commit before pulling")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    a = ap.parse_args(argv)
    if a.command == "refresh":
        state = refresh(a.manifest, a.state, a.repo, check_remote=a.remote)
    else:
        state = load_json(a.state, None) or refresh(a.manifest, a.state)
    if a.command == "mark-installed":
        if not a.names:
            ap.error("mark-installed needs REPO [PLUGIN ...]")
        if a.names[0] not in state["repos"]:
            ap.error(f"unknown repo '{a.names[0]}'; give REPO and PLUGIN as separate words")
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
