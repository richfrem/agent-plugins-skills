#!/usr/bin/env python3
"""Convert a local APM/authoring-skills skill to bcgov/agent-marketplace format.

Purpose:
    Reads a source skill directory, recommends or applies a bcgov/agent-marketplace
    compliant kebab-case name, strips disallowed frontmatter keys, maps body sections
    into the 7 required SKILL_SPEC.md sections via Jinja2, flattens nested
    resource subdirectories, and writes to temp/converted-skills/<new-skillname>/.

Key Input Dependencies:
    - PyYAML (`yaml`) and Jinja2 (`jinja2`)
    - Template: `assets/templates/marketplace-SKILL.md.jinja`
    - Source skill directory containing `SKILL.md`

Usage Examples:
    python convert_skill.py --source plugins/dev-utils/.apm/skills/syncing-repos --recommend-names
    python convert_skill.py --source plugins/dev-utils/.apm/skills/syncing-repos --name syncing-repos --owner platform-team --tags git,apm

Function Index:
    - normalize_kebab_name(raw_name)
    - recommend_skill_names(raw_name)
    - sanitize_description(desc)
    - extract_sections(body)
    - map_sections(h1_title, summary, sections)
    - copy_and_flatten_resources(src_dir, dst_dir)
    - find_broken_script_paths(dst_dir, link_map)
    - declare_commands(manifest_text, dst_dir)
    - convert_skill(source_dir, target_name, output_dir, owner, tags)
    - main(argv)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader

from adapt_package import adapt_files, apply_capabilities, find_broken_links, load_overrides, source_prefix

SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"
TEMPLATE_NAME = "marketplace-SKILL.md.jinja"
MANIFEST_TEMPLATE_NAME = "bcgov-extension.yaml.jinja"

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
RESOURCE_DIRS: tuple[str, ...] = ("scripts", "references", "assets")
SKIP_NAMES: frozenset[str] = frozenset({"__pycache__", ".pytest_cache", ".DS_Store"})
# Mirrors ALLOWED_SUFFIXES in bcgov/agent-marketplace scripts/marketplace.py.
ALLOWED_SUFFIXES: frozenset[str] = frozenset(
    {".css", ".html", ".js", ".json", ".md", ".py", ".sh", ".toml", ".ts", ".txt", ".yaml", ".yml"}
)

SECTION_ALIASES: dict[str, str] = {
    "use when": "use_when",
    "overview": "use_when",
    "when to use": "use_when",
    "purpose": "use_when",
    "don't use when": "dont_use_when",
    "don\u2019t use when": "dont_use_when",
    "do not use when": "dont_use_when",
    "out of scope": "dont_use_when",
    "workflow": "workflow",
    "modes": "workflow",
    "quick start": "workflow",
    "procedure": "workflow",
    "steps": "workflow",
    "rules": "rules",
    "constraints": "rules",
    "guardrails": "rules",
    "invariants": "rules",
    "examples": "examples",
    "usage": "examples",
    "sample prompts": "examples",
    "edge cases": "edge_cases",
    "troubleshooting": "edge_cases",
    "fallback": "edge_cases",
    "verification": "edge_cases",
    "references": "references",
    "see also": "references",
}

DEFAULT_STUBS: dict[str, str] = {
    "use_when": "- TODO: Describe the specific user triggers and scenarios for this skill.",
    "dont_use_when": "- TODO: List adjacent cases and which skill to route to instead.",
    "workflow": "1. TODO: Add ordered execution steps and tools.",
    "rules": "- TODO: Add non-negotiable rules (Always / Never + Why).",
    "examples": '- TODO: "<user phrasing>" -> <expected action>',
    "edge_cases": "- TODO: Document fallback behavior when inputs or lookups are empty.",
    "references": "- None.",
}


def normalize_kebab_name(raw_name: str) -> str:
    """Normalize an arbitrary string into a valid <=64-char kebab-case skill name.

    Args:
        raw_name: Input skill or directory name.

    Returns:
        Lowercase kebab-case identifier conforming to ^[a-z0-9]+(-[a-z0-9]+)*$.
    """
    cleaned = re.sub(r"[^a-z0-9]+", "-", raw_name.lower()).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    if len(cleaned) > 64:
        cleaned = cleaned[:64].rstrip("-")
    return cleaned or "converted-skill"


def recommend_skill_names(raw_name: str) -> list[str]:
    """Generate up to 3 bcgov/agent-marketplace compliant name recommendations.

    Args:
        raw_name: Original skill name.

    Returns:
        Ordered list of unique kebab-case name candidates (<=64 chars each).
    """
    base = normalize_kebab_name(raw_name)
    candidates = [base]
    if base.endswith("ing") and "-" in base:
        verb_part, rest = base.split("-", 1)
        if len(verb_part) > 4:
            candidates.append(normalize_kebab_name(f"{verb_part[:-3]}-{rest}"))
    if not base.endswith("-helper") and len(base) <= 57:
        candidates.append(f"{base}-skill")
    seen: list[str] = []
    for item in candidates:
        if item and item not in seen:
            seen.append(item)
    return seen[:3]


def sanitize_description(desc: str) -> tuple[str, list[str]]:
    """Strip angle brackets and enforce the 1024-char marketplace limit.

    Args:
        desc: Raw description string from source frontmatter.

    Returns:
        Tuple of (sanitized_description, list_of_warnings).
    """
    warnings: list[str] = []
    clean = " ".join(desc.split())
    if "<" in clean or ">" in clean:
        clean = clean.replace("<", "").replace(">", "")
        warnings.append("Removed '<' / '>' characters from description.")
    if len(clean) > 1024:
        clean = clean[:1021].rstrip() + "..."
        warnings.append("Truncated description to 1024 characters.")
    return clean, warnings


def extract_sections(body: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Extract H1 title, intro summary, and ordered H2 sections from Markdown.

    Args:
        body: Markdown body following YAML frontmatter.

    Returns:
        Tuple of (h1_title, intro_summary, list_of_(heading, content)).
    """
    h1_match = re.search(r"^#\s+(.+?)\s*$", body, re.MULTILINE)
    h1_title = h1_match.group(1).strip() if h1_match else "Converted Skill"

    h2_matches = list(re.finditer(r"^##\s+(.+?)\s*$", body, re.MULTILINE))
    intro_start = h1_match.end() if h1_match else 0
    intro_end = h2_matches[0].start() if h2_matches else len(body)
    summary = body[intro_start:intro_end].strip()

    sections: list[tuple[str, str]] = []
    for idx, match in enumerate(h2_matches):
        heading = match.group(1).strip()
        start = match.end()
        end = h2_matches[idx + 1].start() if idx + 1 < len(h2_matches) else len(body)
        content = body[start:end].strip()
        sections.append((heading, content))
    return h1_title, summary, sections


