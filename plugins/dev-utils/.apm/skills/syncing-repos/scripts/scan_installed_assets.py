#!/usr/bin/env python3
"""Cross-platform scanner & advisor for global and project-local AI harness assets.

Purpose: Read-only inventory & advisor for skills, agents, workflows, commands, and hooks across Windows/macOS.
Key Input Dependencies: `~/.config/syncing-repos/repos-manifest.json`, local project dirs, global home harness dirs.
Usage: python3 scan_installed_assets.py [--projects-root ~/Projects] [--manifest ...] [--format text|json]
Functions: load_manifest, _git_tracked_set, _classify_asset_kind, scan_harness_dir,
    _collect_repos_under, discover_project_roots, scan_global_harnesses,
    scan_project_harnesses, collect_manifest_global_skills, _collect_global_findings,
    _evaluate_project_finding, _count_project_tracking, _collect_project_findings,
    _parse_apm_yml_deps, _collect_apm_yml_findings, build_advisor_findings,
    scan_all, format_text_report, build_parser, main
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_MANIFEST_PATH = Path.home() / ".config" / "syncing-repos" / "repos-manifest.json"
HARNESS_SUBDIRS = (".agents", ".claude", ".github", ".codex", ".copilot", ".gemini", ".apm")
GLOBAL_HARNESS_RELPATHS = (
    ".agents",
    ".claude",
    ".codex",
    ".copilot",
    ".gemini/antigravity-cli",
    ".gemini",
)
SKIP_WALK_PARTS = {".git", "node_modules", "apm_modules", "cache", "projects", "sessions", "transcripts"}
SYSTEM_MARKERS = (".system",)
DEFAULT_PROJECT_CANDIDATES = ("Projects", "projects", "repos", "source/repos", "Documents/GitHub")


def load_manifest(manifest_path: Path | None) -> dict[str, Any]:
    """Load repos-manifest.json if present, returning an empty structure otherwise."""
    target = (manifest_path or DEFAULT_MANIFEST_PATH).expanduser()
    if not target.exists():
        return {"repos": [], "manifest_found": False, "manifest_path": str(target)}
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return {
        "repos": data.get("repos", []),
        "manifest_found": True,
        "manifest_path": str(target),
    }


def _git_tracked_set(repo_path: Path) -> set[str] | None:
    """Return normalized POSIX paths of git-tracked files, or None if not a git repo / git failed."""
    if not (repo_path / ".git").exists():
        return set()
    res = subprocess.run(
        ["git", "-C", str(repo_path), "ls-files", "-z"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if res.returncode != 0:
        return None
    return {line.replace("\\", "/") for line in res.stdout.split("\0") if line}


ASSET_DIR_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("agents", "agents", (".md",)),
    ("workflows", "workflows", (".md", ".yml", ".yaml")),
    ("commands", "commands", (".md",)),
    ("prompts", "prompts", (".md",)),
    ("instructions", "instructions", (".md",)),
)


# Map a harness-relative file path to its asset category using table-driven rules.
def _classify_asset_kind(rel_posix: str) -> str | None:
    """Map a relative path inside a harness directory to its asset category."""
    parts = Path(rel_posix).parts
    name = parts[-1] if parts else ""
    if name == "SKILL.md" and len(parts) >= 2:
        return "skills"
    if "hooks" in parts or name == "settings.json":
        return "hooks"
    for dir_name, category, exts in ASSET_DIR_RULES:
        if dir_name in parts and name.endswith(exts):
            return category
    return None


def scan_harness_dir(
    base_root: Path,
    harness_dir: Path,
    tracked: set[str] | None,
    extra_skip: set[str] | None = None,
) -> dict[str, Any]:
    """Scan one harness directory for skills, agents, workflows, commands, hooks, and tracking status."""
    assets: dict[str, list[dict[str, Any]]] = {
        "skills": [],
        "agents": [],
        "workflows": [],
        "commands": [],
        "prompts": [],
        "instructions": [],
        "hooks": [],
    }
    if not harness_dir.exists() or not harness_dir.is_dir():
        return assets

    skip_parts = SKIP_WALK_PARTS | (extra_skip or set())
    for path in harness_dir.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(harness_dir).parts
        if any(seg in skip_parts for seg in rel_parts):
            continue
        rel_to_harness = path.relative_to(harness_dir).as_posix()
        rel_to_base = path.relative_to(base_root).as_posix()
        kind = _classify_asset_kind(rel_to_harness)
        if kind is None:
            continue
        entry_name = path.parent.name if kind == "skills" else path.name
        is_system = any(seg in SYSTEM_MARKERS for seg in path.parts)
        assets[kind].append({
            "name": entry_name,
            "path": rel_to_base,
            "tracked": None if tracked is None else (rel_to_base in tracked),
            "system": is_system,
        })
    return assets


def _collect_repos_under(base: Path, max_depth: int, roots: dict[str, Path]) -> None:
    """Recursively collect git/harness project roots up to `max_depth` under `base`."""
    if max_depth <= 0 or not base.is_dir():
        return
    for child in base.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        if (child / ".git").exists() or any((child / h).exists() for h in HARNESS_SUBDIRS):
            roots[str(child)] = child
        elif max_depth > 1:
            _collect_repos_under(child, max_depth - 1, roots)


def discover_project_roots(projects_root: Path | None, manifest_repos: list[dict[str, Any]], max_depth: int) -> list[Path]:
    """Collect unique existing project directories from `manifest_repos` and `projects_root` (or OS defaults)."""
    roots: dict[str, Path] = {}
    for repo in manifest_repos:
        raw = repo.get("path", "")
        if raw:
            p = Path(raw).expanduser()
            if p.exists() and p.is_dir():
                roots[str(p.resolve())] = p.resolve()

    search_roots: list[Path] = []
    if projects_root and projects_root.exists() and projects_root.is_dir():
        search_roots.append(projects_root.resolve())
    elif projects_root is None:
        home = Path.home()
        search_roots.extend((home / rel).resolve() for rel in DEFAULT_PROJECT_CANDIDATES if (home / rel).is_dir())

    for base in search_roots:
        _collect_repos_under(base, max_depth, roots)
    return sorted(roots.values(), key=lambda p: p.as_posix().lower())


def scan_global_harnesses(home_dir: Path | None = None) -> dict[str, Any]:
    """Scan global harness folders under `home_dir` (defaults to `Path.home()`)."""
    home = (home_dir or Path.home()).resolve()
    locations: dict[str, Any] = {}
    for rel in GLOBAL_HARNESS_RELPATHS:
        target = home / rel
        if not target.exists():
            continue
        extra_skip = {"antigravity-cli"} if rel == ".gemini" else None
        locations[rel] = scan_harness_dir(home, target, tracked=set(), extra_skip=extra_skip)
    return {"home": str(home), "locations": locations}


def scan_project_harnesses(project_roots: list[Path], manifest_repos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scan each project root for local harness assets and attach manifest metadata."""
    by_path = {
        str(Path(r["path"]).expanduser().resolve()): r
        for r in manifest_repos
        if r.get("path") and Path(r["path"]).expanduser().exists()
    }
    results: list[dict[str, Any]] = []
    for root in project_roots:
        tracked = _git_tracked_set(root)
        harnesses: dict[str, Any] = {}
        for sub in HARNESS_SUBDIRS:
            sub_path = root / sub
            if sub_path.exists():
                scanned = scan_harness_dir(root, sub_path, tracked)
                if any(scanned.values()):
                    harnesses[sub] = scanned
        has_apm_modules = (root / "apm_modules").exists()
        if not harnesses and not has_apm_modules:
            continue
        manifest_entry = by_path.get(str(root))
        results.append({
            "name": root.name,
            "path": str(root),
            "in_manifest": manifest_entry is not None,
            "apm_install": bool(manifest_entry.get("apm_install")) if manifest_entry else False,
            "apm_scope": manifest_entry.get("apm_scope", "global") if (manifest_entry and manifest_entry.get("apm_install")) else "none",
            "has_apm_modules": has_apm_modules,
            "harnesses": harnesses,
        })
    return results


