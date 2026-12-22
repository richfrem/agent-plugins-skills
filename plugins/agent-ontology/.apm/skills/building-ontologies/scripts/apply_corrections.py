"""Apply human corrections (facts you know that no source says) to a knowledge area.

    python3 apply_corrections.py --area-dir <area> [--file corrections.json] [--dry-run]
    python3 apply_corrections.py --area-dir <area> add --node resource:OPS --statement "OPS is the Order Payment Service, a module of OrderService." \
        --full-name "Order Payment Service" --rel part_of:resource:OrderService --by "A. Reviewer"

`add` writes the entry to corrections.json (next COR-nnn id) and applies it in one step.
Add `--rename-from OLD_ID` to rename a node first; the old name becomes an alias.

`corrections.json` is the one place a person records a fact:

    {"schema_version": "1.0.0", "corrections": [{
      "id": "COR-001", "node": "resource:OPS",
      "statement": "OPS is the Order Payment Service, a module of OrderService.",
      "full_name": "Order Payment Service",
      "description": "optional definition shown in the viewer",
      "aliases": ["optional other names"],
      "relationships": [{"relationship": "part_of", "object": "resource:OrderService"}],
      "provided_by": "A. Reviewer", "date": "2026-12-10"}]}

The script updates `aliases.json` (full_name and aliases, exact), and
`concept_descriptions.json` (description). Relationships become claims with
authority_role `human_override` and established_by `human_authored`, evidenced by
the `statement`, which it writes to `corrections-statements.md` and registers as
source `SRC-CORRECTIONS`. Re-running replaces its own claims (ids `ASN-COR-*`) and
touches nothing else. It never sets a review outcome. Re-run validate and export after.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from constants import ALLOWED_CLAIM_NODE_TYPES, ASSERTION_RELATIONSHIPS
from workspace import area_file

SOURCE_ID = "SRC-CORRECTIONS"
STATEMENTS = "corrections-statements.md"


# Read JSON, or return the default when the file is absent.
def _load(path: Path, default: Any) -> Any:
    """Load JSON from path, or default if absent."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


