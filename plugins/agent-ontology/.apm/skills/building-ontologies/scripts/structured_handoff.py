#!/usr/bin/env python3
"""
Purpose:
    Validate and import versioned structured handoffs from producer skills into
    a standard building-ontologies area. Producers emit evidence; this script
    owns CQ verification, source-scoped refresh, review preservation and area
    companion writes without modifying ontology.yaml.

Key Input Dependencies:
    - An initialized ontology-area.yaml and its ontology/sources/assertions paths.
    - PyYAML (`requirements.txt`).
    - assertions.py and yaml_loader.py in this folder.

Usage:
    python3 structured_handoff.py validate --manifest <area>/ontology-area.yaml --bundle <bundle.json> [--json]
    python3 structured_handoff.py import --manifest <area>/ontology-area.yaml --bundle <bundle.json> [--dry-run] [--json]

Index:
    HANDOFF_SCHEMA_VERSION      supported structured bundle version
    file_digest                  SHA-256 file binding
    evidence_fingerprint         review-sensitive assertion identity
    logical_key                  matching key for superseded reviewed evidence
    load_bundle                  load a JSON handoff
    area_paths                   resolve manifest companion paths
    known_cqs                    read approved competency-question IDs
    validate_handoff             validate the bundle without writing
    _merge_records               source-scoped upsert and review preservation
    import_handoff               validate and merge a handoff
    build_parser, main           command line entry point
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from assertions import validate_assertions, validate_sources
from workspace import HISTORY_FOLDER, history_file
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

HANDOFF_SCHEMA_VERSION = "1.0.0"
YAML_ERROR = yaml.YAMLError if yaml is not None else ImportError
ALLOWED_RECORD_KINDS = frozenset({"assertion", "derived_node"})
REQUIRED_PRODUCER_FIELDS = ("id", "kind", "version")
REQUIRED_SCOPE_FIELDS = ("system", "revision", "kind")


def file_digest(path: Path) -> str:
    """Return the SHA-256 digest of `path` bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence_fingerprint(assertion: dict[str, Any]) -> str:
    """Return a stable digest of semantic and evidence fields that carry review."""
    excluded = {
        "review",
        "review_state",
        "needs_re_review",
        "stale_evidence_refs",
        "superseded_review",
        "evidence_fingerprint",
        "producer_handoff_id",
    }
    material = {
        key: value
        for key, value in assertion.items()
        if key not in excluded
    }
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def logical_key(assertion: dict[str, Any]) -> tuple[str, str, str, str]:
    """Return the semantic key used to locate a superseded review."""
    return (
        str(assertion.get("subject", "")),
        str(assertion.get("relationship", "")),
        str(assertion.get("object", assertion.get("value", ""))),
        str(assertion.get("authority_role", "")),
    )


def load_bundle(path: Path) -> dict[str, Any]:
    """Return one parsed handoff mapping."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError("handoff bundle must be a JSON object")
    return doc


def area_paths(manifest: Path) -> tuple[dict[str, Path], dict[str, Any]]:
    """Resolve manifest paths relative to the area."""
    area = load_yaml_file(manifest)
    if not isinstance(area, dict) or not isinstance(area.get("paths"), dict):
        raise ValueError("ontology-area manifest needs a paths mapping")
    paths = {key: manifest.parent / value for key, value in area["paths"].items()}
    return paths, area


def known_cqs(paths: dict[str, Path]) -> set[str]:
    """Return competency-question IDs from the area's ontology."""
    ontology = load_yaml_file(paths["ontology"])
    questions = ontology.get("competency_questions") if isinstance(ontology, dict) else None
    if not isinstance(questions, list):
        return set()
    return {
        str(item["id"])
        for item in questions
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }


def _check_strings(value: Any, fields: tuple[str, ...], where: str, problems: list[str]) -> None:
    """Add one problem for each missing or blank required string."""
    if not isinstance(value, dict):
        problems.append(f"{where} must be an object")
        return
    for field in fields:
        if not isinstance(value.get(field), str) or not value[field].strip():
            problems.append(f"{where}.{field} must be a non-empty string")


