#!/usr/bin/env python3
"""Audit converted skills against the bcgov/agent-marketplace SKILL_SPEC.md contract.

Purpose:
    Validates one or more skill directories against the bcgov/agent-marketplace
    portable skill specification (frontmatter schema, naming, 7 required sections
    in order, 500-line cap, 1-level-deep resource directories, and optional
    cross-skill duplicate checks).

Key Input Dependencies:
    - PyYAML (`yaml`) for frontmatter parsing
    - Target skill directory containing `SKILL.md`

Usage Examples:
    python audit_marketplace_skill.py temp/converted-skills/my-skill
    python audit_marketplace_skill.py temp/converted-skills --all --json

Function Index:
    - parse_frontmatter(text)
    - strip_code_fences(body)
    - validate_frontmatter(data, skill_dir)
    - validate_body(body)
    - validate_resources(skill_dir)
    - validate_extension_manifest(skill_dir)
    - audit_skill_dir(skill_dir, require_manifest)
    - run_marketplace_gate(marketplace_repo)
    - find_duplicates(records)
    - main(argv)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

REQUIRED_FRONTMATTER: tuple[str, ...] = ("name", "description")
ALLOWED_FRONTMATTER: frozenset[str] = frozenset(
    {
        "name",
        "description",
        "owner",
        "tags",
        "license",
        "allowed-tools",
        "compatibility",
        "metadata",
    }
)
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_NAME_LEN = 64
MAX_DESCRIPTION_LEN = 1024
MAX_SKILL_LINES = 500
REQUIRED_SECTIONS: tuple[str, ...] = (
    "Use When",
    "Don't Use When",
    "Workflow",
    "Rules",
    "Examples",
    "Edge Cases",
    "References",
)
RESOURCE_DIRS: tuple[str, ...] = ("scripts", "references", "assets")
MANIFEST_REQUIRED_KEYS: tuple[str, ...] = (
    "schema-version",
    "id",
    "display-name",
    "summary",
    "publisher",
    "maintainers",
    "support",
    "license",
    "lifecycle",
    "prerequisites",
    "capabilities",
)
MANIFEST_CAPABILITY_KEYS: tuple[str, ...] = (
    "filesystem",
    "network",
    "commands",
    "environment-variables",
    "secret-names",
    "data-classes",
)
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Split a SKILL.md file into its parsed YAML frontmatter, body, and errors.

    Args:
        text: Full UTF-8 contents of a SKILL.md file.

    Returns:
        Tuple of (frontmatter_dict_or_none, markdown_body, error_messages).
    """
    if not text.startswith("---"):
        return None, text, ["missing YAML frontmatter (file must start with '---')"]
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    if not match:
        return None, text, ["frontmatter block is not closed with a second '---'"]
    fm_block, body = match.group(1), match.group(2)
    try:
        data = yaml.safe_load(fm_block)
    except yaml.YAMLError as exc:
        return None, body, [f"frontmatter is not valid YAML: {exc}"]
    if data is None:
        return {}, body, []
    if not isinstance(data, dict):
        return None, body, ["frontmatter must be a mapping of key: value pairs"]
    return {str(k): v for k, v in data.items()}, body, []


def strip_code_fences(body: str) -> str:
    """Blank out fenced code block lines while preserving byte offsets.

    Args:
        body: Markdown body text following the frontmatter.

    Returns:
        Body string with fenced lines replaced by spaces of equal length.
    """
    lines = body.split("\n")
    in_fence = False
    for idx, line in enumerate(lines):
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            lines[idx] = " " * len(line)
        elif in_fence:
            lines[idx] = " " * len(line)
    return "\n".join(lines)


def _content_after(body: str, start: int, heads: list[int]) -> str:
    """Extract stripped content between a heading offset and the next H2."""
    next_head = min((h for h in heads if h > start), default=len(body))
    line_end = body.find("\n", start)
    if line_end == -1 or line_end >= next_head:
        return ""
    return body[line_end + 1 : next_head].strip()


