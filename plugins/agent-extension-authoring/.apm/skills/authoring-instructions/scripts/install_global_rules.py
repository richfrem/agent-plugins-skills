#!/usr/bin/env python3
"""Install the canonical global rules from agent-plugins-skills.

Purpose: Cross-platform (macOS, Windows, Linux) installer for the 10 global
    agent rules maintained under ``plugins/*/rules/*.md``. Copies only the
    canonical global set into a workspace root (``<workspace>/.agent/rules``)
    or machine-global directory (``~/.gemini/config/rules``), leaving the 5
    control-plane rules project-scoped.
Key Input Dependencies:
    - Standard library only (``argparse``, ``pathlib``, ``shutil``, ``sys``).
    - Local checkout of ``agent-plugins-skills`` containing ``plugins/*/rules/``.
Usage:
    python3 install_global_rules.py --dry-run
    python3 install_global_rules.py --dest <workspace>/.agent/rules
    python3 install_global_rules.py --global [--repo-root <path>]
Functions:
    - resolve_repo_root: Locate the ``agent-plugins-skills`` checkout root.
    - resolve_destination: Determine target directory (``--dest`` or ``--global``).
    - validate_frontmatter_globs: Ensure ``globs:`` is not a YAML list.
    - install_rules: Copy the 10 global rule files into the destination.
    - main: CLI entry point.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import shutil
import sys

GLOBAL_RULES: tuple[str, ...] = (
    "plugins/dev-utils/rules/coding-conventions.md",
    "plugins/dev-utils/rules/dependency-management.md",
    "plugins/dev-utils/rules/git-operations.md",
    "plugins/agent-extension-authoring/rules/plugin-architecture-policy.md",
    "plugins/agent-agentic-os/rules/adversarial-reasoning-before-agreement-rule.md",
    "plugins/agent-agentic-os/rules/config-driven-constants-over-hardcoding.md",
    "plugins/agent-agentic-os/rules/destructive-action-guard.md",
    "plugins/agent-agentic-os/rules/test-driven-development.md",
    "plugins/agent-agentic-os/rules/worktree-lifecycle-management.md",
    "plugins/agent-agentic-os/rules/worktree-subagent-leak-detection.md",
)

PROJECT_SCOPED_RULES: tuple[str, ...] = (
    "cryptographic-human-gates.md",
    "engineering-lifecycle-policy.md",
    "github-issue-logging-policy.md",
    "self-evolution-policy.md",
    "state-transition-guidance-compliance.md",
)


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
        if (resolved / "plugins" / "dev-utils" / "rules" / "coding-conventions.md").is_file():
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


def install_rules(repo_root: Path, dest: Path, dry_run: bool) -> list[Path]:
    """Copy the canonical 10 global rules into ``dest``.

    Args:
        repo_root: Resolved ``agent-plugins-skills`` checkout root.
        dest: Target directory for installed rules.
        dry_run: When True, report actions without writing files.

    Returns:
        List of destination paths processed.
    """
    sources = [repo_root / rel for rel in GLOBAL_RULES]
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
    parser = argparse.ArgumentParser(description="Install the 10 canonical global rules.")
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
        repo_root = resolve_repo_root(args.repo_root)
        dest = resolve_destination(args.dest, args.use_global, repo_root)
        installed = install_rules(repo_root, dest, dry_run=args.dry_run)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    action = "Would install" if args.dry_run else "Installed"
    print(f"{action} {len(installed)} global rule(s) -> {dest}")
    for path in installed:
        print(f"  - {path.name}")
    print(
        f"Skipped {len(PROJECT_SCOPED_RULES)} project-scoped rule(s): "
        + ", ".join(PROJECT_SCOPED_RULES)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
