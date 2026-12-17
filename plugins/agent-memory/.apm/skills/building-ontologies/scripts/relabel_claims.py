"""Fix wrong relationship labels in assertions.json (procedure steps, rules and manual topics).

    python3 relabel_claims.py --assertions <assertions.json> [--apply]

Run `audit_relationships.py` first; it reports the smells this script repairs
(see references/relationship-labels.md). Rules:
- `XProcedure requires XProcedureStepN`  becomes `XProcedureStepN part_of XProcedure` (subject and object swapped)
- `policy:...RuleN applies_to capability:...` becomes `constrains`
- manual topic claims (`...TopicN applies_to resource:...`): a topic that is a rule (`policy:`) `constrains`
  the system; a capability topic only `documents` it, marked INFERRED when no confidence is recorded
Topic claims about organizations are left as they are. Ids, excerpts, evidence, recorded confidence and review fields are kept.
Dry run by default; --apply writes the file (back it up first). Repeated triples are counted; the validator accepts them.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

STEP = re.compile(r"Step\d+$")
TOPIC = re.compile(r"Topic\d+")
RULE = re.compile(r"Rule\d+$")


# The part of an id after its type prefix.
def _name(node_id: str) -> str:
    return node_id.split(":", 1)[1] if ":" in node_id else node_id


# Relabel claims in place and return the counts.
def relabel(claims: list[dict[str, Any]]) -> dict[str, int]:
    """Return {"steps", "rules", "topics", "duplicates"} after rewriting `claims` in place."""
    have = {(c["subject"], c["relationship"], c["object"]) for c in claims}
    out = {"steps": 0, "rules": 0, "topics": 0, "duplicates": 0}

    def move(c: dict[str, Any], new: tuple[str, str, str], key: str) -> None:
        if new in have:
            out["duplicates"] += 1
        c["subject"], c["relationship"], c["object"] = new
        have.add(new)
        out[key] += 1

    for c in claims:
        s, r, o = c["subject"], c["relationship"], c["object"]
        if r != "requires" and r != "applies_to":
            continue
        if r == "requires" and STEP.search(_name(o)) and _name(o).startswith(_name(s)):
            move(c, (o, "part_of", s), "steps")
        elif r == "applies_to" and RULE.search(_name(s)) and s.startswith("policy:") and o.startswith("capability:"):
            move(c, (s, "constrains", o), "rules")
        elif r == "applies_to" and TOPIC.search(_name(s)) and o.startswith("resource:") and s.startswith("policy:"):
            move(c, (s, "constrains", o), "topics")
        elif r == "applies_to" and TOPIC.search(_name(s)) and o.startswith("resource:") and s.startswith("capability:"):
            move(c, (s, "documents", o), "topics")
            c.setdefault("confidence", "INFERRED")
    return out


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the counts and, with --apply, write the file."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assertions", required=True, type=Path)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    doc = json.loads(a.assertions.read_text(encoding="utf-8"))
    n = relabel(doc["assertions"])
    print(f"steps relabelled: {n['steps']}; rules relabelled: {n['rules']}; topic claims relabelled: {n['topics']}; "
          f"repeated triples: {n['duplicates']}")
    if a.apply:
        a.assertions.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
