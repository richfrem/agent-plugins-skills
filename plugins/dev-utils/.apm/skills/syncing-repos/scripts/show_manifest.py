#!/usr/bin/env python3
"""Render ~/.config/syncing-repos/repos-manifest.json as a Markdown/text summary table.

Purpose: Displays tracked repos, sync-only vs APM mode, APM scope (global/local), targets, and branch.
Key Input Dependencies: `~/.config/syncing-repos/repos-manifest.json` (or `--manifest <path>`).
Usage: python3 show_manifest.py [--manifest ~/.config/syncing-repos/repos-manifest.json] [--format markdown|json]
Functions: load_manifest_rows, summarize_row, format_markdown_table, build_parser, main
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_MANIFEST_PATH = Path.home() / ".config" / "syncing-repos" / "repos-manifest.json"


# Load repos and default targets from the manifest JSON file.
def load_manifest_rows(manifest_path: Path | None) -> tuple[list[dict[str, Any]], list[str]]:
    """Return `(repos, default_targets)` from `manifest_path`."""
    target = (manifest_path or DEFAULT_MANIFEST_PATH).expanduser()
    if not target.exists():
        raise FileNotFoundError(f"Manifest not found: {target}")
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("repos", []), data.get("default_apm_targets", ["claude", "copilot", "agy", "codex"])


# Convert one manifest repo dict into normalized display columns.
def summarize_row(repo: dict[str, Any], default_targets: list[str]) -> dict[str, str]:
    """Normalize a single repo entry into table columns."""
    enabled = repo.get("enabled", True)
    is_apm = bool(repo.get("apm_install", False))
    is_fork = bool(repo.get("is_fork", False))
    if not enabled:
        sync_type = "disabled"
    elif is_apm and is_fork:
        sync_type = "apm + fork"
    elif is_apm:
        sync_type = "apm"
    elif is_fork:
        sync_type = "git-only (fork)"
    else:
        sync_type = "git-only"

    apm_scope = repo.get("apm_scope", "global") if is_apm else "—"
    targets_list = repo.get("apm_targets", default_targets) if is_apm else []
    targets = ",".join(targets_list) if targets_list else "—"
    return {
        "name": str(repo.get("name", "")),
        "sync_type": sync_type,
        "apm_scope": str(apm_scope),
        "targets": targets,
        "branch": str(repo.get("branch", "main")),
        "last_synced_at": str(repo.get("last_synced_at", "")) or "—",
        "path": str(repo.get("path", "")),
    }


# Format normalized repo rows as a Markdown table with summary counts.
def format_markdown_table(repos: list[dict[str, Any]], default_targets: list[str]) -> str:
    """Render `repos` as a Markdown table plus a one-line summary."""
    rows = [summarize_row(r, default_targets) for r in repos]
    apm_global = sum(1 for r in rows if r["apm_scope"] == "global" and r["sync_type"] != "disabled")
    apm_local = sum(1 for r in rows if r["apm_scope"] == "local" and r["sync_type"] != "disabled")
    git_only = sum(1 for r in rows if r["apm_scope"] == "—" and r["sync_type"] != "disabled")
    disabled = sum(1 for r in rows if r["sync_type"] == "disabled")

    lines = [
        f"Tracked repos: {len(rows)} total ({apm_global} apm-global, {apm_local} apm-local, {git_only} git-only, {disabled} disabled)",
        "",
        "| Repo | Mode | APM Scope | Targets | Branch | Last Synced | Path |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['name']} | {r['sync_type']} | {r['apm_scope']} | {r['targets']} | {r['branch']} | {r['last_synced_at']} | `{r['path']}` |"
        )
    return "\n".join(lines)


# Build the CLI argument parser for show_manifest.py.
def build_parser() -> argparse.ArgumentParser:
    """Create argument parser for `show_manifest.py`."""
    parser = argparse.ArgumentParser(description="Display repos-manifest.json as a structured table.")
    parser.add_argument("--manifest", type=Path, default=None, help="Path to repos-manifest.json.")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Output format.")
    return parser


# CLI entry point returning 0 on success or 1 if manifest is missing.
def main(argv: list[str] | None = None) -> int:
    """Parse CLI args and print the manifest summary."""
    args = build_parser().parse_args(argv)
    try:
        repos, default_targets = load_manifest_rows(args.manifest)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps([summarize_row(r, default_targets) for r in repos], indent=2))
    else:
        print(format_markdown_table(repos, default_targets))
    return 0


if __name__ == "__main__":
    sys.exit(main())