def collect_manifest_global_skills(manifest_repos: list[dict[str, Any]]) -> set[str]:
    """Return skill folder names sourced from `apm_install: true` global manifest repos."""
    names: set[str] = set()
    for repo in manifest_repos:
        if not (repo.get("apm_install") and repo.get("enabled", True)):
            continue
        if repo.get("apm_scope", "global") != "global":
            continue
        root = Path(repo["path"]).expanduser()
        if not root.exists():
            continue
        for pat in ("plugins/*/.apm/skills/*/SKILL.md", ".apm/skills/*/SKILL.md", "skills/*/SKILL.md", ".claude/skills/*/SKILL.md"):
            for sm in root.glob(pat):
                names.add(sm.parent.name)
        if (root / "SKILL.md").exists():
            names.add(root.name)
    return names


def _collect_global_findings(
    global_scan: dict[str, Any],
    expected_global_skills: set[str],
) -> list[dict[str, str]]:
    """Build advisor findings for global harness skill directories."""
    findings: list[dict[str, str]] = []
    seen: set[str] = set()
    for loc, categories in global_scan["locations"].items():
        for skill in categories.get("skills", []):
            if skill["system"]:
                continue
            name = skill["name"]
            key = f"{loc}:{name}"
            if key in seen:
                continue
            seen.add(key)
            if ".backup-" in name:
                findings.append({
                    "severity": "warn",
                    "scope": "global",
                    "target": key,
                    "message": "Backup skill directory left behind; safe to remove after verifying active install.",
                })
            elif expected_global_skills and name not in expected_global_skills:
                findings.append({
                    "severity": "info",
                    "scope": "global",
                    "target": key,
                    "message": "Global skill not backed by any global apm_install repo in repos-manifest.json.",
                })
    return findings