def validate_handoff(manifest: Path, bundle: dict[str, Any]) -> dict[str, Any]:
    """Return `{ok, problems}` without changing the ontology area."""
    problems: list[str] = []
    if bundle.get("schema_version") != HANDOFF_SCHEMA_VERSION:
        problems.append(
            f"schema_version must be {HANDOFF_SCHEMA_VERSION!r}, "
            f"got {bundle.get('schema_version')!r}"
        )
    _check_strings(bundle.get("producer"), REQUIRED_PRODUCER_FIELDS, "producer", problems)
    _check_strings(bundle.get("scope"), REQUIRED_SCOPE_FIELDS, "scope", problems)
    handoff_id = bundle.get("handoff_id")
    if not isinstance(handoff_id, str) or not handoff_id.strip():
        problems.append("handoff_id must be a non-empty string")

    for key in ("sources", "assertions", "gaps", "override_proposals"):
        if not isinstance(bundle.get(key), list):
            problems.append(f"{key} must be a list")
    descriptions = bundle.get("concept_descriptions")
    if not isinstance(descriptions, dict):
        problems.append("concept_descriptions must be an object")
    aliases = bundle.get("alias_proposals", [])
    if not isinstance(aliases, list):
        problems.append("alias_proposals must be a list")
    else:
        for idx, alias in enumerate(aliases):
            if not isinstance(alias, dict):
                problems.append(f"alias_proposals[{idx}] must be an object")
                continue
            for field in ("canonical_id", "literal_form", "predicate", "source"):
                if not isinstance(alias.get(field), str) or not alias[field].strip():
                    problems.append(f"alias_proposals[{idx}].{field} must be a non-empty string")

    try:
        paths, _manifest_doc = area_paths(manifest)
        cqs = known_cqs(paths)
    except (OSError, ValueError, DuplicateKeyError, ImportError, YAML_ERROR) as exc:
        return {"ok": False, "problems": [f"cannot read area: {exc}"]}

    sources = bundle.get("sources") if isinstance(bundle.get("sources"), list) else []
    tagged_sources: list[dict[str, Any]] = []
    for idx, source in enumerate(sources):
        if not isinstance(source, dict):
            problems.append(f"sources[{idx}] must be an object")
            continue
        tagged_sources.append(dict(source, producer_handoff_id=str(handoff_id or "")))
    source_map, source_errors = validate_sources({"sources": tagged_sources})
    problems.extend(error["message"] for error in source_errors)

    assertions = bundle.get("assertions") if isinstance(bundle.get("assertions"), list) else []
    tagged_assertions: list[dict[str, Any]] = []
    for idx, assertion in enumerate(assertions):
        if not isinstance(assertion, dict):
            problems.append(f"assertions[{idx}] must be an object")
            continue
        record_kind = assertion.get("record_kind")
        if record_kind not in ALLOWED_RECORD_KINDS:
            problems.append(
                f"assertions[{idx}].record_kind must be one of {sorted(ALLOWED_RECORD_KINDS)}; "
                "TBox definitions are not accepted through a producer handoff"
            )
        cq_ids = assertion.get("cq_ids")
        if not isinstance(cq_ids, list) or not cq_ids:
            problems.append(f"assertions[{idx}].cq_ids must be a non-empty list")
        else:
            for cq_id in cq_ids:
                if cq_id not in cqs:
                    problems.append(
                        f"assertions[{idx}]: unknown competency question {cq_id!r}"
                    )
        tagged = dict(assertion, producer_handoff_id=str(handoff_id or ""))
        tagged["evidence_fingerprint"] = evidence_fingerprint(assertion)
        tagged_assertions.append(tagged)

    _enriched, assertion_errors = validate_assertions(
        {"assertions": tagged_assertions}, source_map
    )
    problems.extend(error["message"] for error in assertion_errors)
    return {
        "ok": not problems,
        "problems": problems,
        "counts": {
            "sources": len(sources),
            "assertions": len(assertions),
            "gaps": len(bundle.get("gaps") or []),
            "override_proposals": len(bundle.get("override_proposals") or []),
        },
        "handoff_id": handoff_id,
        "producer": bundle.get("producer"),
        "scope": bundle.get("scope"),
    }


