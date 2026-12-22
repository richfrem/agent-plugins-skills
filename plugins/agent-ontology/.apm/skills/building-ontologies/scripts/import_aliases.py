"""Import variant names from a registry into a knowledge area's `aliases.json`.

A name registry (an application inventory, an alias-mapping file, a glossary export) lists each system once with
its full name, acronym and every other spelling seen in documents. This script matches each registry entry to
existing concept nodes and records the spellings as exact aliases, so search and the graph report find a concept
under any of its names. It never creates nodes or assertions.

Registry shapes accepted (JSON): a list of entries, or an object holding the list under `aliases`, `entries`,
`applications` or `systems`. Each entry may use these keys (first present wins):
    canonical name: canonicalName, canonical, name
    acronym:        acronym, abbreviation
    variants:       matchNames, aliases, variants, synonyms (strings, or objects with `name`/`term`/`literal_form`)

An entry matches a node only when the node's name equals the entry's canonical name or acronym (letters and digits,
case ignored). A name claimed by two entries is ambiguous and is reported, not applied. Variants never select a
node; they are only added to it.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from workspace import area_file

CANONICAL_KEYS = ("canonicalName", "canonical", "name")
ACRONYM_KEYS = ("acronym", "abbreviation")
VARIANT_KEYS = ("matchNames", "aliases", "variants", "synonyms")
LIST_KEYS = ("aliases", "entries", "applications", "systems")
NODE_TYPES = frozenset({"resource", "policy", "capability", "initiative", "entity", "organization", "role", "domain"})
MAX_ALIAS_LENGTH = 120
_NOISE_TAIL = re.compile(r"[\s;:,]+$")


# Letters and digits only, lower-case: the comparison key for names.
def compact(text: str) -> str:
    """Return `text` reduced to lower-case letters and digits."""
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


# Collapse whitespace and strip trailing punctuation left by list splitting.
def clean_form(text: Any) -> str:
    """Return a single-line alias string, or an empty string when it is unusable."""
    form = _NOISE_TAIL.sub("", re.sub(r"\s+", " ", str(text or "")).strip())
    return form if 0 < len(form) <= MAX_ALIAS_LENGTH else ""


# Pull the registry entries out of whichever JSON shape was supplied.
def load_entries(path: Path) -> list[dict[str, Any]]:
    """Return the list of entry objects from a registry file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = next((raw[k] for k in LIST_KEYS if isinstance(raw.get(k), list)), [])
    return [e for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []


# First non-empty string among `keys`.
def _first(entry: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


# Every spelling an entry carries, deduplicated in order.
def entry_forms(entry: dict[str, Any]) -> list[str]:
    """Return the canonical name, acronym and variants of one entry as clean strings."""
    raw = [_first(entry, CANONICAL_KEYS), _first(entry, ACRONYM_KEYS)]
    for key in VARIANT_KEYS:
        values = entry.get(key)
        if isinstance(values, list):
            for value in values:
                raw.append(value if isinstance(value, str) else next(
                    (value[k] for k in ("name", "term", "literal_form") if isinstance(value, dict) and value.get(k)), ""))
    forms: list[str] = []
    for item in raw:
        form = clean_form(item)
        if form and form not in forms:
            forms.append(form)
    return forms


# Concept node ids that appear in the area's assertions.
def area_nodes(assertions_path: Path) -> set[str]:
    """Return every concept node id used as a subject or object in `assertions.json`."""
    raw = json.loads(assertions_path.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("assertions", [])
    found: set[str] = set()
    for item in items:
        for end in (item.get("subject"), item.get("object")):
            if isinstance(end, str) and end.split(":", 1)[0] in NODE_TYPES:
                found.add(end)
    return found


# Match entries to nodes and build the alias additions plus a report.
def match_aliases(entries: list[dict[str, Any]], nodes: set[str]) -> tuple[dict[str, set[str]], dict[str, Any]]:
    """Return `({node_id: {alias, ...}}, report)`; ambiguous keys are reported and skipped."""
    by_key: dict[str, list[int]] = {}
    for idx, entry in enumerate(entries):
        for key in {compact(_first(entry, CANONICAL_KEYS)), compact(_first(entry, ACRONYM_KEYS))} - {""}:
            by_key.setdefault(key, []).append(idx)
    result: dict[str, set[str]] = {}
    ambiguous: dict[str, list[str]] = {}
    for node in sorted(nodes):
        key = compact(node.split(":", 1)[1])
        hits = by_key.get(key, [])
        if len(hits) > 1:
            ambiguous[node] = [_first(entries[i], CANONICAL_KEYS) for i in hits]
            continue
        if not hits:
            continue
        forms = entry_forms(entries[hits[0]])
        aliases = {f for f in forms if compact(f) != key}
        if aliases:
            result[node] = aliases
    matched = len(result)
    return result, {"entries": len(entries), "nodes": len(nodes), "nodes_with_aliases": matched,
                    "aliases_added": sum(len(v) for v in result.values()), "ambiguous": ambiguous}


# Union new aliases into an existing aliases.json document, keeping every prior entry.
def merge_into(existing: dict[str, Any], additions: dict[str, set[str]]) -> dict[str, Any]:
    """Return `existing` plus `additions` as exact `{literal_form, predicate}` entries, without duplicates."""
    merged = {k: list(v) for k, v in existing.items() if isinstance(v, list)}
    for node, forms in additions.items():
        entries = merged.setdefault(node, [])
        known = {(e if isinstance(e, str) else e.get("literal_form") or e.get("term") or "").lower() for e in entries}
        for form in sorted(forms):
            if form.lower() not in known:
                entries.append({"literal_form": form, "predicate": "exact"})
                known.add(form.lower())
    return dict(sorted(merged.items()))


# Command-line entry point.
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path, help="knowledge area folder holding assertions.json")
    parser.add_argument("--source", required=True, type=Path, nargs="+", help="one or more registry JSON files")
    parser.add_argument("--dry-run", action="store_true", help="report only; do not write aliases.json")
    args = parser.parse_args(argv)

    assertions = area_file(args.area_dir, "assertions")
    if not assertions.is_file():
        print(f"error: {assertions} not found", file=sys.stderr)
        return 2
    nodes = area_nodes(assertions)
    aliases_path = area_file(args.area_dir, "aliases")
    document = json.loads(aliases_path.read_text(encoding="utf-8")) if aliases_path.is_file() else {}
    reports = []
    for source in args.source:
        additions, report = match_aliases(load_entries(source), nodes)
        document = merge_into(document, additions)
        reports.append({"source": str(source), **report})
    if not args.dry_run:
        aliases_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"aliases_file": str(aliases_path), "written": not args.dry_run, "reports": reports}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
