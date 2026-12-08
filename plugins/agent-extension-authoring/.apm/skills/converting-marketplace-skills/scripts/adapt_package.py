#!/usr/bin/env python3
"""Adapt a converted skill package so it stays functional and passes marketplace policy.

Purpose:
    Applies the post-copy rewrites convert_skill.py needs: moved resource paths,
    source-repo path prefixes, shell variables local to a Markdown file, and the
    per-skill choices in the overrides file (owner, tags,
    maintainers, prerequisites, environment_variables, sections, exclude,
    replacements, replace_files).

Key Input Dependencies:
    - PyYAML (`yaml`)

Function Index:
    - load_overrides(path)
    - source_prefix(source_dir)
    - lower_local_shell_vars(text)
    - repoint(text, link_map)
    - adapt_files(dest_dir, link_map, prefix, replacements)
    - find_broken_links(dest_dir)
    - find_identifiers(dest_dir)
    - apply_capabilities(manifest_path, capabilities)
    - find_undeclared_capabilities(dest_dir)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

OVERRIDE_KEYS = frozenset(
    {"owner", "tags", "maintainers", "prerequisites", "environment_variables",
     "sections", "exclude", "replacements", "replace_files", "capabilities",
     "smoke_tests", "internal_names"}
)


def load_overrides(path: Path) -> dict[str, Any]:
    """Read the optional overrides file, rejecting unknown keys."""
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    unknown = sorted(set(data) - OVERRIDE_KEYS)
    if unknown:
        raise ValueError(f"{path}: unknown keys {unknown}")
    # Rewritten files are given relative to the overrides file.
    data["replace_files"] = {
        target: path.parent / source for target, source in data.get("replace_files", {}).items()
    }
    return data


def source_prefix(source_dir: Path) -> str:
    """Return the skill's repo-relative path with a trailing slash, or ''."""
    for parent in source_dir.parents:
        if (parent / ".git").exists():
            return source_dir.relative_to(parent).as_posix() + "/"
    return ""


def lower_local_shell_vars(text: str) -> str:
    """Lowercase $VARS that the same document assigns, so they read as locals."""
    assigned = set(re.findall(r"(?:^|;)[ \t]*([A-Z][A-Z0-9_]*)=", text, re.MULTILINE))
    for name in sorted(assigned, key=len, reverse=True):
        if re.search(rf"\b{name.lower()}\b=|\$\{{?{name.lower()}\b", text):
            continue
        text = re.sub(rf"(\$\{{?){name}\b", rf"\g<1>{name.lower()}", text)
        text = re.sub(rf"((?:^|;)[ \t]*){name}=", rf"\g<1>{name.lower()}=", text, flags=re.MULTILINE)
    return text


def repoint(text: str, link_map: dict[str, str]) -> str:
    """Rewrite references to moved resources in prose, links and script paths."""
    for old, new in sorted(link_map.items(), key=lambda kv: len(kv[0]), reverse=True):
        old_name, new_name = old.rsplit("/", 1)[-1], new.rsplit("/", 1)[-1]
        if "/" in old:
            text = text.replace(old, new)
        else:  # root file moved into a resource folder
            text = text.replace(f"]({old})", f"]({new})")
            text = re.sub(rf"(-r |pip-compile ){re.escape(old)}\b", rf"\g<1>{new}", text)
        if old_name != new_name:
            text = re.sub(rf"([\"']){re.escape(old_name)}([\"'])", rf"\g<1>{new_name}\g<2>", text)
        # Path-object joins such as  "assets" / "templates"
        parts = old.split("/")[:-1]
        if len(parts) > 1:
            joined = r"\s*/\s*".join(rf"[\"']{re.escape(p)}[\"']" for p in parts)
            text = re.sub(joined, f'"{parts[0]}"', text)
    return text