def map_sections(sections: list[tuple[str, str]]) -> tuple[dict[str, str], list[str]]:
    """Map source H2 sections into the 7 required SKILL_SPEC.md buckets.

    Args:
        sections: Ordered (heading, content) pairs from the source SKILL.md.

    Returns:
        Tuple of (mapped_dict, list_of_stubbed_section_keys).
    """
    buckets: dict[str, list[str]] = {key: [] for key in DEFAULT_STUBS}
    for heading, content in sections:
        if not content or heading.lower() == "contents":
            continue
        target_key = SECTION_ALIASES.get(heading.replace("\u2019", "'").lower(), "workflow")
        if heading.lower() not in SECTION_ALIASES:
            buckets[target_key].append(f"### {heading}\n{content}")
        else:
            buckets[target_key].append(content)

    rendered: dict[str, str] = {}
    stubbed: list[str] = []
    for key, default_text in DEFAULT_STUBS.items():
        if buckets[key]:
            rendered[key] = "\n\n".join(buckets[key])
        else:
            rendered[key] = default_text
            stubbed.append(key)
    return rendered, stubbed


def copy_and_flatten_resources(
    src_dir: Path, dst_dir: Path, exclude: frozenset[str] = frozenset()
) -> dict[str, str]:
    """Copy scripts/, references/, assets/ to dst_dir, flattening nested folders.

    Non-script files with a suffix the marketplace rejects get ".txt" appended.
    Scripts keep their names so the upstream scanner reports unsupported ones.

    Args:
        src_dir: Source skill directory.
        dst_dir: Target output skill directory.

    Returns:
        Mapping of old relative POSIX path to new flattened relative POSIX path.
    """
    link_map: dict[str, str] = {}
    for folder_name in RESOURCE_DIRS:
        src_sub = src_dir / folder_name
        if not src_sub.is_dir():
            continue
        dst_sub = dst_dir / folder_name
        dst_sub.mkdir(parents=True, exist_ok=True)
        items = [
            i for i in sorted(src_sub.rglob("*"))
            if i.is_file()
            and not any(part in SKIP_NAMES for part in i.parts)
            and i.relative_to(src_dir).as_posix() not in exclude
        ]
        names = [i.name for i in items]
        for item in items:
            rel_inside = item.relative_to(src_sub)
            # Keep the plain filename unless two files would collide.
            flat_name = item.name if names.count(item.name) == 1 else "--".join(rel_inside.parts)
            if folder_name != "scripts" and item.suffix.lower() not in ALLOWED_SUFFIXES:
                flat_name += ".txt"
            shutil.copy2(item, dst_sub / flat_name)
            old_rel = f"{folder_name}/{rel_inside.as_posix()}"
            new_rel = f"{folder_name}/{flat_name}"
            if old_rel != new_rel:
                link_map[old_rel] = new_rel
    # Root-level files are not allowed in a package, so requirements move to assets/.
    for name in ("requirements.in", "requirements.txt"):
        if (src_dir / name).is_file() and name not in exclude:
            new_name = name if Path(name).suffix in ALLOWED_SUFFIXES else f"{name}.txt"
            (dst_dir / "assets").mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_dir / name, dst_dir / "assets" / new_name)
            link_map[name] = f"assets/{new_name}"
    return link_map


