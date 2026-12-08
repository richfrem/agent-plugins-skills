#!/usr/bin/env python3
"""End-to-end converter, branch creator, copier, and validator for bcgov/agent-marketplace.

Purpose:
    Converts a local skill into temp/converted-skills/<name>/, audits it, creates
    a feature branch in a local bcgov/agent-marketplace clone, copies the package
    into skills/<bucket>/<name>/, and runs the upstream validators.

Key Input Dependencies:
    - Local sibling scripts: `convert_skill.py` and `audit_marketplace_skill.py`
    - Local `bcgov/agent-marketplace` git clone with `uv` installed

Usage Examples:
    python publish_to_marketplace.py --source C:\\path\\to\\skill --branch feat/my-skill --dry-run
    python publish_to_marketplace.py --source C:\\path\\to\\skill --branch feat/my-skill --owner @handle --tags azure,networking

Function Index:
    - validate_converted_with_upstream(converted_dir, marketplace_repo)
    - scan_converted_with_upstream(converted_dir, marketplace_repo)
    - ensure_clean_repo(repo_dir, replace_path)
    - checkout_feature_branch(repo_dir, branch_name)
    - copy_to_marketplace(converted_dir, marketplace_repo, bucket, skill_name)
    - publish_skill(args)
    - main(argv)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from adapt_package import find_identifiers, find_undeclared_capabilities
from audit_marketplace_skill import (
    audit_skill_dir,
    baseline_test_failures,
    check_script_style,
    run_marketplace_gate,
)
from adapt_package import load_overrides
from convert_skill import convert_skill



def validate_converted_with_upstream(converted_dir: Path, marketplace_repo: Path) -> bool:
    """Run upstream validate_skill.py --no-duplicates before copying to marketplace.

    Args:
        converted_dir: Path to temp/converted-skills/<name>/.
        marketplace_repo: Path to local bcgov/agent-marketplace clone.

    Returns:
        True if upstream validator passes (or is unavailable), False on failure.
    """
    validator = marketplace_repo / "scripts" / "validate_skill.py"
    uv_bin = shutil.which("uv")
    if not validator.is_file() or not uv_bin:
        return True
    env = {**os.environ, "PYTHONUTF8": "1"}
    proc = subprocess.run(
        [uv_bin, "run", "python", str(validator), "--no-duplicates", str(converted_dir / "SKILL.md")],
        cwd=str(marketplace_repo),
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        if proc.stdout:
            print(proc.stdout.strip(), file=sys.stderr)
        if proc.stderr:
            print(proc.stderr.strip(), file=sys.stderr)
        return False
    return True


GENERATED_PATHS = ("catalog/", "docs/", ".github/CODEOWNERS")

# Runs inside the marketplace clone's environment; reads files, executes none of them.
SCAN_SNIPPET = """
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
import marketplace as m
pkg = Path(sys.argv[1])
report = m.scan_package(pkg, m.load_yaml(pkg / "bcgov-extension.yaml"))
for f in report["findings"]:
    print(f"{f['severity'].upper()}: {f['file']}:{f['line']}: {f['code']}: {f['message']}")