def validate_frontmatter(data: dict[str, Any] | None, skill_dir: Path) -> list[str]:
    """Validate frontmatter keys, types, lengths, and directory name match.

    Args:
        data: Parsed frontmatter mapping, or None if parsing failed.
        skill_dir: Path to the skill directory containing SKILL.md.

    Returns:
        List of validation error strings.
    """
    errors: list[str] = []
    if data is None:
        return errors

    for field in REQUIRED_FRONTMATTER:
        val = data.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(f"frontmatter missing required field '{field}'")

    name = data.get("name")
    if isinstance(name, str) and name.strip():
        clean_name = name.strip()
        if len(clean_name) > MAX_NAME_LEN:
            errors.append(f"frontmatter 'name' exceeds {MAX_NAME_LEN} chars ({len(clean_name)})")
        if not NAME_RE.match(clean_name):
            errors.append("frontmatter 'name' must match ^[a-z0-9]+(-[a-z0-9]+)*$")
        if clean_name != skill_dir.name:
            errors.append(
                f"frontmatter 'name' ({clean_name!r}) does not match directory ({skill_dir.name!r})"
            )

    desc = data.get("description")
    if isinstance(desc, str) and desc.strip():
        clean_desc = desc.strip()
        if len(clean_desc) > MAX_DESCRIPTION_LEN:
            errors.append(
                f"frontmatter 'description' exceeds {MAX_DESCRIPTION_LEN} chars ({len(clean_desc)})"
            )
        if "<" in clean_desc or ">" in clean_desc:
            errors.append("frontmatter 'description' must not contain '<' or '>'")

    for key in data:
        if key not in ALLOWED_FRONTMATTER:
            errors.append(f"frontmatter has disallowed key '{key}'")
    return errors


def validate_body(body: str) -> list[str]:
    """Validate H1 title, presence/order, and non-emptiness of required sections.

    Args:
        body: Markdown body text following the YAML frontmatter.

    Returns:
        List of validation error strings.
    """
    errors: list[str] = []
    if not body.strip():
        return ["body is empty — must contain H1 title and required sections"]

    scan_body = strip_code_fences(body)
    if not re.search(r"^#\s+(.+?)\s*$", scan_body, re.MULTILINE):
        errors.append("missing H1 title line '# <Skill Name>'")

    sections = [
        (m.start(), m.group(1).strip())
        for m in re.finditer(r"^##\s+(.+?)\s*$", scan_body, re.MULTILINE)
    ]
    starts = [pos for pos, _ in sections]
    norm = lambda s: s.replace("\u2019", "'").lower()
    present = {norm(title): pos for pos, title in sections}
    req_order = [norm(req) for req in REQUIRED_SECTIONS]

    for req in REQUIRED_SECTIONS:
        if norm(req) not in present:
            errors.append(f"missing required section '## {req}'")

    for pos, title in sections:
        if norm(title) in req_order and not _content_after(body, pos, starts):
            errors.append(f"section '## {title}' is empty")

    present_order = [norm(title) for _, title in sections if norm(title) in req_order]
    expected_present = [r for r in req_order if r in present_order]
    if present_order != expected_present:
        errors.append("required '## ' sections are out of spec order")
    return errors


def validate_resources(skill_dir: Path) -> list[str]:
    """Ensure scripts/, references/, and assets/ contain no nested subdirectories.

    Args:
        skill_dir: Path to the skill directory.

    Returns:
        List of validation error strings for nested subdirectories.
    """
    errors: list[str] = []
    for folder_name in RESOURCE_DIRS:
        folder = skill_dir / folder_name
        if not folder.is_dir():
            continue
        for child in sorted(folder.iterdir()):
            if child.is_dir():
                errors.append(
                    f"nested directory '{folder_name}/{child.name}/' is disallowed (must be 1 level deep)"
                )
    return errors