def find_broken_script_paths(dst_dir: Path, link_map: dict[str, str]) -> list[str]:
    """Report scripts that still name a resource which was moved or renamed.

    Args:
        dst_dir: Converted skill directory.
        link_map: Old to new relative paths from copy_and_flatten_resources.

    Returns:
        One message per (script, moved resource) pair.
    """
    problems: list[str] = []
    for script in sorted((dst_dir / "scripts").glob("*")):
        text = script.read_text(encoding="utf-8", errors="ignore")
        for old_rel, new_rel in link_map.items():
            old_name, new_name = old_rel.rsplit("/", 1)[-1], new_rel.rsplit("/", 1)[-1]
            if old_name != new_name and re.search(rf"(?<![\w-]){re.escape(old_name)}(?![\w.])", text):
                problems.append(
                    f"scripts/{script.name} refers to '{old_name}', now '{new_rel}'; "
                    "flatten/rename it in the source skill and update the script"
                )
    return problems


def declare_commands(manifest_text: str, dst_dir: Path) -> str:
    """List every bundled script filename in capabilities.commands."""
    names = sorted(p.name for p in (dst_dir / "scripts").glob("*") if p.is_file())
    if not names:
        return manifest_text
    block = "  commands:\n" + "".join(f"    - {json.dumps(n)}\n" for n in names)
    return manifest_text.replace("  commands: []\n", block)


def _parse_source_skill(skill_md: Path) -> tuple[dict[str, Any], str]:
    """Read and parse YAML frontmatter and markdown body from source SKILL.md."""
    raw = skill_md.read_text(encoding="utf-8")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", raw, re.DOTALL)
    if not match:
        raise ValueError(f"Source {skill_md} lacks valid YAML frontmatter.")
    fm = yaml.safe_load(match.group(1)) or {}
    if not isinstance(fm, dict):
        raise ValueError(f"Frontmatter in {skill_md} must be a YAML mapping.")
    return {str(k): v for k, v in fm.items()}, match.group(2)


