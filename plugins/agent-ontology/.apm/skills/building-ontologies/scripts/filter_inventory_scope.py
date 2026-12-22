#!/usr/bin/env python3
"""Remove systems that belong to owners (business units, divisions or organizations) outside the area's scope.

The application inventory may list every owner. "Mentioned by other records" lines pull in
systems that only share an acronym or a name with a system in scope. This tool looks each
inventory-derived system up in the inventory, reads its owner code, and drops the ones outside
the allowed list, together with their claims, aliases and descriptions.

A system is dropped only when ALL its evidence comes from inventory sources, it is outside the allowed
owners, and no allowed-owner record lists it as a data partner, dependency or shared component.
A system that a manual or other document also supports is kept and reported for a person to decide.

    python3 filter_inventory_scope.py --area-dir <area> --inventory <app-inventory.json> \
        --source-prefix <inventory-source-id-prefix> --allow-owner <CODE> [--allow-owner <CODE> ...] [--dry-run]

Writes `history/scope-filter.json` (the allowed owners and every dropped node).
Extraction files under `extractions/` are cleaned too, so a later merge does not bring them back.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from workspace import area_file, history_file


# Lower-case letters and digits only, so "AB-WEB" and "ABWEB" compare equal.
def squash(text: str) -> str:
    """Return the text reduced to lower-case letters and digits."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


# The owner code of an inventory record; `ministryCode` is the older field name.
def _owner_code(app: dict[str, Any]) -> str:
    """Return `organization.ownerCode`, else the older `ministryCode`, else "?"."""
    org = app.get("organization") or {}
    return str(org.get("ownerCode") or org.get("ministryCode") or "?")


# Every spelling an inventory record can be known by, mapped to its owner codes.
def owner_index(apps: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Return {squashed name or acronym: {owner codes}}."""
    index: dict[str, set[str]] = {}
    for app in apps:
        code = _owner_code(app)
        names = [app.get("name"), app.get("acronym"), app.get("serviceName")]
        if app.get("acronym") and app.get("name"):
            names.append(f"{app['acronym']} - {app['name']}")
        names += [a for a in (app.get("aliases") or []) if isinstance(a, str)]
        for name in names:
            if name:
                index.setdefault(squash(str(name)), set()).add(code)
                for part in re.split(r"\s+-\s+", str(name)):
                    index.setdefault(squash(part), set()).add(code)
    return index


# Nodes that are only supported by inventory sources, and nodes that also have other support.
def node_support(claims: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Return {node id: set of source ids} over the claims that mention it."""
    support: dict[str, set[str]] = {}
    for claim in claims:
        sources = {ref.get("source_id", "") for ref in claim.get("evidence_refs", []) or []}
        for key in ("subject", "object"):
            support.setdefault(claim[key], set()).update(sources)
    return support


# Names that allowed owners' records themselves list as data partners or dependencies.
def listed_by_allowed(apps: list[dict[str, Any]], allowed: set[str]) -> set[str]:
    """Return squashed names found in the integration lists of apps from allowed owners."""
    listed: set[str] = set()
    for app in apps:
        if _owner_code(app).upper() not in allowed:
            continue
        integ = app.get("integrations") or {}
        for key in ("getsDataFrom", "givesDataTo", "applicationDependencies", "internalDependencies",
                    "externalDependencies", "sharedComponents"):
            for item in integ.get(key) or []:
                if isinstance(item, str):
                    listed.add(squash(item))
                    for part in re.findall(r"\(([^()]+)\)", item):
                        listed.add(squash(part))
    return listed


# Decide per node: drop, keep, or keep-and-report.
def classify(support: dict[str, set[str]], labels: dict[str, set[str]], allowed: set[str],
             index: dict[str, set[str]], listed: set[str], source_prefix: str) -> tuple[dict[str, str], dict[str, str]]:
    """Return (drop, review): nodes to drop, and nodes outside scope that other sources also support.

    `source_prefix` is the start of the source ids that were extracted from the inventory."""
    drop: dict[str, str] = {}
    review: dict[str, str] = {}
    for node, sources in support.items():
        if not node.startswith("resource:"):
            continue
        keys = {squash(node.split(":", 1)[1])} | {squash(a) for a in labels.get(node, set())}
        codes: set[str] = set()
        for key in keys:
            codes |= index.get(key, set())
        if not codes or codes & allowed or keys & listed:
            continue
        text = ",".join(sorted(codes))
        if all(s.startswith(source_prefix) for s in sources):
            drop[node] = text
        else:
            review[node] = text
    return drop, review


# Remove keys for dropped nodes at any depth in a JSON structure.
def prune_keys(obj: Any, drop: set[str]) -> Any:
    """Return obj without dict keys that are dropped node ids."""
    if isinstance(obj, dict):
        return {k: prune_keys(v, drop) for k, v in obj.items() if k not in drop}
    if isinstance(obj, list):
        return [prune_keys(v, drop) for v in obj]
    return obj


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Drop out-of-scope inventory systems and write the scope record."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--source-prefix", required=True, help="start of the source ids extracted from the inventory")
    parser.add_argument("--allow-owner", "--allow-ministry", dest="allow_owner", action="append", required=True,
                        help="owner code to keep; repeatable (--allow-ministry is the old name)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    allowed = {m.upper() for m in args.allow_owner}
    area = args.area_dir
    apps = load(args.inventory)
    apps = apps.get("applications", apps) if isinstance(apps, dict) else apps
    index = owner_index(apps)

    doc = load(area_file(area, "assertions"))
    claims = doc.get("assertions", doc) if isinstance(doc, dict) else doc
    labels: dict[str, set[str]] = {}
    aliases_path = area_file(area, "aliases")
    if aliases_path.exists():
        for node, forms in load(aliases_path).items():
            if isinstance(forms, list):
                labels[node] = {f.get("literal_form", "") for f in forms if isinstance(f, dict)}

    support = node_support(claims)
    allowed_up = {c.upper() for c in allowed}
    listed = listed_by_allowed(apps, allowed_up)
    drop, review = classify(support, labels, allowed_up, {k: {c.upper() for c in v} for k, v in index.items()}, listed, args.source_prefix)
    gone = set(drop)
    kept_claims = [c for c in claims if c["subject"] not in gone and c["object"] not in gone]
    print(f"Allowed owners: {', '.join(sorted(allowed))}")
    print(f"Dropping {len(drop)} systems and {len(claims) - len(kept_claims)} claims")
    for node, codes in sorted(drop.items()):
        print(f"  drop  {node}  [{codes}]")
    for node, codes in sorted(review.items()):
        print(f"  KEEP, also supported by other sources: {node}  [{codes}]  (decide)")
    if args.dry_run:
        return 0

    if isinstance(doc, dict):
        doc["assertions"] = kept_claims
    else:
        doc = kept_claims
    save(area_file(area, "assertions"), doc)
    for name in ("aliases.json", "concept_descriptions.json", "node-kinds.json"):
        path = area_file(area, "aliases") if name == "aliases.json" else area / name
        if path.exists():
            save(path, prune_keys(load(path), gone))
    for path in (area / "extractions").rglob("*.json"):
        data = load(path)
        before = data.get("claims", [])
        after = [c for c in before if c.get("subject") not in gone and c.get("object") not in gone]
        if len(after) != len(before):
            data["claims"] = after
            save(path, data)
    scope = {"allowed_owners": sorted(allowed), "dropped": drop, "kept_for_review": review}
    record = history_file(area, "scope-filter.json")
    record.parent.mkdir(exist_ok=True)
    save(record, scope)
    print(f"Wrote {record}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
