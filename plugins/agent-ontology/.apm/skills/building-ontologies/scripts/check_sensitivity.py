"""Check an area's shareable files for sensitive values before export or merge.

    python3 check_sensitivity.py --area-dir <area> [--max-classification internal] [--json]

Scans the files that leave the area (the ontology, concept descriptions, overrides and the
manifest's `viewer.intro`) for two kinds of leak:

1. A reference to a source whose `export_classification` is above the ceiling. Naming a
   restricted source, its locator or its title in shared text is a side channel even when
   no row is quoted.
2. A value that looks like personal or secret data: email address, phone number, 9-digit
   identifier, card number (Luhn-checked), or any `sensitivity.forbidden_patterns` regex
   in ontology-area.yaml.

Offline and read-only. Exit 0 when clean, 1 on findings, 2 when a file cannot be read.
Findings print the file and JSON path, never the matched value.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterator

from constants import CLASSIFICATION_RANK
from workspace import DEFAULT_PATHS, area_file
from yaml_loader import load_yaml_file

BUILTIN_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    "phone": re.compile(r"(?<!\d)(\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"),
    "nine_digit_id": re.compile(
        r"(?<![A-Za-z0-9])\d{3}[ -]?\d{3}[ -]?\d{3}(?![A-Za-z0-9])"
    ),
}
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
SCANNED = ("ontology.yaml", "concept_descriptions.json", "overrides.json")
EXPORT_SUFFIXES = frozenset({".json", ".yaml", ".yml", ".html", ".md", ".txt"})


# True when a digit string passes the Luhn checksum used by card numbers.
def luhn_ok(digits: str) -> bool:
    """Return True for a Luhn-valid number."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


# Yield (json path, string) for every string in a nested document, keys included.
def walk(node: Any, path: str = "$") -> Iterator[tuple[str, str]]:
    """Yield every string value and key with its location."""
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(key, str):
                yield f"{path}.{key}", key
            yield from walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from walk(value, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


# Collect the ids, locators and titles of sources above the classification ceiling.
def restricted_markers(sources: list[dict[str, Any]], ceiling: str) -> dict[str, str]:
    """Return {marker text: source id} for every source ranked above `ceiling`."""
    limit = CLASSIFICATION_RANK[ceiling]
    markers: dict[str, str] = {}
    for src in sources:
        rank = CLASSIFICATION_RANK.get(src.get("export_classification", "restricted"), 2)
        if rank <= limit or not isinstance(src.get("id"), str):
            continue
        for key in ("id", "locator", "title"):
            value = src.get(key)
            if isinstance(value, str) and len(value) >= 4:
                markers[value] = src["id"]
    return markers


# Scan one string; return finding kinds (never the matched text).
def scan_text(text: str, markers: dict[str, str], extra: dict[str, re.Pattern[str]]) -> list[str]:
    """Return the finding kinds found in `text`."""
    found = [f"restricted_source:{sid}" for marker, sid in markers.items()
             if re.search(rf"(?<![\w-]){re.escape(marker)}(?![\w-])", text)]
    found += [name for name, pat in {**BUILTIN_PATTERNS, **extra}.items() if pat.search(text)]
    for match in CARD.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            found.append("card_number")
            break
    return sorted(set(found))


# Scan the shareable files of an area.
def scan_area(
    area: Path,
    ceiling: str = "internal",
    extra_scan_dir: Path | None = None,
) -> list[dict[str, str]]:
    """Return findings as {file, where, kind} dicts."""
    manifest_path = area / "ontology-area.yaml"
    manifest = load_yaml_file(manifest_path) if manifest_path.exists() else {}
    manifest = manifest if isinstance(manifest, dict) else {}
    sources_path = area_file(area, "sources")
    raw_sources = load_yaml_file(sources_path) if sources_path.exists() else []
    if isinstance(raw_sources, dict):
        raw_sources = raw_sources.get("sources", [])
    markers = restricted_markers([s for s in raw_sources or [] if isinstance(s, dict)], ceiling)
    cfg = manifest.get("sensitivity") if isinstance(manifest.get("sensitivity"), dict) else {}
    extra = {f"forbidden_pattern[{i}]": re.compile(p) for i, p in enumerate(cfg.get("forbidden_patterns") or [])}
    docs: list[tuple[str, Any]] = []
    for name in SCANNED:
        key = Path(name).stem
        path = area_file(area, key) if key in DEFAULT_PATHS else area / name
        if path.exists():
            docs.append((name, load_yaml_file(path) if name.endswith(".yaml") else json.loads(path.read_text(encoding="utf-8"))))
    viewer = manifest.get("viewer") if isinstance(manifest.get("viewer"), dict) else {}
    if "intro" in viewer:
        docs.append(("ontology-area.yaml#viewer.intro", viewer["intro"]))
    if extra_scan_dir is not None:
        if not extra_scan_dir.is_dir():
            raise OSError(f"scan directory does not exist: {extra_scan_dir}")
        for path in sorted(extra_scan_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in EXPORT_SUFFIXES:
                continue
            name = path.relative_to(extra_scan_dir).as_posix()
            text = path.read_text(encoding="utf-8")
            if path.suffix.lower() == ".json":
                docs.append((name, json.loads(text)))
            elif path.suffix.lower() in (".yaml", ".yml"):
                docs.append((name, load_yaml_file(path)))
            else:
                docs.append((name, text))
    findings = []
    for name, doc in docs:
        for where, text in walk(doc):
            for kind in scan_text(text, markers, extra):
                findings.append({"file": name, "where": where, "kind": kind})
    return findings


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Print findings and return 0 (clean), 1 (findings) or 2 (unreadable)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--max-classification", default="internal", choices=sorted(CLASSIFICATION_RANK))
    parser.add_argument("--scan-dir", type=Path, help="also scan every staged export artifact below this directory")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        findings = scan_area(args.area_dir, args.max_classification, args.scan_dir)
    except (OSError, ValueError, ImportError, re.error) as exc:
        print(f"cannot scan {args.area_dir}: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"ok": not findings, "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"FLAG {f['file']} {f['where']}: {f['kind']}")
        print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
