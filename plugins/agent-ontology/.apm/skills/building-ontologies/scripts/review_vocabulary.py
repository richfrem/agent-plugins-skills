"""Purpose: Review a knowledge area's names, identity candidates and directed verbs.
Key Input Dependencies: area manifest, schema, exported graph, assertions, pending aliases.
Usage: python3 scripts/review_vocabulary.py --manifest AREA
Index: key, records, schema_names, proposed_conflicts, names, noun_inventory,
       direction, verbs, review, read_area, main.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import yaml

from audit_graph import META, load_area
from audit_relationships import (
    CONTRACT,
    audit,
    node_name,
    node_type,
    off_contract,
    smell,
)
from constants import ASSERTION_RELATIONSHIPS, EXIT_OK, EXIT_UNREADABLE
from workspace import HISTORY_FOLDER
from yaml_loader import DuplicateKeyError, load_yaml_file

PROPOSALS = "handoff-aliases-*.proposed.json"

Row = dict[str, object]


# Match spellings for triage only. Never rewrite identity with this key.
def key(text: str) -> str:
    """Compare Unicode spellings independent of case and punctuation."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


# Validate list boundaries before joining the area files.
def records(value: object) -> list[Row]:
    """Reject malformed collections rather than reporting an empty inventory."""
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValueError("expected a list of records")
    return value


# The same spelling in two systems can intentionally mean different things.
def schema_names(semantic: Row) -> tuple[dict[str, Row], list[Row]]:
    """Index schema entities and ambiguous synonyms within each source system."""
    entities = {}
    scopes: dict[tuple[str, str], set[str]] = defaultdict(set)
    for entity in records(semantic.get("entities", [])):
        cid = f"entity:{entity['id']}"
        if cid in entities:
            raise ValueError(f"duplicate schema entity {cid}")
        entities[cid] = entity
        for synonym in records(entity.get("synonyms", [])):
            scopes[str(synonym["system"]), key(str(synonym["term"]))].add(cid)
    conflicts = [{"system": system, "key": name, "ids": sorted(ids)}
                 for (system, name), ids in sorted(scopes.items()) if len(ids) > 1]
    return entities, conflicts


# Pending names can conflict with another proposal or an established label.
def proposed_conflicts(proposals: list[Row], index: dict[str, set[str]]) -> dict[str, list[str]]:
    """Compare exact proposals without changing the active name index."""
    targets: dict[str, set[str]] = defaultdict(set)
    for item in proposals:
        if item["predicate"] == "exact":
            word = key(str(item["literal_form"]))
            targets[word].add(str(item["canonical_id"]))
            targets[word].update(index.get(word, set()))
    return {word: sorted(ids) for word, ids in targets.items() if len(ids) > 1}


# Humanized display titles can differ from the internal identifier.
def names(node: Row) -> tuple[str, list[str]]:
    """Resolve the label and exact aliases used for candidate grouping."""
    title = str(node.get("display_label") or node.get("label") or node_name(str(node["id"])))
    aliases = node.get("aliases") or []
    if not isinstance(aliases, list):
        raise ValueError(f"invalid aliases for {node['id']}")
    return title, aliases


# Keep graph titles, exact aliases, weak hints and pending proposals separate.
def noun_inventory(nodes: list[Row], entities: dict[str, Row], proposals: list[Row]) -> Row:
    """Expose all non-meta nodes by type and flag competing identity candidates."""
    groups: dict[str, dict[str, Row]] = defaultdict(dict)
    index: dict[str, set[str]] = defaultdict(set)
    pending: dict[str, list[Row]] = defaultdict(list)
    technical, mismatch, seen = [], [], set()
    for proposal in proposals:
        pending[str(proposal["canonical_id"])].append(proposal)
    for node in nodes:
        cid, group = str(node["id"]), str(node["type"])
        if group in META:
            continue
        if cid in seen:
            raise ValueError(f"duplicate graph id {cid}")
        seen.add(cid)
        title, aliases = names(node)
        if group == "entity" and cid not in entities:
            mismatch.append(cid)
        if re.search(r"[_:]|[a-z][A-Z]|\d{3,}", title) or title == cid:
            technical.append(cid)
        for literal in [title, node_name(cid), *aliases]:
            if key(str(literal)):
                index[key(str(literal))].add(cid)
        schema = entities.get(cid, {})
        groups[group][cid] = {
            "title": title, "kind": node.get("kind"), "definition": schema.get("definition"),
            "review_state": node.get("review_state"), "schema_review": schema.get("review"),
            "synonyms": schema.get("synonyms", []), "aliases": aliases,
            "weak_aliases": node.get("weak_aliases", []), "proposals": pending.pop(cid, []),
        }
    return {"nouns": groups, "technical_labels": sorted(technical),
            "proposal_conflicts": proposed_conflicts(proposals, index),
            "collisions": {word: sorted(ids) for word, ids in index.items() if len(ids) > 1},
            "schema_only": sorted(set(entities) - seen), "graph_only_entities": sorted(mismatch),
            "unmatched_proposals": [p for rows in pending.values() for p in rows]}