def validate_extension_manifest(skill_dir: Path) -> tuple[list[str], list[str]]:
    """Validate bcgov-extension.yaml against bcgov-extension-v1alpha1 rules.

    Args:
        skill_dir: Path to the skill directory.

    Returns:
        Tuple of (errors, warnings).
    """
    manifest_path = skill_dir / "bcgov-extension.yaml"
    if not manifest_path.is_file():
        return [], ["missing bcgov-extension.yaml (required for bcgov/agent-marketplace PRs)"]
    try:
        data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return [f"bcgov-extension.yaml is invalid YAML: {exc}"], []
    if not isinstance(data, dict):
        return ["bcgov-extension.yaml must be a YAML mapping"], []

    errors: list[str] = []
    warnings: list[str] = []
    for key in MANIFEST_REQUIRED_KEYS:
        if key not in data:
            errors.append(f"bcgov-extension.yaml missing required key '{key}'")
    if data.get("schema-version") != "bcgov-extension/v1alpha1":
        errors.append("bcgov-extension.yaml 'schema-version' must be 'bcgov-extension/v1alpha1'")
    if data.get("id") != f"bcgov-public/{skill_dir.name}":
        errors.append(f"bcgov-extension.yaml 'id' must be 'bcgov-public/{skill_dir.name}'")
    if data.get("license") != "Apache-2.0":
        errors.append("bcgov-extension.yaml 'license' must be 'Apache-2.0'")
    if data.get("publisher") != "Province of British Columbia":
        errors.append("bcgov-extension.yaml 'publisher' must be 'Province of British Columbia'")
    caps = data.get("capabilities")
    if isinstance(caps, dict):
        for ckey in MANIFEST_CAPABILITY_KEYS:
            if ckey not in caps:
                errors.append(f"bcgov-extension.yaml capabilities missing '{ckey}'")
    if "TODO" in manifest_path.read_text(encoding="utf-8"):
        warnings.append("bcgov-extension.yaml still contains TODO placeholders")
    return errors, warnings


