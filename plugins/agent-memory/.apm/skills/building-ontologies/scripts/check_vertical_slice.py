#!/usr/bin/env python3
"""
Purpose:
    Evaluate a modeled action's closed-world guards and declared lifecycle
    transition against a separate synthetic ABox JSON fixture. Proves that
    missing required state fails closed and that matching records satisfy the
    modeled conditions.

Key Input Dependencies:
    - PyYAML (`pip install -r requirements.txt`).
    - yaml_loader.py and validate_ontology.py in this folder.

Usage:
    python3 check_vertical_slice.py --ontology ontology.yaml --abox abox.json --action ship_order

Index:
    evaluate_guard                     evaluate one closed-world guard on a record
    evaluate_action_on_record          check lifecycle state and all preconditions
    evaluate_slice                     evaluate an action across all ABox records
    build_parser, main                 command line interface
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from constants import EXIT_ERRORS, EXIT_OK
from validate_ontology import validate
from yaml_loader import load_yaml_file


# Evaluate one closed-world guard against a single ABox record dict.
def evaluate_guard(guard: dict[str, Any], record: dict[str, Any]) -> tuple[bool, str]:
    """Return (passed, reason) for `guard` on `record` (missing data fails closed)."""
    path = guard["path"]
    check = guard["check"]
    present = path in record and record[path] is not None
    count = 1 if present else 0
    val = record.get(path)
    if "min_count" in check and count < check["min_count"]:
        return False, guard.get("message", f"missing required attribute '{path}'")
    if "max_count" in check and count > check["max_count"]:
        return False, guard.get("message", f"attribute '{path}' must be absent")
    if present and "in" in check and val not in check["in"]:
        return False, guard.get("message", f"'{path}' value {val!r} not in {check['in']}")
    if present and "not_in" in check and val in check["not_in"]:
        return False, guard.get("message", f"'{path}' value {val!r} disallowed")
    if present and "pattern" in check and (not isinstance(val, str) or not re.search(check["pattern"], val)):
        return False, guard.get("message", f"'{path}' does not match pattern")
    if present and "min" in check and val < check["min"]:
        return False, guard.get("message", f"'{path}' below min {check['min']}")
    if present and "max" in check and val > check["max"]:
        return False, guard.get("message", f"'{path}' above max {check['max']}")
    return True, "ok"


# Evaluate lifecycle precondition and all guards for one action on one ABox record.
def evaluate_action_on_record(
    action: dict[str, Any],
    guards_by_id: dict[str, dict[str, Any]],
    record: dict[str, Any],
) -> dict[str, Any]:
    """Return structured evaluation outcome for one record."""
    failures: list[dict[str, str]] = []
    expected_from = (action.get("transition") or {}).get("from")
    if expected_from and record.get("lifecycle_state") != expected_from:
        failures.append({"guard": "lifecycle", "reason": f"lifecycle_state is {record.get('lifecycle_state')!r}, expected {expected_from!r}"})
    for gid in action.get("preconditions") or []:
        ok, reason = evaluate_guard(guards_by_id[gid], record)
        if not ok:
            failures.append({"guard": gid, "reason": reason})
    matched = not failures
    return {
        "record_id": record.get("id"),
        "matched": matched,
        "result_label": "Matches the modeled shipping conditions" if matched else "Blocked by modeled guard(s)",
        "failures": failures,
    }


# Evaluate `action_id` across all records in an ABox JSON document.
def evaluate_slice(
    ontology_doc: dict[str, Any],
    abox_doc: dict[str, Any],
    action_id: str,
) -> dict[str, Any]:
    """Validate ontology and evaluate `action_id` across `abox_doc['records']`."""
    report = validate(ontology_doc)
    if report.errors:
        raise ValueError(f"ontology has validation errors: {report.errors}")
    kin = ontology_doc.get("kinetic") or {}
    guards_by_id = {g["id"]: g for g in kin.get("guards") or []}
    actions_by_id = {a["id"]: a for a in kin.get("actions") or []}
    if action_id not in actions_by_id:
        raise ValueError(f"unknown action '{action_id}'")
    action = actions_by_id[action_id]
    results = [
        evaluate_action_on_record(action, guards_by_id, rec)
        for rec in abox_doc.get("records") or []
    ]
    return {"action": action_id, "results": results}


# Build the command line parser.
def build_parser() -> argparse.ArgumentParser:
    """Return CLI argument parser."""
    parser = argparse.ArgumentParser(description="Evaluate modeled action guards against a separate ABox fixture.")
    parser.add_argument("--ontology", required=True, help="ontology YAML file")
    parser.add_argument("--abox", required=True, help="separate ABox JSON file")
    parser.add_argument("--action", required=True, help="action id to evaluate")
    return parser


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Run vertical slice evaluation and print JSON output."""
    args = build_parser().parse_args(argv)
    try:
        ont = load_yaml_file(Path(args.ontology))
        abox = json.loads(Path(args.abox).read_text(encoding="utf-8"))
        out = evaluate_slice(ont, abox, args.action)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return EXIT_ERRORS
    print(json.dumps(out, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