# An unclassified pair has no checklist rule. It has not passed semantic review.
def direction(claim: Row) -> str:
    """Distinguish unsupported verbs, missing contracts and possible reversals."""
    verb = claim["relationship"]
    if verb not in ASSERTION_RELATIONSHIPS:
        return "unknown_verb"
    if verb not in CONTRACT and verb != "part_of":
        return "unclassified"
    if not off_contract(claim):
        return "compatible"
    reverse = dict(claim, subject=claim["object"], object=claim["subject"])
    return "off_contract" if off_contract(reverse) else "check_reverse"


# Keep schema verbs separate from claim predicates and graph plumbing.
def verbs(claims: list[Row], labels: dict[str, str]) -> Row:
    """Show every assertion sentence with direction, source IDs and existing audit advice."""
    grouped: dict[str, list[Row]] = defaultdict(list)
    missing = set()
    for claim in claims:
        if "object" not in claim:
            continue
        src, dst, verb = str(claim["subject"]), str(claim["object"]), str(claim["relationship"])
        missing.update(endpoint for endpoint in (src, dst) if endpoint not in labels)
        grouped[verb].append({
            "id": claim["id"], "subject": src, "object": dst, "types": [node_type(src), node_type(dst)],
            "sentence": f"{labels.get(src, src)} {verb.replace('_', ' ')} {labels.get(dst, dst)}",
            "direction": direction(claim), "advice": smell(claim),
            "source_ids": [ref.get("source_id") for ref in records(claim.get("evidence_refs", []))],
            "authority_role": claim.get("authority_role"), "established_by": claim.get("established_by"),
        })
    return {"verbs": grouped, "missing_endpoints": sorted(missing), "relationship_audit": audit(claims)}


# Reconcile published labels with schema intent and unapproved handoffs.
def review(nodes: list[Row], claims: list[Row], semantic: Row, proposals: list[Row]) -> Row:
    """Build a read-only area inventory without creating aliases or approval records."""
    entities, conflicts = schema_names(semantic)
    schema_verbs: dict[str, list[Row]] = defaultdict(list)
    for rel in records(semantic.get("relationships", [])):
        schema_verbs[str(rel["id"])].append(rel)
    labels = {str(n["id"]): str(n.get("display_label") or n.get("label") or n["id"])
              for n in nodes if n["type"] not in META}
    return {**noun_inventory(nodes, entities, proposals), **verbs(claims, labels),
            "scope_conflicts": conflicts, "schema_verbs": schema_verbs}


# Resolve manifest paths with the same helper as the existing graph audit.
def read_area(manifest: Path) -> Row:
    """Load the area, including all pending structured handoff alias proposals."""
    paths = load_area(manifest)
    config = load_yaml_file(manifest)
    schema = paths["area"] / ((config.get("paths") or {}).get("ontology") or "ontology.yaml")
    semantic = load_yaml_file(schema)["semantic"]
    graph = json.loads(paths["graph"].read_text(encoding="utf-8"))
    claims = json.loads(paths["assertions"].read_text(encoding="utf-8"))
    proposals = []
    for path in sorted([*paths["area"].glob(PROPOSALS), *(paths["area"] / HISTORY_FOLDER).glob(PROPOSALS)]):
        doc = json.loads(path.read_text(encoding="utf-8"))
        proposals.extend({**item, "proposal_file": path.name} for item in records(doc["aliases"]))
    return review(records(graph["nodes"]), records(claims["assertions"]), semantic, proposals)


# Emit JSON to stdout so the caller controls report storage and classification.
def main() -> int:
    """Return a nonzero input error on unreadable areas, without modifying the area."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = read_area(args.manifest)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2, default=str))
    except (DuplicateKeyError, ValueError, TypeError, KeyError, AttributeError, OSError, yaml.YAMLError) as exc:
        print(f"Cannot review vocabulary: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
