"""
Cowork Skill & Plugin Auditor
=============================

Purpose:
    Deterministically audit a Copilot Cowork skill folder or ``appPackage/``
    plugin directory against Cowork file limits, YAML frontmatter rules,
    supported extensions, link integrity, manifest schema, and icon sizes.

Key Input Dependencies:
    - ``cowork_constants.py`` in the same ``scripts/`` directory.

Key Functions:
    - parse_frontmatter: Extract YAML frontmatter keys from ``SKILL.md``.
    - audit_skill: Audit a single Cowork skill directory.
    - audit_plugin: Audit an ``appPackage/`` plugin directory and its skills.
    - audit_target: Auto-detect skill vs. plugin and return a structured report.
    - main: CLI entry point returning exit code 0 (pass), 1 (fail), or 2 (bad input).

Output:
    Human-readable report or JSON envelope to stdout.
"""

import argparse
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cowork_constants as cc  # noqa: E402

_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_LOCAL_USER_PATH_RE = re.compile(r"(/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|C:[\\/]+Users[\\/]+[A-Za-z0-9._-]+)")
_DETERMINISM_SIGNAL_RE = re.compile(
    r"\b(generate|create|build|validate|check|parse|extract|count|format|render)\s+"
    r"(json|yaml|html|xml|csv|xlsx|docx|pdf|manifest|schema|template|report|diagram)\b",
    re.IGNORECASE,
)
_KV_RE = re.compile(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$")


def _add_finding(
    findings: List[Dict[str, str]],
    severity: str,
    rule: str,
    path: str,
    message: str,
) -> None:
    """Append a structured finding to the findings list."""
    findings.append({
        "severity": severity,
        "rule": rule,
        "path": path,
        "message": message,
    })


def parse_frontmatter(text: str) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
    """Parse simple key-value YAML frontmatter from SKILL.md text.

    Args:
        text: Full UTF-8 contents of ``SKILL.md``.

    Returns:
        Tuple of (parsed key-value dict or None, error message or None).
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "Missing opening '---' YAML frontmatter delimiter."

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, "Missing closing '---' YAML frontmatter delimiter."

    data: Dict[str, str] = {}
    current_key: Optional[str] = None
    for raw_line in lines[1:end_idx]:
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        if raw_line.startswith((" ", "\t")) and current_key is not None:
            data[current_key] = (data[current_key] + " " + raw_line.strip()).strip()
            continue
        match = _KV_RE.match(raw_line)
        if not match:
            return None, f"Invalid YAML frontmatter line: {raw_line}"
        key, val = match.group(1), match.group(2).strip()
        if val in (">-", "|", ">", "|-"):
            val = ""
        elif (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        elif ": " in val:
            return None, f"Unquoted ': ' in YAML value for '{key}'; wrap in quotes."
        data[key] = val
        current_key = key

    return data, None


def _check_markdown_links(md_path: Path, skill_root: Path, findings: List[Dict[str, str]]) -> None:
    """Verify relative Markdown links resolve to existing files inside skill_root."""
    text = md_path.read_text(encoding="utf-8", errors="replace")
    in_fence = False
    for line_no, line in enumerate(text.splitlines(), start=1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for _, target in _LINK_RE.findall(_INLINE_CODE_RE.sub("", line)):
            if target.startswith(("#", "http://", "https://", "mailto:")):
                continue
            rel_target = target.split("#", 1)[0]
            if not rel_target:
                continue
            resolved = (md_path.parent / rel_target).resolve()
            try:
                resolved.relative_to(skill_root.resolve())
            except ValueError:
                _add_finding(
                    findings, "error", "links.escape", str(md_path),
                    f"Line {line_no}: link '{target}' escapes skill folder.",
                )
                continue
            if not resolved.exists():
                _add_finding(
                    findings, "error", "links.missing", str(md_path),
                    f"Line {line_no}: broken link '{target}'.",
                )
            elif resolved.is_dir():
                _add_finding(
                    findings, "error", "links.directory", str(md_path),
                    f"Line {line_no}: link '{target}' points to a directory, not a file.",
                )


def _check_file_hygiene(file_path: Path, skill_root: Path, findings: List[Dict[str, str]]) -> None:
    """Check a single file for symlinks, hidden paths, secrets, and local user paths."""
    rel = file_path.relative_to(skill_root)
    if file_path.is_symlink():
        _add_finding(findings, "error", "hygiene.symlink", str(rel), "Symlinks are not allowed.")
    if any(part.startswith(".") for part in rel.parts):
        _add_finding(findings, "error", "hygiene.hidden", str(rel), "Hidden files/folders are not allowed.")
    if file_path.name in cc.SENSITIVE_NAMES or file_path.suffix.lower() in cc.SENSITIVE_SUFFIXES:
        _add_finding(findings, "error", "hygiene.secret", str(rel), "Sensitive credential file is not allowed.")
    if file_path.suffix.lower() in {".md", ".py", ".json", ".txt", ".yaml", ".yml"}:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        match = _LOCAL_USER_PATH_RE.search(content)
        if match:
            _add_finding(
                findings, "error", "hygiene.local-path", str(rel),
                f"Contains non-portable local path '{match.group(1)}'.",
            )


def _collect_companion_files(skill_dir: Path) -> List[Path]:
    """Return all packaged companion files under skill_dir (excluding SKILL.md, evals, tests)."""
    companions: List[Path] = []
    for item in sorted(skill_dir.rglob("*")):
        rel = item.relative_to(skill_dir)
        if any(part in cc.NON_PACKAGE_DIRS or part in cc.IGNORED_DIRS for part in rel.parts):
            continue
        if item.is_dir():
            continue
        if item.name == cc.SKILL_FILE_NAME and len(rel.parts) == 1:
            continue
        if item.suffix.lower() in cc.IGNORED_SUFFIXES:
            continue
        companions.append(item)
    return companions


def _validate_frontmatter(
    skill_dir: Path,
    skill_md: Path,
    strict: bool,
    findings: List[Dict[str, str]],
) -> None:
    """Validate SKILL.md frontmatter and line-count budget."""
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if len(lines) > cc.SKILL_STRICT_MAX_LINES and strict:
        _add_finding(
            findings, "error", "skill.lines", cc.SKILL_FILE_NAME,
            f"SKILL.md has {len(lines)} lines (strict max {cc.SKILL_STRICT_MAX_LINES}).",
        )
    elif len(lines) > cc.SKILL_LEAN_LINES:
        _add_finding(
            findings, "warning", "skill.lines", cc.SKILL_FILE_NAME,
            f"SKILL.md has {len(lines)} lines (recommended <= {cc.SKILL_LEAN_LINES}).",
        )

    fm, err = parse_frontmatter(text)
    if err or fm is None:
        _add_finding(findings, "error", "frontmatter.yaml", cc.SKILL_FILE_NAME, err or "Invalid YAML.")
        return

    name = fm.get("name", "")
    desc = fm.get("description", "")
    if not re.match(cc.SKILL_NAME_PATTERN, name) or len(name) > cc.SKILL_NAME_MAX:
        _add_finding(
            findings, "error", "frontmatter.name", cc.SKILL_FILE_NAME,
            f"Invalid skill name '{name}'; must be kebab-case <= {cc.SKILL_NAME_MAX} chars.",
        )
    elif name != skill_dir.name:
        _add_finding(
            findings, "error", "frontmatter.name-match", cc.SKILL_FILE_NAME,
            f"Frontmatter name '{name}' does not match folder '{skill_dir.name}'.",
        )
    if not desc:
        _add_finding(findings, "error", "frontmatter.description", cc.SKILL_FILE_NAME, "Missing description.")
    elif len(desc) > cc.SKILL_DESCRIPTION_MAX:
        _add_finding(
            findings, "error", "frontmatter.description-len", cc.SKILL_FILE_NAME,
            f"Description is {len(desc)} chars (max {cc.SKILL_DESCRIPTION_MAX}).",
        )


def analyze_determinism(skill_dir: Path, findings: List[Dict[str, str]]) -> List[str]:
    """Scan a skill for non-deterministic prose that could become scripts or templates.

    Args:
        skill_dir: Path to the skill folder.
        findings: Findings list to append optimization warnings to.

    Returns:
        List of human-readable optimization hint strings.
    """
    hints: List[str] = []
    has_scripts = (skill_dir / "scripts").is_dir() and any((skill_dir / "scripts").glob("*.py"))
    has_templates = (skill_dir / "assets" / "templates").is_dir()

    md_files = [skill_dir / cc.SKILL_FILE_NAME]
    refs_dir = skill_dir / "references"
    if refs_dir.is_dir():
        md_files.extend(sorted(refs_dir.glob("*.md")))

    matched_phrases: List[str] = []
    for md_file in md_files:
        if not md_file.is_file():
            continue
        text = md_file.read_text(encoding="utf-8", errors="replace")
        for match in _DETERMINISM_SIGNAL_RE.finditer(text):
            phrase = match.group(0).lower()
            if phrase not in matched_phrases:
                matched_phrases.append(phrase)

    if matched_phrases and not has_scripts:
        msg = f"Prose mentions deterministic tasks ({', '.join(matched_phrases[:5])}) but no scripts/*.py found."
        hints.append(msg)
        _add_finding(findings, "warning", "optimize.missing-script", "scripts/", msg)

    if matched_phrases and not has_templates:
        msg = "Consider extracting repeated output structures into assets/templates/*.txt."
        hints.append(msg)
        _add_finding(findings, "warning", "optimize.missing-templates", "assets/templates/", msg)

    if has_scripts:
        skill_text = (skill_dir / cc.SKILL_FILE_NAME).read_text(encoding="utf-8", errors="replace")
        if "/tmp" not in skill_text:
            msg = "Has scripts/*.py but SKILL.md lacks the Cowork /tmp viewer-copy fallback note."
            hints.append(msg)
            _add_finding(findings, "warning", "optimize.sandbox-fallback", cc.SKILL_FILE_NAME, msg)

    return hints


def audit_skill(skill_dir: Path, strict: bool = False, optimize: bool = False) -> Dict[str, Any]:
    """Audit a single Cowork skill directory.

    Args:
        skill_dir: Path to the skill folder containing ``SKILL.md``.
        strict: Escalate ``SKILL.md`` > 100 lines to an error.

    Returns:
        Structured audit dictionary with ``passed``, ``stats``, and ``findings``.
    """
    findings: List[Dict[str, str]] = []
    skill_md = skill_dir / cc.SKILL_FILE_NAME
    if not skill_md.is_file():
        _add_finding(findings, "error", "skill.missing", cc.SKILL_FILE_NAME, "Missing SKILL.md.")
        return {"target": str(skill_dir), "type": "skill", "passed": False, "findings": findings, "stats": {}}

    _validate_frontmatter(skill_dir, skill_md, strict, findings)
    _check_file_hygiene(skill_md, skill_dir, findings)
    _check_markdown_links(skill_md, skill_dir, findings)

    companions = _collect_companion_files(skill_dir)
    if len(companions) > cc.MAX_COMPANION_FILES:
        _add_finding(
            findings, "error", "cowork.file-limit", ".",
            f"Found {len(companions)} companion files (Cowork max is {cc.MAX_COMPANION_FILES}).",
        )

    total_bytes = skill_md.stat().st_size
    for item in companions:
        rel = str(item.relative_to(skill_dir))
        size = item.stat().st_size
        total_bytes += size
        if size > cc.MAX_COMPANION_FILE_BYTES:
            _add_finding(
                findings, "error", "cowork.file-size", rel,
                f"File is {size} bytes (max {cc.MAX_COMPANION_FILE_BYTES}).",
            )
        if item.suffix.lower() not in cc.SUPPORTED_EXTENSIONS:
            _add_finding(
                findings, "error", "cowork.extension", rel,
                f"Extension '{item.suffix}' is not in Cowork supported extensions.",
            )
        _check_file_hygiene(item, skill_dir, findings)
        if item.suffix.lower() == ".md":
            _check_markdown_links(item, skill_dir, findings)

    if total_bytes > cc.MAX_COMPANION_TOTAL_BYTES:
        _add_finding(
            findings, "error", "cowork.total-size", ".",
            f"Total skill size is {total_bytes} bytes (max {cc.MAX_COMPANION_TOTAL_BYTES}).",
        )

    optimization_hints = analyze_determinism(skill_dir, findings) if optimize else []

    errors = [f for f in findings if f["severity"] == "error"]
    return {
        "target": str(skill_dir),
        "type": "skill",
        "passed": len(errors) == 0,
        "stats": {
            "skill_md_lines": len(skill_md.read_text(encoding="utf-8", errors="replace").splitlines()),
            "companion_files": len(companions),
            "total_bytes": total_bytes,
            "errors": len(errors),
            "warnings": len(findings) - len(errors),
        },
        "optimization_hints": optimization_hints,
        "findings": findings,
    }


def _read_png_dimensions(png_path: Path) -> Optional[Tuple[int, int]]:
    """Read (width, height) from a PNG file's IHDR chunk."""
    data = png_path.read_bytes()
    if len(data) < cc.PNG_MIN_HEADER_LEN or data[:8] != cc.PNG_SIGNATURE or data[12:16] != cc.PNG_IHDR_TYPE:
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _validate_manifest(manifest_path: Path, findings: List[Dict[str, str]]) -> List[str]:
    """Validate M365 manifest.json fields and return declared skill folder paths."""
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _add_finding(findings, "error", "manifest.json", cc.MANIFEST_FILE_NAME, f"Invalid JSON: {exc}")
        return []

    if not re.match(cc.GUID_PATTERN, str(manifest.get("id", ""))):
        _add_finding(findings, "error", "manifest.id", cc.MANIFEST_FILE_NAME, "Manifest 'id' must be a GUID.")
    if not re.match(cc.SEMVER_PATTERN, str(manifest.get("version", ""))):
        _add_finding(findings, "error", "manifest.version", cc.MANIFEST_FILE_NAME, "Manifest 'version' must be X.Y.Z.")
    if not re.match(cc.HEX_COLOR_PATTERN, str(manifest.get("accentColor", ""))):
        _add_finding(findings, "error", "manifest.accentColor", cc.MANIFEST_FILE_NAME, "Invalid #RRGGBB accentColor.")

    dev = manifest.get("developer", {})
    if not dev.get("name") or len(str(dev.get("name", ""))) > cc.DEVELOPER_NAME_MAX:
        _add_finding(findings, "error", "manifest.developer", cc.MANIFEST_FILE_NAME, "Invalid developer.name.")
    for url_key in ("websiteUrl", "privacyUrl", "termsOfUseUrl"):
        if not str(dev.get(url_key, "")).startswith("https://"):
            _add_finding(findings, "error", f"manifest.{url_key}", cc.MANIFEST_FILE_NAME, f"{url_key} must use https://.")

    skills = manifest.get("agentSkills", [])
    if not isinstance(skills, list) or not skills:
        _add_finding(findings, "error", "manifest.agentSkills", cc.MANIFEST_FILE_NAME, "Must declare >= 1 agentSkill.")
        return []
    return [str(entry.get("folder", "")) for entry in skills if isinstance(entry, dict)]


def audit_plugin(package_dir: Path, strict: bool = False, optimize: bool = False) -> Dict[str, Any]:
    """Audit a Cowork appPackage/ directory and all registered skills.

    Args:
        package_dir: Path to ``appPackage/`` containing ``manifest.json``.
        strict: Pass strict line-count mode to skill audits.

    Returns:
        Structured audit dictionary with ``passed``, ``skills``, and ``findings``.
    """
    findings: List[Dict[str, str]] = []
    manifest_path = package_dir / cc.MANIFEST_FILE_NAME
    if not manifest_path.is_file():
        _add_finding(findings, "error", "manifest.missing", cc.MANIFEST_FILE_NAME, "Missing manifest.json.")
        return {"target": str(package_dir), "type": "plugin", "passed": False, "findings": findings, "skills": []}

    for icon_name, expected_dims in cc.ICON_DIMENSIONS.items():
        icon_path = package_dir / icon_name
        if not icon_path.is_file():
            _add_finding(findings, "error", "icon.missing", icon_name, f"Missing required {icon_name}.")
            continue
        dims = _read_png_dimensions(icon_path)
        if dims != expected_dims:
            _add_finding(
                findings, "error", "icon.dimensions", icon_name,
                f"Expected {expected_dims[0]}x{expected_dims[1]} PNG, got {dims}.",
            )

    declared_folders = _validate_manifest(manifest_path, findings)
    skill_reports: List[Dict[str, Any]] = []
    for folder in declared_folders:
        skill_dir = package_dir / folder
        if not skill_dir.is_dir():
            _add_finding(findings, "error", "manifest.skill-missing", folder, f"Missing skill folder '{folder}'.")
            continue
        report = audit_skill(skill_dir, strict=strict, optimize=optimize)
        skill_reports.append(report)
        findings.extend(report["findings"])

    errors = [f for f in findings if f["severity"] == "error"]
    return {
        "target": str(package_dir),
        "type": "plugin",
        "passed": len(errors) == 0,
        "stats": {
            "skills_checked": len(skill_reports),
            "errors": len(errors),
            "warnings": len(findings) - len(errors),
        },
        "skills": skill_reports,
        "findings": findings,
    }


def audit_target(target_path: Path, strict: bool = False, optimize: bool = False) -> Dict[str, Any]:
    """Auto-detect whether target_path is a Cowork plugin or skill and audit it."""
    if (target_path / cc.MANIFEST_FILE_NAME).is_file():
        return audit_plugin(target_path, strict=strict, optimize=optimize)
    if (target_path / cc.SKILL_FILE_NAME).is_file():
        return audit_skill(target_path, strict=strict, optimize=optimize)
    raise ValueError(f"Target is neither a Cowork skill (SKILL.md) nor appPackage (manifest.json): {target_path}")


def main() -> int:
    """CLI entry point for Cowork skill and plugin auditing."""
    parser = argparse.ArgumentParser(description="Audit a Cowork skill or appPackage plugin.")
    parser.add_argument("target", help="Path to skill folder or appPackage/ directory")
    parser.add_argument("--strict", action="store_true", help="Fail if SKILL.md exceeds 100 lines")
    parser.add_argument("--optimize", action="store_true", help="Scan for non-deterministic prose to convert")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"Error: target not found: {target}", file=sys.stderr)
        return 2

    try:
        report = audit_target(target, strict=args.strict, optimize=args.optimize)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["passed"] else "FAIL"
        print(f"[{status}] {report['type']}: {report['target']} ({report['stats']})")
        for finding in report["findings"]:
            print(f"  - {finding['severity'].upper()} [{finding['rule']}] {finding['path']}: {finding['message']}")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