def _read_sources(path: Path) -> dict[str, Any]:
    """Read a normalized sources document."""
    if not path.exists():
        return {"sources": []}
    doc = load_yaml_file(path)
    return doc if isinstance(doc, dict) and isinstance(doc.get("sources"), list) else {"sources": []}


def _read_json(path: Path, fallback: dict[str, Any]) -> dict[str, Any]:
    """Read a JSON object or return a fresh fallback."""
    if not path.exists():
        return dict(fallback)
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, dict) else dict(fallback)


def _merge_records(
    existing: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
    handoff_id: str,
    *,
    assertions: bool,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Return unrelated records plus this handoff's refreshed records."""
    own = [
        item
        for item in existing
        if item.get("producer_handoff_id") == handoff_id
    ]
    retained = [
        item
        for item in existing
        if item.get("producer_handoff_id") != handoff_id
    ]
    preserved = stale = 0
    if assertions:
        own_by_id = {str(item.get("id")): item for item in own}
        own_by_logical: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
        for item in own:
            own_by_logical.setdefault(logical_key(item), []).append(item)
        refreshed: list[dict[str, Any]] = []
        for raw in incoming:
            item = dict(raw, producer_handoff_id=handoff_id)
            item["evidence_fingerprint"] = evidence_fingerprint(raw)
            old = own_by_id.get(str(item.get("id")))
            if old is None:
                candidates = own_by_logical.get(logical_key(item), [])
                old = candidates[0] if len(candidates) == 1 else None
            if old and old.get("review"):
                if old.get("evidence_fingerprint") == item["evidence_fingerprint"] or (
                    not old.get("evidence_fingerprint")
                    and evidence_fingerprint(old) == item["evidence_fingerprint"]
                ):
                    item["review"] = old["review"]
                    preserved += 1
                else:
                    item["superseded_review"] = old["review"]
                    item["needs_re_review"] = True
                    stale += 1
            refreshed.append(item)
        records = retained + refreshed
    else:
        refreshed = [dict(item, producer_handoff_id=handoff_id) for item in incoming]
        records = retained + refreshed
    return records, {
        "preserved_reviews": preserved,
        "staled_reviews": stale,
        "removed_previous": len(own),
        "replaced": len(incoming),
    }


def _write_atomic(path: Path, text: str) -> None:
    """Replace `path` atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def import_handoff(
    manifest: Path,
    bundle: dict[str, Any],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate and merge one producer handoff into a standard ontology area."""
    validation = validate_handoff(manifest, bundle)
    if not validation["ok"]:
        return validation
    paths, _manifest_doc = area_paths(manifest)
    handoff_id = str(bundle["handoff_id"])
    sources_doc = _read_sources(paths["sources"])
    assertions_doc = _read_json(paths["assertions"], {"assertions": []})
    old_assertions = assertions_doc.get("assertions")
    if not isinstance(old_assertions, list):
        return {"ok": False, "problems": ["existing assertions document needs an assertions list"]}
    incoming_source_ids = {str(item.get("id")) for item in bundle["sources"]}
    incoming_assertion_ids = {str(item.get("id")) for item in bundle["assertions"]}
    foreign_source_collisions = sorted(
        str(item.get("id"))
        for item in sources_doc["sources"]
        if item.get("producer_handoff_id") != handoff_id
        and str(item.get("id")) in incoming_source_ids
    )
    foreign_assertion_collisions = sorted(
        str(item.get("id"))
        for item in old_assertions
        if item.get("producer_handoff_id") != handoff_id
        and str(item.get("id")) in incoming_assertion_ids
    )
    collision_problems = []
    if foreign_source_collisions:
        collision_problems.append(f"source ID collision: {foreign_source_collisions}")
    if foreign_assertion_collisions:
        collision_problems.append(f"assertion ID collision: {foreign_assertion_collisions}")
    if collision_problems:
        return {"ok": False, "problems": collision_problems}
    incoming_ids = {str(item.get("id")) for item in bundle["assertions"]}
    incoming_logical = {
        logical_key(item) for item in bundle["assertions"]
    }
    retired: list[dict[str, Any]] = []
    for old in old_assertions:
        if old.get("producer_handoff_id") != handoff_id:
            continue
        old_review = old.get("review") or old.get("superseded_review")
        if (
            old_review
            and str(old.get("id")) not in incoming_ids
            and logical_key(old) not in incoming_logical
        ):
            retired.append({
                "id": old.get("id"),
                "logical_key": list(logical_key(old)),
                "review": old_review,
                "prior_evidence_fingerprint": old.get("evidence_fingerprint"),
                "removed_in_handoff": handoff_id,
            })

    merged_sources, source_stats = _merge_records(
        sources_doc["sources"], bundle["sources"], handoff_id, assertions=False
    )
    merged_assertions, assertion_stats = _merge_records(
        old_assertions, bundle["assertions"], handoff_id, assertions=True
    )
    description_path = paths.get("descriptions", manifest.parent / "concept_descriptions.json")
    existing_descriptions = _read_json(description_path, {})
    added_descriptions = 0
    for concept, description in bundle["concept_descriptions"].items():
        if concept not in existing_descriptions and isinstance(description, str):
            existing_descriptions[concept] = description
            added_descriptions += 1

    report = {
        "ok": True,
        "handoff_id": handoff_id,
        "producer": bundle["producer"],
        "scope": bundle["scope"],
        "dry_run": dry_run,
        "source_stats": source_stats,
        "assertion_stats": assertion_stats,
        "descriptions_added": added_descriptions,
    }
    if dry_run:
        return report

    _write_atomic(
        paths["sources"],
        yaml.safe_dump({"sources": merged_sources}, sort_keys=False, allow_unicode=True, width=1000),
    )
    assertions_doc["assertions"] = merged_assertions
    _write_atomic(
        paths["assertions"],
        json.dumps(assertions_doc, indent=2, ensure_ascii=False) + "\n",
    )
    _write_atomic(
        description_path,
        json.dumps(existing_descriptions, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )
    (manifest.parent / HISTORY_FOLDER).mkdir(exist_ok=True)
    safe_id = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in handoff_id)
    _write_atomic(
        history_file(manifest.parent, f"handoff-gaps-{safe_id}.json"),
        json.dumps(bundle["gaps"], indent=2, ensure_ascii=False) + "\n",
    )
    _write_atomic(
        history_file(manifest.parent, f"handoff-overrides-{safe_id}.proposed.json"),
        json.dumps({"overrides": bundle["override_proposals"]}, indent=2, ensure_ascii=False) + "\n",
    )
    _write_atomic(
        history_file(manifest.parent, f"handoff-aliases-{safe_id}.proposed.json"),
        json.dumps(
            {"aliases": bundle.get("alias_proposals", [])},
            indent=2,
            ensure_ascii=False,
        ) + "\n",
    )
    _write_atomic(
        history_file(manifest.parent, f"handoff-retirements-{safe_id}.json"),
        json.dumps({"retirements": retired}, indent=2, ensure_ascii=False) + "\n",
    )
    report_path = history_file(manifest.parent, f"handoff-report-{safe_id}.json")
    report["bundle_sha256"] = hashlib.sha256(
        json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    _write_atomic(report_path, json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def build_parser() -> argparse.ArgumentParser:
    """Build the structured handoff CLI."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "import"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--manifest", required=True, type=Path)
        cmd.add_argument("--bundle", required=True, type=Path)
        cmd.add_argument("--json", action="store_true")
        if name == "import":
            cmd.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run validate/import; return 0 on success and 1/2 on contract or read errors."""
    args = build_parser().parse_args(argv)
    try:
        bundle = load_bundle(args.bundle)
        result = (
            validate_handoff(args.manifest, bundle)
            if args.command == "validate"
            else import_handoff(args.manifest, bundle, dry_run=args.dry_run)
        )
    except (
        OSError, ValueError, json.JSONDecodeError, DuplicateKeyError, ImportError, YAML_ERROR
    ) as exc:
        print(f"cannot process handoff: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    elif result["ok"]:
        print(
            f"{args.command} ok: {result.get('handoff_id')} "
            f"({result.get('counts', result.get('assertion_stats', {}))})"
        )
    else:
        print("\n".join(result["problems"]), file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