sys.exit(report["outcome"] == "blocked")
"""


def scan_converted_with_upstream(converted_dir: Path, marketplace_repo: Path) -> bool:
    """Run the upstream package policy scanner on the converted folder before copy.

    Args:
        converted_dir: Path to temp/converted-skills/<name>/.
        marketplace_repo: Path to local bcgov/agent-marketplace clone.

    Returns:
        True only if the scanner ran and reported no blocking findings.

    Raises:
        RuntimeError: If uv or the upstream scanner is unavailable.
    """
    uv_bin = shutil.which("uv")
    if not uv_bin or not (marketplace_repo / "scripts" / "marketplace.py").is_file():
        raise RuntimeError("cannot run upstream scanner: need uv and scripts/marketplace.py")
    proc = subprocess.run(
        [uv_bin, "run", "python", "-c", SCAN_SNIPPET, str(converted_dir)],
        cwd=str(marketplace_repo),
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    for stream in (proc.stdout, proc.stderr):
        if stream.strip():
            print(stream.strip())
    return proc.returncode == 0


def ensure_clean_repo(repo_dir: Path, replace_path: str | None = None) -> None:
    """Verify the target marketplace repository has no uncommitted changes.

    Args:
        repo_dir: Path to local bcgov/agent-marketplace clone.
        replace_path: Repo-relative package folder whose changes may be overwritten.

    Raises:
        RuntimeError: If git status reports dirty files or fails.
    """
    proc = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git status failed in {repo_dir}: {proc.stderr.strip()}")
    dirty = [
        line for line in proc.stdout.splitlines()
        # With --replace, also allow the files an earlier run's "generate" step rewrote.
        if not (replace_path and line[3:].startswith((f"{replace_path}/", *GENERATED_PATHS)))
    ]
    if dirty:
        raise RuntimeError(
            f"Marketplace repo has uncommitted changes in {repo_dir}; commit or stash first "
            "(use --replace to overwrite a previous copy of this skill)."
        )


def checkout_feature_branch(repo_dir: Path, branch_name: str) -> None:
    """Create and check out a feature branch (or reuse if already active).

    Args:
        repo_dir: Path to local bcgov/agent-marketplace clone.
        branch_name: Target feature branch name.

    Raises:
        RuntimeError: If git checkout fails.
    """
    current = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
    )
    if current.returncode == 0 and current.stdout.strip() == branch_name:
        return
    proc = subprocess.run(
        ["git", "checkout", "-b", branch_name],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git checkout -b {branch_name} failed: {proc.stderr.strip()}")


def copy_to_marketplace(
    converted_dir: Path, marketplace_repo: Path, bucket: str, skill_name: str
) -> Path:
    """Copy converted skill folder into skills/<bucket>/<skill_name>/.

    Args:
        converted_dir: Path to temp/converted-skills/<name>/.
        marketplace_repo: Path to local bcgov/agent-marketplace clone.
        bucket: Target bucket under skills/ (default: 'community').
        skill_name: Kebab-case skill directory name.

    Returns:
        Destination Path inside the marketplace repository.
    """
    dest = marketplace_repo / "skills" / bucket / skill_name
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(converted_dir, dest)
    # The marketplace commits LF, and the catalog hashes file bytes: CRLF would break CI.
    for path in (p for p in dest.rglob("*") if p.is_file()):
        data = path.read_bytes()
        if b"\r\n" in data:
            path.write_bytes(data.replace(b"\r\n", b"\n"))
    return dest


def _build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Convert a skill, create a marketplace feature branch, copy, and validate."
    )
    parser.add_argument("--source", type=Path, required=True, help="Source skill directory.")
    parser.add_argument("--branch", required=True, help="Feature branch name in agent-marketplace.")
    parser.add_argument("--name", help="Override target kebab-case skill name.")
    parser.add_argument("--overrides", type=Path, help="Overrides YAML (see assets/templates).")
    parser.add_argument("--owner", help="Recommended SKILL.md frontmatter owner.")
    parser.add_argument("--tags", help="Comma-separated SKILL.md tags.")
    parser.add_argument(
        "--maintainer",
        action="append",
        dest="maintainers",
        help="GitHub @handle maintainer for bcgov-extension.yaml (repeatable).",
    )
    parser.add_argument(
        "--marketplace-repo",
        type=Path,
        default=os.environ.get("AGENT_MARKETPLACE_REPO"),
        help="Local bcgov/agent-marketplace clone (or set AGENT_MARKETPLACE_REPO).",
    )
    parser.add_argument("--bucket", default="community", help="Target skills/ bucket.")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Overwrite uncommitted changes to this skill's marketplace folder.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Convert and audit locally without modifying the marketplace repo.",
    )
    return parser


def publish_skill(args: argparse.Namespace) -> int:
    """Execute conversion, local audit, branch creation, copy, and upstream validation.

    Args:
        args: Parsed CLI arguments.

    Returns:
        Exit code (0 on success, 1 on failure).
    """
    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
    summary = convert_skill(
        source_dir=args.source,
        target_name=args.name,
        owner=args.owner,
        tags=tags,
        maintainers=args.maintainers,
        overrides_path=args.overrides,
    )
    converted_dir = Path(summary["output"])
    audit = audit_skill_dir(converted_dir, require_manifest=True)
    print(f"Converted '{summary['name']}' -> {converted_dir}")
    for warn in audit["warnings"]:
        print(f"  WARN: {warn}")
    if not audit["valid"]:
        for err in audit["errors"]:
            print(f"  ERROR: {err}", file=sys.stderr)
        return 1

    capability_notes = find_undeclared_capabilities(converted_dir)
    undeclared = [note for note in capability_notes if note.startswith("scripts ")]
    for note in find_identifiers(converted_dir) + capability_notes:
        print(f"  {'ERROR' if note in undeclared else 'REVIEW'}: {note}")
    if not args.marketplace_repo:
        print("Error: pass --marketplace-repo or set AGENT_MARKETPLACE_REPO.", file=sys.stderr)
        return 1
    marketplace_repo = Path(args.marketplace_repo).resolve()
    for problem in summary["broken_script_paths"]:
        print(f"  ERROR: {problem}", file=sys.stderr)
    # Run every check so the author sees all findings in one pass.
    spec_ok = validate_converted_with_upstream(converted_dir, marketplace_repo)
    scan_ok = scan_converted_with_upstream(converted_dir, marketplace_repo)
    style_ok, findings = check_script_style(converted_dir, marketplace_repo, fix=True)
    if not style_ok:
        print(findings, file=sys.stderr)
    if not (spec_ok and scan_ok and style_ok) or summary["broken_script_paths"] or undeclared:
        print("Upstream pre-copy validation failed; aborting copy.", file=sys.stderr)
        return 1

    if args.dry_run:
        print(
            f"[DRY-RUN] Pre-copy validation passed. Would branch '{args.branch}' in "
            f"{marketplace_repo}, copy to skills/{args.bucket}/{summary['name']}/, and run validators."
        )
        return 0

    package_path = f"skills/{args.bucket}/{summary['name']}"
    ensure_clean_repo(marketplace_repo, package_path if args.replace else None)
    checkout_feature_branch(marketplace_repo, args.branch)
    for name in (load_overrides(args.overrides) if args.overrides else {}).get("replace_files", {}):
        if name.endswith(".py"):
            print(f"  REVIEW: {name} is a saved copy; later source changes to it are NOT picked up")
    known_failures = baseline_test_failures(marketplace_repo)
    dest = copy_to_marketplace(converted_dir, marketplace_repo, args.bucket, summary["name"])
    print(f"Copied package -> {dest}")

    gate_ok, gate_logs = run_marketplace_gate(marketplace_repo, known_failures)
    for line in gate_logs:
        print(line)
    if not gate_ok:
        return 1

    print(
        "All marketplace CI checks passed locally. Review, then commit the skill AND every generated file:\n"
        f"  cd {marketplace_repo}\n"
        f"  git add {package_path} {' '.join(p.rstrip('/') for p in GENERATED_PATHS)}\n"
        "  git status    # nothing generated may be left uncommitted\n"
        f'  git commit -S -m "feat(skills): add {summary["name"]} community skill"\n'
        f"  git push -u origin {args.branch}\n"
        "Push access: gh api repos/bcgov/agent-marketplace --jq .permissions.push (if false, open an issue)." + chr(10) +
        "Signing setup: see references/marketplace-submission-and-manifest.md." + chr(10) +
        f"PR description: fill {Path(__file__).resolve().parent.parent / 'assets/templates/pull-request.md.template'}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = _build_parser().parse_args(argv)
    try:
        return publish_skill(args)
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