def _find_repo_root(start: Path) -> Path:
    """Locate git repo root, falling back to current working directory."""
    for parent in [start, *start.parents]:
        if (parent / ".git").exists():
            return parent
    return Path.cwd()


def _truncate_text(text: str, limit: int) -> str:
    """Collapse whitespace and truncate text to limit chars."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 3].rstrip() + "..."


def _normalize_maintainers(owner: str | None, maintainers: list[str] | None) -> list[str]:
    """Build valid @handle maintainer list for bcgov-extension.yaml."""
    if maintainers:
        return [m if m.startswith("@") else f"@{m}" for m in maintainers]
    if owner:
        handle = re.sub(r"[^A-Za-z0-9_/-]", "-", owner.lstrip("@")).strip("-")
        return [f"@{handle or 'todo-maintainer'}"]
    return ["@TODO-github-handle"]


def convert_skill(
    source_dir: Path,
    target_name: str | None = None,
    output_dir: Path | None = None,
    owner: str | None = None,
    tags: list[str] | None = None,
    maintainers: list[str] | None = None,
    overrides_path: Path | None = None,
) -> dict[str, Any]:
    """Convert a source skill directory into bcgov/agent-marketplace format.

    Args:
        source_dir: Existing skill directory containing SKILL.md.
        target_name: Optional override for the marketplace skill name.
        output_dir: Optional explicit output directory.
        owner: Optional owner string for frontmatter.
        tags: Optional list of tag strings for frontmatter.

    Returns:
        Summary dictionary describing output path, stripped keys, and stubs.
    """
    source_dir = source_dir.resolve()
    fm, body = _parse_source_skill(source_dir / "SKILL.md")
    chosen_name = normalize_kebab_name(target_name or str(fm.get("name") or source_dir.name))
    repo_root = _find_repo_root(SKILL_ROOT)
    dest_dir = (output_dir or (repo_root / "temp" / "converted-skills" / chosen_name)).resolve()
    if output_dir is None:
        # Only the tool-owned temp location is wiped, so stale files never ship.
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)

    stripped_keys = sorted(k for k in fm if k not in ALLOWED_FRONTMATTER)
    clean_desc, desc_warnings = sanitize_description(str(fm.get("description") or ""))
    h1_title, summary, sections = extract_sections(body)
    mapped, stubbed = map_sections(sections)
    overrides = load_overrides(
        overrides_path or repo_root / "temp" / "converted-skills" / f"{chosen_name}.overrides.yaml"
    )
    for key, value in overrides.get("sections", {}).items():
        if key not in mapped:
            raise ValueError(f"unknown section override '{key}'")
        # Authored text fills a stub, and otherwise adds to (never replaces) source content.
        replace = key in stubbed or (key == "references" and mapped[key] == "- None.")
        mapped[key] = value.strip() if replace else "\n\n".join([mapped[key], value.strip()])
        stubbed = [s for s in stubbed if s != key]
    owner = owner or overrides.get("owner")
    tags = tags if tags is not None else overrides.get("tags")
    maintainers = maintainers or overrides.get("maintainers")
    link_map = copy_and_flatten_resources(
        source_dir, dest_dir, frozenset(overrides.get("exclude", []))
    )

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), keep_trailing_newline=True)
    template = env.get_template(TEMPLATE_NAME)
    rendered = template.render(
        name=chosen_name,
        description=clean_desc,
        owner=owner or fm.get("owner"),
        tags=tags if tags is not None else fm.get("tags"),
        license=fm.get("license"),
        allowed_tools=fm.get("allowed-tools"),
        compatibility=fm.get("compatibility"),
        metadata=fm.get("metadata"),
        title=h1_title,
        summary=summary or clean_desc,
        **mapped,
    )
    (dest_dir / "SKILL.md").write_text(rendered, encoding="utf-8")

    manifest_tpl = env.get_template(MANIFEST_TEMPLATE_NAME)
    manifest_text = manifest_tpl.render(
        name=chosen_name,
        display_name=_truncate_text(h1_title, 80),
        summary=_truncate_text(summary or clean_desc, 280),
        maintainers=_normalize_maintainers(owner or fm.get("owner"), maintainers),
        prerequisites=overrides.get("prerequisites", []),
        environment_variables=overrides.get("environment_variables", []),
    )
    manifest_text = declare_commands(manifest_text, dest_dir)
    (dest_dir / "bcgov-extension.yaml").write_text(manifest_text, encoding="utf-8")

    for target, replacement in overrides.get("replace_files", {}).items():
        dest = (dest_dir / target).resolve()
        if not dest.is_relative_to(dest_dir) or not dest.is_file():
            raise ValueError(f"replace_files target is not a packaged file: {target}")
        shutil.copyfile(replacement, dest)
    apply_capabilities(dest_dir / "bcgov-extension.yaml", overrides.get("capabilities", {}))
    adapt_files(dest_dir, link_map, source_prefix(source_dir), overrides.get("replacements", []))

    return {
        "broken_script_paths": find_broken_script_paths(dest_dir, link_map)
        + find_broken_links(dest_dir),
        "source": str(source_dir),
        "output": str(dest_dir),
        "name": chosen_name,
        "recommended_names": recommend_skill_names(str(fm.get("name") or source_dir.name)),
        "stripped_keys": stripped_keys,
        "flattened_files": link_map,
        "stubbed_sections": stubbed,
        "warnings": desc_warnings,
    }


def _build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Convert a local skill to bcgov/agent-marketplace SKILL_SPEC.md format."
    )
    parser.add_argument("--source", type=Path, required=True, help="Source skill directory.")
    parser.add_argument("--name", help="Target marketplace kebab-case skill name.")
    parser.add_argument("--output", type=Path, help="Override output directory.")
    parser.add_argument("--overrides", type=Path, help="Overrides YAML (see assets/templates).")
    parser.add_argument("--owner", help="Recommended marketplace frontmatter owner.")
    parser.add_argument("--tags", help="Comma-separated marketplace tags.")
    parser.add_argument(
        "--maintainer",
        action="append",
        dest="maintainers",
        help="GitHub @handle maintainer for bcgov-extension.yaml (repeatable).",
    )
    parser.add_argument(
        "--recommend-names",
        action="store_true",
        help="Print recommended marketplace names and exit without writing.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for converting skills to bcgov/agent-marketplace format."""
    args = _build_parser().parse_args(argv)
    source = args.source.resolve()
    if not (source / "SKILL.md").is_file():
        print(f"Error: SKILL.md not found in {source}", file=sys.stderr)
        return 1

    if args.recommend_names:
        fm, _ = _parse_source_skill(source / "SKILL.md")
        recs = recommend_skill_names(str(fm.get("name") or source.name))
        print("Recommended bcgov/agent-marketplace names:")
        for rec in recs:
            print(f"  - {rec}")
        return 0

    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
    summary = convert_skill(source, args.name, args.output, args.owner, tags, args.maintainers, args.overrides)
    print(f"Converted '{summary['name']}' -> {summary['output']}")
    if summary["stripped_keys"]:
        print(f"  Stripped frontmatter keys: {', '.join(summary['stripped_keys'])}")
    if summary["flattened_files"]:
        print(f"  Flattened resources: {len(summary['flattened_files'])}")
    if summary["stubbed_sections"]:
        print(f"  Stubbed sections (fill TODOs): {', '.join(summary['stubbed_sections'])}")
    for warn in summary["warnings"] + summary["broken_script_paths"]:
        print(f"  WARN: {warn}")
    print("Next: copy to <agent-marketplace>/skills/community/<name>/ and publish with publish_to_marketplace.py, which runs every marketplace CI check.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