def adapt_files(
    dest_dir: Path, link_map: dict[str, str], prefix: str, replacements: list[dict[str, str]]
) -> None:
    """Apply all text rewrites to every file in the converted package.

    Raises:
        ValueError: If a replacement matches nothing, which means it is stale.
    """
    used: set[int] = set()
    for path in sorted(p for p in dest_dir.rglob("*") if p.is_file()):
        original = path.read_text(encoding="utf-8")
        text = original.replace(prefix, "") if prefix else original
        text = repoint(text, link_map)
        if path.suffix == ".md":
            text = lower_local_shell_vars(text)
        for idx, item in enumerate(replacements):
            if item.get("file") not in (None, path.relative_to(dest_dir).as_posix()):
                continue
            if item["old"] in text:
                if path.suffix == ".py" and chr(10) in item["old"].strip() + item["new"].strip():
                    if not item.get("file"):
                        raise ValueError(f"multi-line code replacement needs a 'file' key: {item['old']!r}")
                used.add(idx)
                text = text.replace(item["old"], item["new"])
        if text != original:
            path.write_text(text, encoding="utf-8", newline="\n")
    stale = [r["old"] for i, r in enumerate(replacements) if i not in used]
    if stale:
        raise ValueError(f"replacements matched nothing: {stale}")


def find_broken_links(dest_dir: Path) -> list[str]:
    """Report relative Markdown links that do not resolve inside the package."""
    problems: list[str] = []
    for doc in sorted(dest_dir.rglob("*.md")):
        if ".tmpl" in doc.name:
            continue
        text = re.sub(r"```.*?```", "", doc.read_text(encoding="utf-8"), flags=re.DOTALL)
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"[a-z]+:|#|\$", target):
                continue
            resolved = (doc.parent / target.split("#")[0]).resolve()
            if not resolved.exists() or not resolved.is_relative_to(dest_dir.resolve()):
                problems.append(f"{doc.relative_to(dest_dir).as_posix()}: broken link '{target}'")
    return problems


IDENTIFIER_PATTERNS = {
    "licence-plate namespace": r"\b[a-z0-9]{6}-(?:dev|test|prod|tools)\b",
    "GUID": r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",
    "private IP": r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
    "user profile path": r"(?:[A-Za-z]:\\Users\\|/home/|/Users/)\w+",
}


def find_identifiers(dest_dir: Path) -> list[str]:
    """List values that may be internal, for a human to confirm before publishing."""
    found: list[str] = []
    for path in sorted(p for p in dest_dir.rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8")
        for label, pattern in IDENTIFIER_PATTERNS.items():
            values = sorted(set(re.findall(pattern, text)))
            if values:
                shown = ", ".join(values[:3])
                found.append(f"check {label} in {path.relative_to(dest_dir).as_posix()}: {shown}")
    return found


CLI_TOOLS = ("az", "terraform", "kubectl", "oc", "gh", "docker", "bicep")


def apply_capabilities(manifest_path: Path, capabilities: dict[str, Any]) -> None:
    """Overwrite declared capability fields; script names are kept in commands.

    Raises:
        ValueError: If a field is not part of the manifest's capabilities.
    """
    if not capabilities:
        return
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    declared = manifest["capabilities"]
    unknown = sorted(set(capabilities) - set(declared))
    if unknown:
        raise ValueError(f"unknown capability fields {unknown}")
    for key, value in capabilities.items():
        if key == "commands":
            value = list(dict.fromkeys([*declared["commands"], *value]))
        declared[key] = value
    manifest_path.write_text(
        yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True, width=1000),
        encoding="utf-8", newline="\n",
    )


def find_undeclared_capabilities(dest_dir: Path) -> list[str]:
    """Hint at tools and hosts scripts use that the manifest omits (the scanner misses them)."""
    manifest = yaml.safe_load((dest_dir / "bcgov-extension.yaml").read_text(encoding="utf-8"))
    declared = manifest["capabilities"]
    code = "".join(p.read_text(encoding="utf-8") for p in sorted(dest_dir.glob("scripts/*")) if p.is_file())
    notes = [
        f"scripts appear to run '{tool}': declare it in capabilities.commands and its hosts in capabilities.network"
        for tool in CLI_TOOLS
        if tool not in declared["commands"]
        and re.search(rf"""(?:\[\s*|which\(\s*)["']{tool}["']|^\s*{tool}\s+\w""", code, re.MULTILINE)
    ]
    hosts = sorted(set(re.findall(r"https?://([A-Za-z0-9.-]+\.[a-z]{2,})", code)) - set(declared["network"]))
    if hosts:
        notes.append(f"scripts mention hosts not in capabilities.network: {', '.join(hosts[:5])}")
    if notes or declared["commands"]:
        notes.append(f"confirm data-classes {declared['data-classes']} and filesystem entries describe real behaviour")
    return notes