# Write JSON with stable formatting.
def _save(path: Path, data: Any) -> None:
    """Write data as indented UTF-8 JSON."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# Return problems that would make a correction unsafe to apply.
def validate(corrections: list[dict[str, Any]]) -> list[str]:
    """Check ids, node ids, statements and relationships."""
    problems: list[str] = []
    seen: set[str] = set()
    for i, cor in enumerate(corrections):
        where = f"corrections[{i}]"
        if not cor.get("id") or cor["id"] in seen:
            problems.append(f"{where}: needs a unique id")
        seen.add(str(cor.get("id")))
        node = str(cor.get("node", ""))
        if ":" not in node:
            problems.append(f"{where}: node must look like type:Name")
        if not str(cor.get("statement", "")).strip():
            problems.append(f"{where}: statement is required (it is the evidence)")
        for rel in cor.get("relationships", []) or []:
            if rel.get("relationship") not in ASSERTION_RELATIONSHIPS:
                problems.append(f"{where}: unknown relationship {rel.get('relationship')!r}")
            target = str(rel.get("object", ""))
            if ":" not in target or target.split(":", 1)[0] not in ALLOWED_CLAIM_NODE_TYPES:
                problems.append(f"{where}: object {target!r} must be a type:Name id of an allowed type")
    return problems


# Competency questions to attach: those of existing claims on the node, else the most common ones.
def _cq_ids(claims: list[dict[str, Any]], node: str) -> list[str]:
    """Return cq_ids for a new claim."""
    near = Counter(c for a in claims if node in (a["subject"], a["object"]) for c in a.get("cq_ids", []))
    pool = near or Counter(c for a in claims for c in a.get("cq_ids", []))
    return [pool.most_common(1)[0][0]] if pool else []


# Add one alias if the node does not already carry it.
def _add_alias(aliases: dict[str, list[Any]], node: str, text: str) -> bool:
    """Return True when an exact alias was added."""
    entries = aliases.setdefault(node, [])
    have = {(e["literal_form"] if isinstance(e, dict) else e).lower() for e in entries}
    if text.lower() in have:
        return False
    entries.append({"literal_form": text, "predicate": "exact"})
    return True


# Apply all corrections to the area files.
def apply(area: Path, corrections: list[dict[str, Any]], dry_run: bool = False) -> dict[str, int]:
    """Update aliases, descriptions, statements, source and claims; return counts."""
    aliases = _load(area_file(area, "aliases"), {})
    descriptions = _load(area / "concept_descriptions.json", {})
    doc = _load(area_file(area, "assertions"), {"schema_version": "1.0.0", "assertions": []})
    claims = [a for a in doc["assertions"] if not a["id"].startswith("ASN-COR-")]
    stats = {"aliases": 0, "descriptions": 0, "claims": 0}
    lines = ["# Human corrections", "", "Facts supplied by a person. Source: corrections.json.", ""]
    new_claims: list[dict[str, Any]] = []
    for cor in corrections:
        node = cor["node"]
        for text in [cor.get("full_name"), *(cor.get("aliases") or [])]:
            if text and _add_alias(aliases, node, text):
                stats["aliases"] += 1
        if cor.get("description") and descriptions.get(node) != cor["description"]:
            descriptions[node] = cor["description"]
            stats["descriptions"] += 1
        line = " ".join(str(cor["statement"]).split())
        lines.append(f"- {line} ({cor.get('provided_by', 'unknown')}, {cor.get('date', 'undated')}; {cor['id']})")
        for n, rel in enumerate(cor.get("relationships") or [], start=1):
            new_claims.append({
                "id": f"ASN-COR-{cor['id']}-{n:02d}", "subject": node, "relationship": rel["relationship"],
                "object": rel["object"], "established_by": "human_authored", "authority_role": "human_override",
                "cq_ids": _cq_ids(claims, node), "excerpt_text": line,
            })
    body = "\n".join(lines) + "\n"
    revision = "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:12].upper()
    for claim in new_claims:
        excerpt = claim.pop("excerpt_text")
        claim["evidence_refs"] = [{"source_id": SOURCE_ID, "revision": revision, "excerpt": excerpt}]
    stats["claims"] = len(new_claims)
    if dry_run:
        return stats
    (area / STATEMENTS).write_text(body, encoding="utf-8")
    doc["assertions"] = claims + new_claims
    _save(area_file(area, "assertions"), doc)
    _save(area_file(area, "aliases"), aliases)
    _save(area / "concept_descriptions.json", descriptions)
    sources_path = area_file(area, "sources")
    sources_doc = yaml.safe_load(sources_path.read_text(encoding="utf-8")) or {"sources": []}
    sources = [s for s in sources_doc["sources"] if s["id"] != SOURCE_ID]
    if new_claims:
        sources.append({
            "id": SOURCE_ID, "title": "Human corrections", "kind": "doc", "locator": STATEMENTS, "revision": revision,
            "export_classification": "internal", "summary": "Facts supplied by a person that the manuals do not state, such as full names and module membership.",
        })
    sources_doc["sources"] = sources
    sources_path.write_text(yaml.safe_dump(sources_doc, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    return stats


# Build a correction from CLI flags; return the updated document and the new entry (nothing is saved).
def build_correction(path: Path, args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (corrections document with the new entry appended, the entry)."""
    doc = _load(path, {"schema_version": "1.0.0", "corrections": []})
    nums = [int(c["id"].rsplit("-", 1)[-1]) for c in doc["corrections"] if c["id"].rsplit("-", 1)[-1].isdigit()]
    node = args.node
    cor: dict[str, Any] = {"id": f"COR-{max(nums, default=0) + 1:03d}", "node": node, "statement": args.statement}
    for key, val in (("full_name", args.full_name), ("description", args.description)):
        if val:
            cor[key] = val
    if args.alias:
        cor["aliases"] = args.alias
    if args.rel:
        cor["relationships"] = [{"relationship": r.split(":", 1)[0], "object": r.split(":", 1)[1]} for r in args.rel]
    cor["provided_by"] = args.by
    cor["date"] = args.date or date.today().isoformat()
    doc["corrections"].append(cor)
    return doc, cor


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Apply corrections.json, or add one first with the `add` subcommand."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--file", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    sub = parser.add_subparsers(dest="cmd")
    add = sub.add_parser("add", help="record one fact and apply it")
    add.add_argument("--node", required=True, help="type:Name id the fact is about (after any --rename)")
    add.add_argument("--statement", required=True, help="the fact in one sentence; it becomes the evidence")
    add.add_argument("--full-name")
    add.add_argument("--description")
    add.add_argument("--alias", action="append", help="repeatable")
    add.add_argument("--rel", action="append", metavar="REL:type:Name", help="for example part_of:resource:OrderService; repeatable")
    add.add_argument("--rename-from", metavar="OLD_ID", help="first rename OLD_ID to --node (keeps claims, old name becomes an alias)")
    add.add_argument("--by", default="user")
    add.add_argument("--date")
    args = parser.parse_args(argv)
    path = args.file or args.area_dir / "corrections.json"
    if args.cmd == "add":
        doc, cor = build_correction(path, args)
        problems = validate([cor])
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 2
        if args.rename_from:
            import retype_nodes
            with tempfile.TemporaryDirectory() as tmp:
                map_path = Path(tmp) / "map.json"
                map_path.write_text(json.dumps({args.rename_from: args.node}), encoding="utf-8")
                if retype_nodes.main(["--area-dir", str(args.area_dir), "--map", str(map_path)]):
                    return 2
        _save(path, doc)
    corrections = _load(path, {}).get("corrections", [])
    problems = validate(corrections)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    print(json.dumps(apply(args.area_dir, corrections, args.dry_run)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