# Count untracked and unknown-tracking assets in a scanned project.
def _count_project_tracking(proj: dict[str, Any]) -> tuple[int, int]:
    """Return `(untracked_count, unknown_count)` across all harness categories in `proj`."""
    untracked = 0
    unknown = 0
    for cat in proj["harnesses"].values():
        for lst in cat.values():
            for item in lst:
                if item["tracked"] is False:
                    untracked += 1
                elif item["tracked"] is None:
                    unknown += 1
    return untracked, unknown


# Evaluate a single scanned project and return an advisor finding if actionable.
def _evaluate_project_finding(proj: dict[str, Any]) -> dict[str, str] | None:
    """Return an advisor finding dict for `proj`, or None if clean."""
    untracked_count, unknown_count = _count_project_tracking(proj)
    if unknown_count > 0:
        return {
            "severity": "warn",
            "scope": "local",
            "target": proj["path"],
            "message": f"git ls-files failed; tracking status unknown for {unknown_count} harness asset(s).",
        }
    if not proj["in_manifest"] and (untracked_count > 0 or proj["has_apm_modules"]):
        return {
            "severity": "info",
            "scope": "local",
            "target": proj["path"],
            "message": f"Unregistered project has {untracked_count} untracked harness asset(s); add to manifest or prune.",
        }
    if proj["apm_scope"] != "local" and untracked_count > 0:
        return {
            "severity": "warn",
            "scope": "local",
            "target": proj["path"],
            "message": f"Repo has apm_scope={proj['apm_scope']} but contains {untracked_count} untracked local harness asset(s) that may shadow global installs.",
        }
    if proj["apm_install"] and proj["apm_scope"] != "local" and proj["has_apm_modules"]:
        return {
            "severity": "info",
            "scope": "local",
            "target": proj["path"],
            "message": "Repo has apm_scope=global but also has a local apm_modules/ directory.",
        }
    return None


