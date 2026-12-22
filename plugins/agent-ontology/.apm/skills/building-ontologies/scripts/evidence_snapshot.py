"""Purpose: Preserve revision-bound source facts alongside reviewed ontology claims.
Key Input Dependencies: structured handoff, producer record and field profile.
Usage: python3 scripts/evidence_snapshot.py --help
Index: digest, identities, reference_edges, edges, walk, project, place, restore, compare,
       check_area, ingest, read,
       run, main.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from structured_handoff import area_paths, evidence_fingerprint, import_handoff
from workspace import history_file
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

Row = dict[str, object]


# Source producers use canonical compact JSON to identify a revision.
def digest(value: object) -> str:
    """Hash JSON with sorted object keys and ordered array entries."""
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Resolve identifiers within their immediate parent rather than across systems.
def identities(items: list[dict]) -> set[str]:
    """Reject missing or duplicate local keys, including unreferenced duplicates."""
    ids = set()
    for item in items:
        identity = item.get("id")
        if not isinstance(identity, str) or not identity or identity in ids:
            raise ValueError("missing or duplicate local identity")
        ids.add(identity)
    return ids


# Local references retain their parent scope and are never joined by label.
def reference_edges(parent: dict, entries: list, field: str, profile: dict, path: list) -> list[dict]:
    """Check ID lists and preserve direction, uncertainty and the original citation."""
    output = []
    for key, target in profile.get("references", {}).items():
        if key.rpartition(".")[0] != field:
            continue
        allowed = identities(parent.get(target, []))
        identities(entries)
        local = key.rsplit(".", 1)[-1]
        for i, item in enumerate(entries):
            if not isinstance(item.get(local, []), list):
                raise ValueError(f"expected references array at {path + [i, local]}")
            for j, ref in enumerate(item.get(local, [])):
                if ref not in allowed:
                    raise ValueError(f"dangling reference at {path + [i, local, j]}")
                output.append({"subject": item["id"], "predicate": profile["fields"][key],
                               "object": ref, "collection": target, "cite": item.get(profile.get("citations")),
                               "qualifier": item.get(profile.get("qualifier")), "context": path[:-1],
                               "path": path + [i, local, j]})
    return output


# Two encodings are supported: explicit triples and local ID arrays on a subject.
def edges(parent: dict, entries: list, field: str, profile: dict,
          path: list) -> list[dict]:
    """Preserve native predicates and check references before the area is touched."""
    output = []
    if field in profile.get("identity_collections", []):
        identities(entries)
    rule = profile.get("relations", {}).get(field)
    if rule:
        allowed = identities(parent.get(rule["collection"], []))
        for i, item in enumerate(entries):
            src, dst = item[rule["source"]], item[rule["target"]]
            if src not in allowed or dst not in allowed:
                raise ValueError(f"dangling endpoint at {path + [i]}")
            output.append({"subject": src, "predicate": item[rule["predicate"]], "object": dst,
                           "path": path + [i], "cite": item.get(profile.get("citations")),
                               "qualifier": item.get(profile.get("qualifier")), "context": path[:-1]})
    output.extend(reference_edges(parent, entries, field, profile, path))
    return output


# Never encode a populated JSON object as an opaque literal.
def walk(value: object, path: list, field: str, profile: dict, result: dict,
         cite: str | None = None, dynamic: bool = False, qualifier: str | None = None) -> None:
    """Emit one addressable fact per scalar or empty container with inherited evidence."""
    if isinstance(value, dict) and value:
        cite = value.get(profile.get("citations"), cite)
        qualifier = value.get(profile.get("qualifier"), qualifier)
        for name, child in sorted(value.items()):
            key = field if dynamic else ".".join(filter(None, [field, name]))
            if key not in profile["fields"] or (not dynamic and "." in name):
                raise ValueError(f"unmapped field at {path + [name]}")
            if isinstance(child, list) and not dynamic:
                result["links"].extend(edges(value, child, key, profile, path + [name]))
            walk(child, path + [name], key, profile, result, cite, dynamic or key in profile.get("dynamic", []), qualifier)
    elif isinstance(value, list) and value:
        for i, child in enumerate(value):
            walk(child, path + [i], field, profile, result, cite, dynamic, qualifier)
    else:
        result["facts"].append({"path": path, "field": field, "predicate": profile["fields"][field],
                                "value": value, "cite": cite, "qualifier": qualifier})


# Evidence snapshots stay outside the assertion vocabulary and approval lifecycle.
def project(record: dict, profile: dict) -> dict:
    """Build a typed source projection with independent revision and mapping fingerprints."""
    if not record or not isinstance(profile.get("fields"), dict):
        raise ValueError("expected a nonempty record and field mapping")
    if any(not isinstance(v, str) or not v.strip() for v in profile["fields"].values()):
        raise ValueError("invalid field predicate")
    result = {"revision": digest(record), "mapping": digest(profile),
              "scope": {key: record[key] for key in profile.get("scope", [])},
              "facts": [], "links": []}
    walk(record, [], "", profile, result)
    return result


# Create containers only in the order written by the deterministic traversal.
def place(cursor: dict | list, key: int | str, value: object, leaf: bool) -> object:
    """Reject missing indices, duplicate leaves and scalar/container conflicts."""
    if isinstance(cursor, list):
        if type(key) is not int or key < 0 or key > len(cursor) or (leaf and key < len(cursor)):
            raise ValueError("invalid array position")
        if key == len(cursor):
            cursor.append(value)
    elif isinstance(cursor, dict) and isinstance(key, str):
        if leaf and key in cursor:
            raise ValueError("duplicate property")
        cursor.setdefault(key, value)
    else:
        raise ValueError("invalid path")
    return cursor[key]


# Each key is a string and each array position is an integer, including nested maps.
def restore(snapshot: dict) -> dict:
    """Reconstruct JSON solely from facts and reject ambiguous or incomplete paths."""
    root = {}
    for fact in snapshot["facts"]:
        path = fact["path"]
        cursor = root
        for i, key in enumerate(path):
            leaf = i == len(path) - 1
            value = fact["value"] if leaf else ([] if isinstance(path[i + 1], int) else {})
            cursor = place(cursor, key, value, leaf)
    if digest(root) != snapshot["revision"]:
        raise ValueError("reconstruction does not match the record revision")
    return root


# Compare predicate and citation as well as the original field value and direction.
def compare(record: dict, profile: dict, snapshot: dict) -> list[str]:
    """List missing, changed and unexpected facts or links by source path."""
    expected = project(record, profile)
    problems = [key for key in ("revision", "mapping", "scope") if expected[key] != snapshot.get(key)]
    for group in ("facts", "links"):
        wanted = {tuple(row["path"]): digest(row) for row in expected[group]}
        for row in snapshot[group]:
            path = tuple(row["path"])
            if wanted.pop(path, None) != digest(row):
                problems.append(f"changed or extra {group} {path}")
        problems.extend(f"missing {group} {path}" for path in wanted)
    if not problems:
        restore(snapshot)
    return problems


# Check the actual receiver files, including identity proposals that await review.
def check_area(manifest: Path, bundle: dict) -> list[str]:
    """Compare the latest producer import while allowing independent human reviews."""
    paths, _ = area_paths(manifest)
    owner = bundle["handoff_id"]
    problems = []
    claims = read(paths["assertions"])["assertions"]
    expected = sorted(evidence_fingerprint(c) for c in bundle["assertions"])
    received = sorted(evidence_fingerprint(c) for c in claims if c.get("producer_handoff_id") == owner)
    if expected != received:
        problems.append("assertions")
    sources = load_yaml_file(paths["sources"])["sources"]
    expected_sources = [dict(s, producer_handoff_id=owner) for s in bundle["sources"]]
    if [s for s in sources if s.get("producer_handoff_id") == owner] != expected_sources:
        problems.append("sources")
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in owner)
    for section, field in (("aliases", "alias_proposals"), ("overrides", "override_proposals")):
        path = history_file(manifest.parent, f"handoff-{section}-{safe}.proposed.json")
        if read(path)[section] != bundle.get(field, []):
            problems.append(field)
    gaps = history_file(manifest.parent, f"handoff-gaps-{safe}.json")
    if json.loads(gaps.read_text(encoding="utf-8")) != bundle["gaps"]:
        problems.append("gaps")
    if read(history_file(manifest.parent, f"handoff-report-{safe}.json"))["bundle_sha256"] != digest(bundle):
        problems.append("bundle_sha256")
    return problems


# Use the existing importer for all claims, their authority and review retention.
def ingest(manifest: Path, bundle: dict, record: dict, profile: dict, dry_run: bool) -> dict:
    """Require source parity and retain a separate immutable snapshot per handoff revision."""
    snapshot = project(record, profile)
    if bundle["scope"]["revision"] != snapshot["revision"]:
        raise ValueError("record revision differs from the producer handoff")
    for key, value in snapshot["scope"].items():
        if bundle["scope"].get(key) != value:
            raise ValueError(f"scope mismatch: {key}")
    restore(snapshot)
    snapshot["handoff_id"] = bundle["handoff_id"]
    snapshot["bundle_sha256"] = digest(bundle)
    target = history_file(manifest.parent, f"evidence-{digest(snapshot)}.json")
    if target.exists() and read(target) != snapshot:
        raise ValueError("existing snapshot content mismatch")
    result = import_handoff(manifest, bundle, dry_run=dry_run)
    if not result["ok"]:
        return result
    if not dry_run and not target.exists():
        target.parent.mkdir(exist_ok=True)
        with target.open("x", encoding="utf-8") as stream:
            json.dump(snapshot, stream, indent=2, sort_keys=True)
            stream.write("\n")
    if not dry_run:
        problems = compare(record, profile, read(target)) + check_area(manifest, bundle)
        if problems:
            raise ValueError(f"persisted evidence failed verification: {problems}")
    return {**result, "snapshot": target.relative_to(manifest.parent).as_posix(), "facts": len(snapshot["facts"]), "links": len(snapshot["links"])}


# Require named JSON documents at the file boundary.
def read(path: Path) -> dict:
    """Reject top-level arrays and primitive inputs with a file-specific message."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected object in {path}")
    return data


