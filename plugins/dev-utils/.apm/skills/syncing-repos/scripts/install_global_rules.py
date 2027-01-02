#!/usr/bin/env python3
"""Install the configured global rules from agent-plugins-skills.

Purpose: Cross-platform (macOS, Windows, Linux) installer for the global agent
    rules listed in ``global-rules.json``. Resolves configuration from
    ``--config``, ``~/.config/syncing-repos/global-rules.json``, or the bundled
    ``assets/global-rules.template.json`` and copies only ``global`` entries
    into a workspace root (``<workspace>/.agent/rules``) or machine-global
    directory (``~/.gemini/config/rules``).
Key Input Dependencies:
    - Standard library only (``argparse``, ``json``, ``pathlib``, ``re``, ``shutil``, ``sys``).
    - ``assets/global-rules.template.json`` (or user override at
      ``~/.config/syncing-repos/global-rules.json``).
    - Local checkout of ``agent-plugins-skills`` containing ``plugins/*/rules/``.
Usage:
    python3 install_global_rules.py --dry-run
    python3 install_global_rules.py --dest <workspace>/.agent/rules
    python3 install_global_rules.py --global [--config <path>] [--repo-root <path>]
Functions:
    - resolve_config_path: Pick ``--config``, user config, or bundled template.
    - load_rules_config: Read ``global`` and ``project_scoped`` rule path lists.
    - resolve_repo_root: Locate the ``agent-plugins-skills`` checkout root.
    - resolve_destination: Determine target directory (``--dest`` or ``--global``).
    - validate_frontmatter_globs: Ensure ``globs:`` is not a YAML list.
    - install_rules: Copy the configured global rule files into the destination.
    - main: CLI entry point.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import sys

DEFAULT_USER_CONFIG = Path.home() / ".config" / "syncing-repos" / "global-rules.json"
DEFAULT_TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "global-rules.template.json"


def resolve_config_path(explicit_config: Path | None) -> Path:
    """Resolve the active ``global-rules.json`` path.

    Args:
        explicit_config: Caller-supplied config path, if any.

    Returns:
        Path to the JSON config file to load.

    Raises:
        FileNotFoundError: If an explicit config or fallback template is missing.
    """
    if explicit_config is not None:
        resolved = explicit_config.expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Config file not found: {resolved}")
        return resolved
    if DEFAULT_USER_CONFIG.is_file():
        return DEFAULT_USER_CONFIG.resolve()
    if DEFAULT_TEMPLATE.is_file():
        return DEFAULT_TEMPLATE.resolve()
    raise FileNotFoundError(f"Neither {DEFAULT_USER_CONFIG} nor {DEFAULT_TEMPLATE} exists.")


def load_rules_config(config_path: Path) -> tuple[list[str], list[str]]:
    """Load ``global`` and ``project_scoped`` rule lists from JSON.

    Args:
        config_path: Path to ``global-rules.json``.

    Returns:
        Tuple of ``(global_rules, project_scoped_rules)``.

    Raises:
        ValueError: If the JSON schema is invalid.
    """
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_path}: expected a JSON object.")
    global_rules = data.get("global", [])
    project_scoped = data.get("project_scoped", [])
    if not isinstance(global_rules, list) or not all(isinstance(x, str) for x in global_rules):
        raise ValueError(f"{config_path}: 'global' must be a list of relative rule paths.")
    if not isinstance(project_scoped, list) or not all(isinstance(x, str) for x in project_scoped):
        raise ValueError(f"{config_path}: 'project_scoped' must be a list of relative rule paths.")
    return global_rules, project_scoped


def resolve_repo_root(explicit_root: Path | None) -> Path:
    """Locate the ``agent-plugins-skills`` repository root.

    Args:
        explicit_root: Caller-supplied repository root path, if any.

    Returns:
        Resolved path containing ``plugins/``.

    Raises:
        FileNotFoundError: If no valid repository root can be found.
    """
    candidates = [explicit_root] if explicit_root else [
        Path(__file__).resolve().parents[5],
        Path.cwd(),
        Path.home() / "Projects" / "agent-plugins-skills",
    ]
    for candidate in candidates:
        if candidate is None:
            continue
        resolved = candidate.expanduser().resolve()
        if (resolved / "plugins").is_dir():
            return resolved
    raise FileNotFoundError(
        "Could not locate agent-plugins-skills checkout. Pass --repo-root <path>."
    )


def resolve_destination(dest: Path | None, use_global: bool, repo_root: Path) -> Path:
    """Determine the target rules directory.

    Args:
        dest: Explicit destination directory, if provided.
        use_global: If True, target ``~/.gemini/config/rules``.
        repo_root: Resolved ``agent-plugins-skills`` checkout root.

    Returns:
        Target directory path (created during installation when not dry-running).
    """
    if dest is not None:
        return dest.expanduser().resolve()
    if use_global:
        return (Path.home() / ".gemini" / "config" / "rules").resolve()
    return (repo_root.parent / ".agent" / "rules").resolve()


def validate_frontmatter_globs(rule_path: Path) -> None:
    """Reject YAML list syntax in ``globs:`` frontmatter.

    Args:
        rule_path: Source rule file to inspect.

    Raises:
        ValueError: If ``globs:`` is formatted as a YAML sequence.
    """
    text = rule_path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return
    parts = re.split(r"\r?\n---\r?\n", text, maxsplit=1)
    if len(parts) < 2:
        return
    frontmatter = parts[0]
    if re.search(r"(?m)^globs:\s*\[", frontmatter) or re.search(r"(?m)^globs:\s*$", frontmatter):
        raise ValueError(
            f"{rule_path.name}: frontmatter 'globs:' must be a string, not a YAML list."
        )


def install_rules(
    repo_root: Path,
    global_rules: list[str],
    dest: Path,
    dry_run: bool,
) -> list[Path]:
    """Copy the configured global rules into ``dest``.

    Args:
        repo_root: Resolved ``agent-plugins-skills`` checkout root.
        global_rules: Relative rule paths under ``repo_root``.
        dest: Target directory for installed rules.
        dry_run: When True, report actions without writing files.

    Returns:
        List of destination paths processed.
    """
    sources = [repo_root / rel for rel in global_rules]
    for src in sources:
        if not src.is_file():
            raise FileNotFoundError(f"Missing master rule: {src}")
        validate_frontmatter_globs(src)

    if not dry_run:
        dest.mkdir(parents=True, exist_ok=True)

    installed: list[Path] = []
    for src in sources:
        target = dest / src.name
        if not dry_run:
            shutil.copy2(src, target)
        installed.append(target)
    return installed


def main(argv: list[str] | None = None) -> int:
    """Run the global rules installer CLI.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Exit code (0 on success, 1 on error).
    """
    parser = argparse.ArgumentParser(description="Install configured global agent rules.")
    target_group = parser.add_mutually_exclusive_group()
    target_group.add_argument(
        "--dest",
        type=Path,
        default=None,
        help="Target rules directory (default: <workspace>/.agent/rules).",
    )
    target_group.add_argument(
        "--global",
        dest="use_global",
        action="store_true",
        help="Install machine-globally into ~/.gemini/config/rules.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to global-rules.json override.",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Path to the agent-plugins-skills checkout.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be copied without modifying files.",
    )
    args = parser.parse_args(argv)

    try:
        config_path = resolve_config_path(args.config)
        global_rules, project_scoped = load_rules_config(config_path)
        repo_root = resolve_repo_root(args.repo_root)
        dest = resolve_destination(args.dest, args.use_global, repo_root)
        installed = install_rules(repo_root, global_rules, dest, dry_run=args.dry_run)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    action = "Would install" if args.dry_run else "Installed"
    print(f"Config: {config_path}")
    print(f"{action} {len(installed)} global rule(s) -> {dest}")
    for path in installed:
        print(f"  - {path.name}")
    if project_scoped:
        names = [Path(p).name for p in project_scoped]
        print(f"Skipped {len(names)} project-scoped rule(s): " + ", ".join(names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