# Collect advisor findings across all scanned local project directories.
def _collect_project_findings(project_scans: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Build advisor findings for project-local harness directories."""
    findings: list[dict[str, str]] = []
    for proj in project_scans:
        finding = _evaluate_project_finding(proj)
        if finding is not None:
            findings.append(finding)
    return findings


# Parse `dependencies.apm` entries from `~/.apm/apm.yml` without external YAML deps.
def _parse_apm_yml_deps(apm_yml: Path) -> list[str]:
    """Return raw dependency strings listed under `dependencies.apm` in `apm_yml`."""
    if not apm_yml.exists():
        return []
    deps: list[str] = []
    in_apm = False
    for raw in apm_yml.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if stripped == "apm:":
            in_apm = True
            continue
        if in_apm and stripped.startswith("- "):
            deps.append(stripped[2:].strip().strip("'\""))
        elif in_apm and stripped and not stripped.startswith("#"):
            in_apm = False
    return deps


# Check `~/.apm/apm.yml` for missing paths, duplicate repo refs, and non-manifest entries.
def _collect_apm_yml_findings(home_dir: Path, manifest_repos: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Audit `~/.apm/apm.yml` entries against disk existence and `repos-manifest.json`."""
    deps = _parse_apm_yml_deps(home_dir / ".apm" / "apm.yml")
    if not deps:
        return []
    manifest_paths = {str(Path(r["path"]).expanduser().resolve()).lower(): r for r in manifest_repos if r.get("path")}
    local_repo_names = {Path(d).name.lower() for d in deps if d.startswith("/") or ":\\" in d}
    seen_lower: set[str] = set()
    findings: list[dict[str, str]] = []
    for dep in deps:
        norm = dep.lower()
        if norm in seen_lower:
            findings.append({"severity": "warn", "scope": "global", "target": f"apm.yml:{dep}", "message": "Duplicate entry in ~/.apm/apm.yml; run `apm uninstall --global`."})
            continue
        seen_lower.add(norm)
        if dep.startswith("/") or ":\\" in dep:
            p = Path(dep)
            if not p.exists():
                findings.append({"severity": "warn", "scope": "global", "target": f"apm.yml:{dep}", "message": "Missing local path in ~/.apm/apm.yml; uninstall to prevent apm install errors."})
                continue
            resolved = str(p.resolve()).lower()
            matched = next((r for mp, r in manifest_paths.items() if resolved == mp or resolved.startswith(mp + "/")), None)
            if matched and not matched.get("apm_install", False):
                findings.append({"severity": "warn", "scope": "global", "target": f"apm.yml:{dep}", "message": f"Repo '{matched.get('name')}' has apm_install=false in repos-manifest.json."})
        else:
            slug = dep.split("#", 1)[0].split("/")[-1].lower()
            if slug in local_repo_names:
                findings.append({"severity": "info", "scope": "global", "target": f"apm.yml:{dep}", "message": "Remote GitHub entry may duplicate a local path in ~/.apm/apm.yml."})
    return findings


# Combine global, project-local, and ~/.apm/apm.yml advisor findings.
def build_advisor_findings(
    global_scan: dict[str, Any],
    project_scans: list[dict[str, Any]],
    expected_global_skills: set[str],
    manifest_repos: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Produce prioritized advisor findings from global, local, and `~/.apm/apm.yml` scans."""
    home = Path(global_scan["home"])
    return (
        _collect_global_findings(global_scan, expected_global_skills)
        + _collect_project_findings(project_scans)
        + _collect_apm_yml_findings(home, manifest_repos or [])
    )


def scan_all(
    projects_root: Path | None = None,
    manifest_path: Path | None = None,
    home_dir: Path | None = None,
    max_depth: int = 2,
) -> dict[str, Any]:
    """Run global + project-local harness scan and generate advisor findings."""
    manifest = load_manifest(manifest_path)
    repos: list[dict[str, Any]] = manifest["repos"]
    project_roots = discover_project_roots(projects_root, repos, max_depth=max_depth)
    global_scan = scan_global_harnesses(home_dir=home_dir)
    project_scans = scan_project_harnesses(project_roots, repos)
    expected_global = collect_manifest_global_skills(repos)
    findings = build_advisor_findings(global_scan, project_scans, expected_global, manifest_repos=repos)
    return {
        "manifest_found": manifest["manifest_found"],
        "manifest_path": manifest["manifest_path"],
        "global": global_scan,
        "projects": project_scans,
        "findings": findings,
    }


def format_text_report(report: dict[str, Any]) -> str:
    """Render a concise cross-platform advisor report."""
    lines = [
        f"Manifest: {report['manifest_path']} (found={report['manifest_found']})",
        f"Global locations scanned: {len(report['global']['locations'])}",
        f"Projects with harness/APM assets: {len(report['projects'])}",
        f"Advisor findings: {len(report['findings'])}",
    ]
    for finding in report["findings"]:
        lines.append(f"  [{finding['severity'].upper()}][{finding['scope']}] {finding['target']} -> {finding['message']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for `scan_installed_assets.py`."""
    parser = argparse.ArgumentParser(description="Cross-platform scanner/advisor for global and local AI harness assets.")
    parser.add_argument("--projects-root", type=Path, default=None, help="Parent folder containing project repos (e.g., ~/Projects).")
    parser.add_argument("--manifest", type=Path, default=None, help="Path to repos-manifest.json.")
    parser.add_argument("--home-dir", type=Path, default=None, help="Override home directory for global scan.")
    parser.add_argument("--max-depth", type=int, default=2, help="Directory depth under --projects-root (default: 2).")
    parser.add_argument("--format", choices=("json", "text"), default="text", help="Output format (default: text).")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; always read-only and returns 0."""
    args = build_parser().parse_args(argv)
    report = scan_all(
        projects_root=args.projects_root,
        manifest_path=args.manifest,
        home_dir=args.home_dir,
        max_depth=args.max_depth,
    )
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(format_text_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