def audit_skill_dir(skill_dir: Path, require_manifest: bool = False) -> dict[str, Any]:
    """Run all marketplace spec checks against a single skill directory.

    Args:
        skill_dir: Path to the skill directory.

    Returns:
        Result dictionary with path, valid boolean, errors, and metadata.
    """
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return {
            "path": str(skill_dir),
            "valid": False,
            "errors": ["missing SKILL.md"],
            "warnings": [],
        }

    text = skill_md.read_text(encoding="utf-8")
    data, body, errors = parse_frontmatter(text)
    errors.extend(validate_frontmatter(data, skill_dir))
    errors.extend(validate_body(body))
    line_count = len(text.splitlines())
    if line_count > MAX_SKILL_LINES:
        errors.append(f"SKILL.md is {line_count} lines (max {MAX_SKILL_LINES})")
    errors.extend(validate_resources(skill_dir))

    warnings: list[str] = []
    manifest_errors, manifest_warnings = validate_extension_manifest(skill_dir)
    if require_manifest and any("missing bcgov-extension.yaml" in w for w in manifest_warnings):
        errors.append("missing bcgov-extension.yaml")
    else:
        warnings.extend(manifest_warnings)
    errors.extend(manifest_errors)

    if data and "owner" not in data:
        warnings.append("recommended frontmatter field 'owner' is missing")
    if data and "tags" not in data:
        warnings.append("recommended frontmatter field 'tags' is missing")
    if "TODO:" in body:
        warnings.append("SKILL.md still contains TODO: placeholders to fill in")

    return {
        "path": str(skill_dir),
        "name": data.get("name") if isinstance(data, dict) else None,
        "description": data.get("description") if isinstance(data, dict) else None,
        "lines": line_count,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# The checks bcgov/agent-marketplace CI runs on a pull request (.github/workflows/pr.yml).
CI_STEPS = (
    ("generate catalog", ["uv", "run", "python", "scripts/marketplace.py", "generate"]),
    ("build documentation", ["bash", "docs/build.sh"]),
    ("format check", ["uv", "run", "ruff", "format", "--check", "."]),
    ("lint", ["uv", "run", "ruff", "check", "."]),
    ("tests", ["uv", "run", "pytest", "-q", "tests/"]),
    ("security policy tests", ["uv", "run", "pytest", "-q", "tests/security-policy/"]),
    ("workflow yaml", ["uv", "run", "yamllint", ".github/workflows"]),
    ("skill spec", ["uv", "run", "python", "scripts/validate_skill.py", "--all"]),
    ("security policy", ["uv", "run", "python", "scripts/marketplace.py", "check"]),
    ("marketplace records", ["uv", "run", "python", "scripts/marketplace.py", "validate"]),
)


def find_executable(name: str) -> str:
    """Resolve a command, preferring Git's bash over the WSL launcher on Windows."""
    if name == "bash" and os.name == "nt":
        git = shutil.which("git")
        if git:
            git_bash = Path(git).resolve().parent.parent / "bin" / "bash.exe"
            if git_bash.is_file():
                return str(git_bash)
    return shutil.which(name) or name


def _run_in_repo(command: list[str], repo: Path) -> subprocess.CompletedProcess[str]:
    """Run one command inside the marketplace clone with UTF-8 output."""
    return subprocess.run(
        [find_executable(command[0]), *command[1:]],
        cwd=str(repo),
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def failed_tests(output: str) -> set[str]:
    """Return the test ids pytest reported as failed."""
    return {line.split()[1] for line in output.splitlines() if line.startswith("FAILED ")}


def baseline_test_failures(marketplace_repo: Path) -> set[str]:
    """Tests that already fail before the package is copied (e.g. Windows-only failures)."""
    print("RUN   baseline tests, before copying ...", file=sys.stderr, flush=True)
    return failed_tests(_run_in_repo(dict(CI_STEPS)["tests"], marketplace_repo).stdout)


def check_script_style(skill_dir: Path, marketplace_repo: Path, fix: bool = False) -> tuple[bool, str]:
    """Format-check and lint a package's Python scripts with the marketplace's ruff settings.

    Args:
        skill_dir: Converted package directory.
        marketplace_repo: Clone whose ``pyproject.toml`` holds the rules.
        fix: Rewrite what ruff can fix (only for a generated copy, never a source skill).

    Returns:
        Tuple of (passed, findings). Passes when the package has no Python scripts.
    """
    scripts = skill_dir.resolve() / "scripts"
    if not any(scripts.glob("*.py")):
        return True, ""
    base = ["uv", "run", "--project", str(marketplace_repo), "ruff"]
    config = ["--config", str(marketplace_repo / "pyproject.toml"), "--no-cache", str(scripts)]
    steps = (
        [["format"], ["check", "--fix", "--output-format", "concise"]]
        if fix
        else [["format", "--check"], ["check", "--output-format", "concise"]]
    )
    findings = []
    for args in steps:
        proc = _run_in_repo([*base, *args, *config], marketplace_repo)
        if proc.returncode != 0:
            findings.append((proc.stdout + proc.stderr).strip())
    return not findings, chr(10).join(findings)


def run_marketplace_gate(
    marketplace_repo: Path, known_failures: set[str] | None = None
) -> tuple[bool, list[str]]:
    """Run every check the marketplace CI runs and report all results.

    Args:
        marketplace_repo: Path to local bcgov/agent-marketplace repository.
        known_failures: Test ids that failed before the change; they do not fail the gate.

    Returns:
        Tuple of (passed, output_lines). Generated files still have to be committed:
        CI fails when ``catalog``, ``docs`` or ``.github/CODEOWNERS`` differ.
    """
    passed = True
    logs: list[str] = []
    for label, command in CI_STEPS:
        print(f"RUN   {label} ...", file=sys.stderr, flush=True)
        proc = _run_in_repo(command, marketplace_repo)
        ok = proc.returncode == 0
        note = ""
        if not ok and label == "tests":
            failures = failed_tests(proc.stdout)
            if failures and failures <= (known_failures or set()):
                ok, note = True, f" ({len(failures)} also fail without this change)"
        logs.append(f"{'PASS' if ok else 'FAIL'}  {label}{note}: {' '.join(command)}")
        if not ok:
            passed = False
            logs.append(chr(10).join((proc.stdout + proc.stderr).strip().splitlines()[-15:]))
    return passed, logs


def find_duplicates(records: list[dict[str, Any]]) -> list[str]:
    """Detect duplicate skill names or descriptions across multiple audited skills.

    Args:
        records: List of result dictionaries returned by audit_skill_dir.

    Returns:
        List of duplicate-error strings.
    """
    errors: list[str] = []
    seen_names: dict[str, str] = {}
    seen_descs: dict[str, str] = {}
    for rec in records:
        name = rec.get("name")
        desc = rec.get("description")
        path = rec["path"]
        if isinstance(name, str) and name:
            if name in seen_names:
                errors.append(f"duplicate name '{name}' in {path} and {seen_names[name]}")
            seen_names[name] = path
        if isinstance(desc, str) and desc:
            norm_desc = " ".join(desc.split()).lower()
            if norm_desc in seen_descs:
                errors.append(f"duplicate description in {path} and {seen_descs[norm_desc]}")
            seen_descs[norm_desc] = path
    return errors


def _build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Audit skill directory against bcgov/agent-marketplace SKILL_SPEC.md."
    )
    parser.add_argument("target", type=Path, help="Skill directory or parent root with --all.")
    parser.add_argument("--all", action="store_true", help="Audit all skill subdirectories.")
    parser.add_argument("--json", action="store_true", help="Emit JSON report.")
    parser.add_argument(
        "--require-manifest",
        action="store_true",
        help="Fail if bcgov-extension.yaml is missing.",
    )
    parser.add_argument(
        "--marketplace-repo",
        type=Path,
        help="Optional bcgov/agent-marketplace clone to run upstream skill/marketplace validators.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning 0 when all audited skills pass, 1 otherwise."""
    args = _build_parser().parse_args(argv)
    target = args.target.resolve()
    if not target.exists():
        print(f"Error: target does not exist: {target}", file=sys.stderr)
        return 1

    skill_dirs = (
        sorted(p.parent for p in target.rglob("SKILL.md"))
        if args.all
        else [target]
    )
    if not skill_dirs:
        print(f"Error: no SKILL.md found under {target}", file=sys.stderr)
        return 1

    results = [audit_skill_dir(d, require_manifest=args.require_manifest) for d in skill_dirs]
    if args.marketplace_repo:
        for result, skill_dir in zip(results, skill_dirs):
            style_ok, findings = check_script_style(skill_dir, args.marketplace_repo.resolve())
            if not style_ok:
                result["valid"] = False
                result["errors"].append(f"scripts fail marketplace format or lint:{chr(10)}{findings}")
    dup_errors = find_duplicates(results) if len(results) > 1 else []
    gate_ok, gate_logs = (True, [])
    if args.marketplace_repo:
        gate_ok, gate_logs = run_marketplace_gate(args.marketplace_repo.resolve())
    all_valid = all(r["valid"] for r in results) and not dup_errors and gate_ok

    if args.json:
        print(
            json.dumps(
                {
                    "valid": all_valid,
                    "results": results,
                    "duplicates": dup_errors,
                    "marketplace_gate": gate_logs,
                },
                indent=2,
            )
        )
    else:
        for res in results:
            status = "PASS" if res["valid"] else "FAIL"
            print(f"[{status}] {res['path']} ({res.get('lines', 0)} lines)")
            for err in res["errors"]:
                print(f"  ERROR: {err}")
            for warn in res["warnings"]:
                print(f"  WARN:  {warn}")
        for err in dup_errors:
            print(f"  ERROR: {err}")
        for line in gate_logs:
            print(line)
    return 0 if all_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
