"""Retype, rename or merge concept nodes in an existing knowledge area.

Applies a reviewed `{old_id: new_id}` map (from a domain analysis, see
references/domain-analysis.md) to assertions.json, concept_descriptions.json and
aliases.json. No source is re-ingested, so evidence and review history are kept.

    python3 retype_nodes.py --area-dir <area> --map retype-map.json [--dry-run]

Moving `resource:Approver` to `role:Approver` retypes it. Pointing it at a node that
already exists is an identity merge: it is refused unless each such move is
approved with `--allow-merge OLD_ID`. Changed claims keep their original ids and
a `retyped_from` record of the old subject and object, and every run appends to
`history/retype-ledger.json` in the area. Review outcomes are never touched by this tool;
a person re-checks changed claims. The old id is kept as an exact alias of the
new one, so searches for the old name still land on the right node.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from constants import ALLOWED_CLAIM_NODE_TYPES
from workspace import area_file, history_file


# Read a JSON file, or return the default when it does not exist.
def _load(path: Path, default: Any) -> Any:
    """Load JSON from path, or default if the file is absent."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


# Write JSON with stable formatting.
def _save(path: Path, data: Any) -> None:
    """Write data as indented UTF-8 JSON."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# Reject maps that cannot be applied safely.
def validate_map(mapping: dict[str, str]) -> list[str]:
    """Return problems: bad ids, unknown target types, or chained moves."""
    problems = []
    for old, new in mapping.items():
        for node_id in (old, new):
            if ":" not in node_id or not node_id.split(":", 1)[1]:
                problems.append(f"{node_id!r} is not a type:Name id")
        if new.split(":", 1)[0] not in ALLOWED_CLAIM_NODE_TYPES:
            problems.append(f"{new!r}: type is not one of {sorted(ALLOWED_CLAIM_NODE_TYPES)}")
        if new in mapping:
            problems.append(f"{old!r} -> {new!r} is chained; map {old!r} straight to the final id")
    return problems


# Rewrite subject and object ids; drop claims that become self-edges.
def retype_assertions(assertions: list[dict[str, Any]], mapping: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Return the rewritten claims and counts of changed and dropped ones."""
    kept: list[dict[str, Any]] = []
    stats = {"changed": 0, "dropped_self_edge": 0}
    for claim in assertions:
        subject = mapping.get(claim.get("subject"), claim.get("subject"))
        obj = mapping.get(claim.get("object"), claim.get("object"))
        if subject == obj:
            stats["dropped_self_edge"] += 1
            continue
        if (subject, obj) != (claim.get("subject"), claim.get("object")):
            stats["changed"] += 1
            origin = claim.get("retyped_from") or {"subject": claim.get("subject"), "object": claim.get("object")}
            kept.append({**claim, "subject": subject, "object": obj, "retyped_from": origin})
            continue
        kept.append(claim)
    return kept, stats


# Move descriptions to the new ids; an existing target description wins.
def retype_descriptions(descriptions: dict[str, str], mapping: dict[str, str]) -> dict[str, str]:
    """Return descriptions keyed by the new ids."""
    out: dict[str, str] = {}
    for key, text in descriptions.items():
        out.setdefault(mapping.get(key, key), text)
    for key, text in descriptions.items():
        if key not in mapping:
            out[key] = text
    return out


# Move alias entries to the new ids and keep the old name as an alias.
def retype_aliases(aliases: dict[str, list[Any]], mapping: dict[str, str]) -> dict[str, list[Any]]:
    """Return aliases keyed by the new ids, deduplicated case-insensitively."""
    out: dict[str, list[Any]] = {}
    for key, entries in aliases.items():
        out.setdefault(mapping.get(key, key), []).extend(entries)
    for old, new in mapping.items():
        out.setdefault(new, []).append({"literal_form": old.split(":", 1)[1], "predicate": "exact"})
    for key, entries in out.items():
        seen: set[str] = set()
        unique = []
        for entry in entries:
            form = entry if isinstance(entry, str) else str(entry.get("literal_form", ""))
            if form and form.lower() not in seen and form.lower() != key.split(":", 1)[1].lower():
                seen.add(form.lower())
                unique.append(entry)
        out[key] = unique
    return {k: v for k, v in out.items() if v}


# Find targets that already exist as different nodes: those moves are identity merges.
def find_merges(claims: list[dict[str, Any]], mapping: dict[str, str]) -> list[str]:
    """Return map keys whose target id already appears in a claim."""
    present = {c.get("subject") for c in claims} | {c.get("object") for c in claims}
    return sorted(old for old, new in mapping.items() if new in present)


# Apply the map to one area directory.
def apply_map(area_dir: Path, mapping: dict[str, str], dry_run: bool, allow_merge: set[str] | None = None) -> dict[str, Any]:
    """Rewrite the area files and return a report; refuse unapproved merges."""
    doc = _load(area_file(area_dir, "assertions"), {"schema_version": 1, "assertions": []})
    merges = find_merges(doc.get("assertions", []), mapping)
    unapproved = [m for m in merges if m not in (allow_merge or set())]
    if unapproved:
        return {"ok": False, "unapproved_merges": [f"{m} -> {mapping[m]}" for m in unapproved]}
    claims, stats = retype_assertions(doc.get("assertions", []), mapping)
    descriptions = retype_descriptions(_load(area_dir / "concept_descriptions.json", {}), mapping)
    aliases = retype_aliases(_load(area_file(area_dir, "aliases"), {}), mapping)
    used = {c["subject"] for c in claims} | {c["object"] for c in claims}
    unused = sorted(old for old in mapping if old not in {c.get("subject") for c in doc.get("assertions", [])}
                    and old not in {c.get("object") for c in doc.get("assertions", [])})
    report = {"ok": True, "moves": len(mapping), "merges": merges, "nodes_after": len(used), "not_found_in_claims": unused, **stats}
    if not dry_run:
        doc["assertions"] = claims
        _save(area_file(area_dir, "assertions"), doc)
        _save(area_dir / "concept_descriptions.json", descriptions)
        _save(area_file(area_dir, "aliases"), aliases)
        ledger_path = history_file(area_dir, "retype-ledger.json")
        ledger_path.parent.mkdir(exist_ok=True)
        ledger = _load(ledger_path, [])
        ledger.append({"on": date.today().isoformat(), "map": mapping, "merges": merges, **stats})
        _save(ledger_path, ledger)
    return report


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Parse arguments, validate the map and apply it."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--map", required=True, type=Path, help="JSON object {old_id: new_id}")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allow-merge", action="append", default=[], metavar="OLD_ID",
                        help="approve a move whose target already exists (an identity merge); repeatable")
    args = parser.parse_args(argv)
    mapping = _load(args.map, None)
    if not isinstance(mapping, dict) or not all(isinstance(v, str) for v in mapping.values()):
        print("map must be a JSON object of old id -> new id strings", file=sys.stderr)
        return 2
    problems = validate_map(mapping)
    if problems:
        print(json.dumps({"ok": False, "problems": problems}, indent=2))
        return 1
    report = apply_map(args.area_dir, mapping, args.dry_run, set(args.allow_merge))
    print(json.dumps({"dry_run": args.dry_run, **report}, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