# Queries only select evidence and never infer or apply ontology claims.
def run(args: argparse.Namespace) -> dict:
    """Dispatch import, comparison, reconstruction or predicate lookup."""
    if args.command == "import":
        return ingest(args.manifest, read(args.bundle), read(args.record), read(args.profile), args.dry_run)
    snapshot = read(args.snapshot)
    if digest(snapshot) != args.snapshot.stem.removeprefix("evidence-"):
        raise ValueError("snapshot content does not match its filename")
    if args.command == "check":
        problems = compare(read(args.record), read(args.profile), snapshot)
        if args.manifest:
            bundle = read(args.bundle)
            if digest(bundle) != snapshot["bundle_sha256"]:
                problems.append("snapshot bundle mismatch")
            problems.extend(check_area(args.manifest, bundle))
        return {"ok": not problems, "problems": problems}
    record = restore(snapshot)
    if args.command == "restore":
        return record
    return {"scope": snapshot["scope"], "revision": snapshot["revision"],
            **{k: [row for row in snapshot[k] if row["predicate"] == args.predicate]
               for k in ("facts", "links")}}


# All output except the importer goes to stdout.
def main() -> int:
    """Exit one for failed comparisons and two for invalid inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("import", "check", "restore", "query"):
        cmd = commands.add_parser(name)
        if name in ("import", "check"):
            cmd.add_argument("--record", type=Path, required=True)
            cmd.add_argument("--profile", type=Path, required=True)
        if name == "import":
            cmd.add_argument("--manifest", type=Path, required=True)
            cmd.add_argument("--bundle", type=Path, required=True)
            cmd.add_argument("--dry-run", action="store_true")
        else:
            cmd.add_argument("--snapshot", type=Path, required=True)
        if name == "check":
            cmd.add_argument("--manifest", type=Path)
            cmd.add_argument("--bundle", type=Path)
        if name == "query":
            cmd.add_argument("--predicate", required=True)
    args = parser.parse_args()
    if args.command == "check" and bool(args.manifest) != bool(args.bundle):
        parser.error("provide both --manifest and --bundle for the latest area check")
    try:
        result = run(args)
        print(json.dumps(result, sort_keys=True, indent=2))
        return int(args.command in ("import", "check") and not result["ok"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError, DuplicateKeyError, yaml.YAMLError) as error:
        print(f"Cannot process evidence: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
