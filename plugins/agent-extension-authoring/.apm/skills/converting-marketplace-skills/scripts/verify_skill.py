#!/usr/bin/env python3
"""
verify_skill.py
===============

Purpose:
    One command that verifies a skill already copied into a bcgov/agent-marketplace clone:
    the skill's own checks, its tests and example runs, then every repository check.

Layer: Execute / Verification

Usage Examples:
    python scripts/verify_skill.py --marketplace-repo <clone> --name <skill> \
        --overrides <name>.overrides.yaml --with plotly
    python scripts/verify_skill.py --marketplace-repo <clone> --name <skill> --skill-only

Supported Object Types:
    - Packages under skills/community/<name>/ or skills/security/<name>/

CLI Arguments:
    --marketplace-repo : Local clone (default: env AGENT_MARKETPLACE_REPO)
    --name             : Skill directory name
    --overrides        : Reads `smoke_tests` and `internal_names`
    --with             : Extra package for example runs (repeatable; uv downloads it)
    --skill-only       : Skip the repository-wide checks
    --base             : Ref used to find tests that already fail (default origin/main)

Output:
    A PASS/FAIL line per check; after a full pass, signed-commit commands and a filled PR
    description (saved as <name>.pr.md beside the overrides). Exit 0 only when all pass, 1 on failures, 2 on usage errors.
    Catalog generation and the docs build rewrite files in the clone.

Key Functions:
    - skill_checks(skill, repo, overrides, packages)
    - find_internal_names(skill, names)
    - baseline_failures(repo, base)
    - build_pr_description(template, rel, manifest, description, known)
    - main(argv)

Script Dependencies:
    audit_marketplace_skill.py, adapt_package.py, git, uv

Consumed by:
    converting-marketplace-skills SKILL.md

Related:
    publish_to_marketplace.py (copy and gate), compare_outputs.py (source parity)
"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

import yaml

from adapt_package import load_overrides
from audit_marketplace_skill import CI_STEPS, _run_in_repo, failed_tests


def find_internal_names(skill: Path, names: list[str]) -> list[str]:
    """Report files that contain any of the source's internal names (case-insensitive)."""
    hits: list[str] = []
    for path in sorted(p for p in skill.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        hits += [f"{path.relative_to(skill).as_posix()}: {n}" for n in names if n.lower() in text]
    return hits


def run_step(label: str, command: list[str], repo: Path) -> bool:
    """Run one command and print its result, with the tail of its output on failure."""
    proc = _run_in_repo(command, repo)
    ok = proc.returncode == 0
    print(f"{'PASS' if ok else 'FAIL'}  {label}", flush=True)
    if not ok:
        print(chr(10).join((proc.stdout + proc.stderr).strip().splitlines()[-15:]))
    return ok


def skill_checks(skill: Path, repo: Path, overrides: dict, packages: list[str]) -> list[bool]:
    """Check one package: spec, style, internal names, packaged tests and example runs."""
    rel = skill.relative_to(repo).as_posix()
    results = [
        run_step("skill spec", ["uv", "run", "python", "scripts/validate_skill.py", f"{rel}/SKILL.md"], repo),
        run_step("skill format", ["uv", "run", "ruff", "format", "--check", rel], repo),
        run_step("skill lint", ["uv", "run", "ruff", "check", rel], repo),
    ]
    names = overrides.get("internal_names", [])
    if names:
        hits = find_internal_names(skill, names)
        print(f"{'FAIL' if hits else 'PASS'}  no internal names", *hits, sep=chr(10) + "  ")
        results.append(not hits)
    else:
        print("SKIP  internal names: none listed under `internal_names` in the overrides")
    if any(skill.glob("scripts/test_*.py")):
        tests = ["uv", "run", "python", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{rel}/scripts"]
        results.append(run_step("skill tests", tests, repo))
    else:
        print("SKIP  skill tests: the package has none")

    commands = overrides.get("smoke_tests", [])
    if not commands:
        print("SKIP  example runs: none listed under `smoke_tests` in the overrides")
    extra = [part for package in packages for part in ("--with", package)]
    out = Path(tempfile.mkdtemp(prefix="skill-verify-"))
    for line in commands:
        # Split before substituting so Windows backslashes survive.
        args = [a.replace("{skill}", str(skill)).replace("{out}", str(out)) for a in shlex.split(line)]
        script = str(skill / args[0])
        results.append(run_step(f"example: {line.split()[0]}", ["uv", "run", *extra, "python", "-B", script, *args[1:]], repo))
    if commands:
        print(f"      example outputs: {out}")
    return results


def baseline_failures(repo: Path, base: str) -> set[str]:
    """Tests that fail on the base ref, measured in a temporary worktree."""
    tree = Path(tempfile.mkdtemp(prefix="skill-baseline-")) / "tree"
    if _run_in_repo(["git", "worktree", "add", "--detach", str(tree), base], repo).returncode != 0:
        return set()
    try:
        command = ["uv", "run", "--project", str(repo), "python", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/"]
        return failed_tests(_run_in_repo(command, tree).stdout)
    finally:
        _run_in_repo(["git", "worktree", "remove", "--force", str(tree)], repo)


def repository_checks(repo: Path, base: str, known_out: list[str]) -> list[bool]:
    """Run every repository-wide check; tests already failing on the base ref are allowed."""
    results: list[bool] = []
    for label, command in CI_STEPS:
        if label != "tests":
            results.append(run_step(label, command, repo))
            continue
        proc = _run_in_repo(command, repo)
        failures = failed_tests(proc.stdout)
        known = baseline_failures(repo, base) if failures else set()
        ok = proc.returncode == 0 or bool(failures) and failures <= known
        print(f"{'PASS' if ok else 'FAIL'}  tests")
        known_out += sorted(failures & known)
        for test in sorted(failures):
            print(f"      {'also fails on ' + base if test in known else 'NEW FAILURE'}: {test}")
        if failures and ok:
            print("      `make verify` stops here: leave that PR box unticked and list these tests.")
        elif not ok and not failures:
            print(chr(10).join((proc.stdout + proc.stderr).strip().splitlines()[-15:]))
        results.append(ok)
    changed = _run_in_repo(["git", "status", "--short", "--", "catalog", "docs", ".github/CODEOWNERS"], repo).stdout.strip()
    if changed:
        print("NOTE  commit these generated files, or CI fails:", changed, sep=chr(10))
    return results


PR_TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "templates" / "pull-request.md.template"


def build_pr_description(template: str, rel: str, manifest: dict, description: str, known: list[str]) -> str:
    """Fill the PR template from the package. Only the spec box has evidence enough to tick."""
    caps = manifest.get("capabilities", {})
    capability_lines = [f"- {key}: {value}" for key, value in caps.items()]
    notes = "TODO: tradeoffs, alternatives considered, follow-ups."
    if known:
        notes = "These tests also fail without this change, so `make verify` does not pass locally:" + chr(10)
        notes += chr(10).join(f"- `{test}`" for test in known)
    sections = {
        "What this PR changes": f"Adds or updates [{rel}]({rel}/SKILL.md).",
        "Why": description or "TODO: who needs this and when should an agent use it.",
        "Upstream search and provenance": "TODO: searches done; source repository, commit, path and license.",
        "Capabilities and review evidence": chr(10).join(capability_lines) or "TODO",
        "Notes for reviewers": notes,
    }
    text = re.sub(r"\A<!--.*?-->\s*", "", template, flags=re.DOTALL)
    for heading, body in sections.items():
        pattern = rf"(## {re.escape(heading)}\n\n)<!--.*?-->"
        text = re.sub(pattern, lambda m: m.group(1) + body, text, flags=re.DOTALL)
    return text.replace("- [ ] Followed", "- [x] Followed")


def print_publish_steps(repo: Path, skill: Path, known: list[str], pr_file: Path, base: str) -> None:
    """Print the signed commit commands and the PR description; the user runs them."""
    rel = skill.relative_to(repo).as_posix()
    branch = _run_in_repo(["git", "branch", "--show-current"], repo).stdout.strip()
    existing = _run_in_repo(["git", "cat-file", "-e", f"HEAD:{rel}/SKILL.md"], repo).returncode == 0
    message = f"fix(skills): update {skill.name}" if existing else f"feat(skills): add {skill.name} community skill"
    new_to_base = _run_in_repo(["git", "cat-file", "-e", f"{base}:{rel}/SKILL.md"], repo).returncode != 0
    title = f"feat(skills): add {skill.name} community skill" if new_to_base else message
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1]) if text.startswith("---") else {}
    manifest_file = skill / "bcgov-extension.yaml"
    manifest = yaml.safe_load(manifest_file.read_text(encoding="utf-8")) if manifest_file.is_file() else {}
    body = build_pr_description(
        PR_TEMPLATE.read_text(encoding="utf-8"), rel, manifest, (front or {}).get("description", ""), known
    )
    pr_file.write_text(body, encoding="utf-8")
    print(chr(10) + "== COMMIT AND PUSH (you run these; signing is yours)")
    print(f'cd "{repo}"')
    print(f"git add {rel} catalog docs .github/CODEOWNERS")
    print("git status --short")
    print(f'git commit -S -m "{message}"')
    print(f"git push -u origin {branch}")
    print(chr(10) + f"== PR TITLE{chr(10)}{title}")
    print(chr(10) + f"== PR DESCRIPTION (also saved to {pr_file}){chr(10)}")
    print(body)
    print("Before opening the PR: fill every TODO and tick the other boxes only once you have confirmed them.")


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run the checks and print a summary."""
    parser = argparse.ArgumentParser(description="Verify a skill inside an agent-marketplace clone.")
    parser.add_argument("--marketplace-repo", type=Path, default=os.environ.get("AGENT_MARKETPLACE_REPO"))
    parser.add_argument("--name", required=True, help="Skill directory name")
    parser.add_argument("--overrides", type=Path, help="Overrides file with smoke_tests and internal_names")
    parser.add_argument("--with", dest="packages", action="append", default=[], help="Package for example runs")
    parser.add_argument("--skill-only", action="store_true", help="Skip repository-wide checks")
    parser.add_argument("--base", default="origin/main", help="Ref for tests that already fail")
    args = parser.parse_args(argv)

    if not args.marketplace_repo:
        parser.error("--marketplace-repo or AGENT_MARKETPLACE_REPO is required")
    repo = Path(args.marketplace_repo).resolve()
    skill = next((p for p in repo.glob(f"skills/*/{args.name}") if p.is_dir()), None)
    if skill is None:
        parser.error(f"no skills/*/{args.name} in {repo}")
    if args.overrides and not args.overrides.is_file():
        parser.error(f"overrides file not found: {args.overrides}")
    overrides = load_overrides(args.overrides) if args.overrides else {}

    print(f"== skill: {args.name}", flush=True)
    results = skill_checks(skill, repo, overrides, args.packages)
    known: list[str] = []
    if not args.skill_only:
        print("== repository", flush=True)
        results += repository_checks(repo, args.base, known)
    failed = results.count(False)
    print(f"== {'ALL CHECKS PASSED' if not failed else f'{failed} CHECK(S) FAILED'} ({len(results)} run)")
    if not failed and not args.skill_only:
        folder = args.overrides.resolve().parent if args.overrides else Path(tempfile.mkdtemp(prefix="skill-pr-"))
        print_publish_steps(repo, skill, known, folder / f"{args.name}.pr.md", args.base)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
