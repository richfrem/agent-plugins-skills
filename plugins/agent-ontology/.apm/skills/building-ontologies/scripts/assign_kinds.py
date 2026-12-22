"""Assign a plain-language kind to every concept so the viewer can tell them apart.

    python3 assign_kinds.py --area-dir <area> [--dry-run]

Reads the concept ids in the area's assertions file and writes `node-kinds.json`:

    {"schema_version": "1.0.0", "kinds": {"resource:OrderService": "application"}, "locked": ["resource:IdentityHub"]}

Kinds by claim type (see references/domain-analysis.md):
  resource   -> application | platform | interface | manual_topic
  capability -> workflow | step | function | manual_topic
  policy     -> rule | legal | access

Area rules: an optional `kinds` block in ontology-area.yaml runs before the baseline,

    kinds:
      preset: it-systems          # optional, from assets/kind-presets/
      rules:
        - {type: policy, kind: legal, pattern: "Charter$"}

so a non-IT domain sets its own words instead of locking ids one by one.

The rules read only the id, so they are cheap to check and to change. Ids in `locked`
keep the kind a person gave them, so edit the file and list the id there (a script that sets kinds must add the id to
`locked` too, or the next run overwrites it). The export
adds `kind` to each node. Nodes with no kind fall back to their type.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from workflow_gate import area_path
from yaml_loader import load_yaml_file

# Domain-neutral baseline. Product and vendor names live in opt-in presets (assets/kind-presets/).
PLATFORM = re.compile(r"(Platform|Network|Server|Database|Gateway|Cloud|Cluster|Host|Infrastructure|Runtime)", re.I)
INTERFACE = re.compile(r"(Interface|Integration|Feed|Connector|Exchange|Api|Endpoints?|RestModule|Services?|WebServices?|WS)$|^(Interface)", re.I)
TOPIC = re.compile(r"Topic\d+")
LEGAL = re.compile(r"(Act|Regulation|Directive|Legislation|Statute|Standard|Guardrail|Bylaw|Code)$|(Act|Regulation|Directive|Legislation|Statute)", re.I)
ACCESS = re.compile(r"(Role|Access|Permission|Security|Privilege|Authori[sz]ation)", re.I)
PRESET_DIR = Path(__file__).resolve().parent.parent / "assets" / "kind-presets"


# A compiled per-area rule: claim type, kind to give, and id-name pattern.
Rule = tuple[str, str, "re.Pattern[str]"]


# Load the area's kind rules: its own `rules` first, then the named preset's.
def load_rules(kinds_cfg: dict[str, Any] | None) -> list[Rule]:
    """Return compiled rules from an `ontology-area.yaml` `kinds` block ({preset, rules})."""
    cfg = kinds_cfg or {}
    raw = list(cfg.get("rules") or [])
    for name in ([cfg["preset"]] if isinstance(cfg.get("preset"), str) else cfg.get("preset") or []):
        path = PRESET_DIR / f"{name}.json"
        if not path.exists():
            raise ValueError(f"unknown kind preset '{name}' (have: {sorted(p.stem for p in PRESET_DIR.glob('*.json'))})")
        raw += json.loads(path.read_text(encoding="utf-8"))["rules"]
    return [(r["type"], r["kind"], re.compile(r["pattern"])) for r in raw]


# Propose a kind for one concept id from area rules, then the type prefix and name.
def propose(node_id: str, rules: list[Rule] | None = None) -> str | None:
    """Return the kind for `node_id`, or None when its type has no kinds."""
    kind, _, name = node_id.partition(":")
    for rtype, rkind, pattern in rules or []:
        if rtype == kind and pattern.search(name):
            return rkind
    if kind == "resource":
        if TOPIC.search(name):
            return "manual_topic"
        if INTERFACE.search(name):
            return "interface"
        return "platform" if PLATFORM.search(name) else "application"
    if kind == "capability":
        if TOPIC.search(name):
            return "manual_topic"
        if re.search(r"Step\d+$", name):
            return "step"
        return "workflow" if name.endswith(("Procedure", "Process", "Workflow")) else "function"
    if kind == "policy":
        if re.search(r"Rule\d+$", name):
            return "rule"
        if LEGAL.search(name):
            return "legal"
        return "access" if ACCESS.search(name) else "rule"
    return None


# Concept ids that appear in claims.
def concept_ids(assertions: list[dict[str, Any]]) -> set[str]:
    """Return every subject and object id; a claim that states a `value` has no object."""
    return {a[key] for a in assertions for key in ("subject", "object") if key in a}


# Merge new proposals into the existing file, keeping locked entries.
def assign(
    assertions: list[dict[str, Any]], current: dict[str, Any], rules: list[Rule] | None = None
) -> tuple[dict[str, Any], Counter]:
    """Return the updated document and a count of kinds assigned."""
    locked = set(current.get("locked", []))
    kinds = {k: v for k, v in current.get("kinds", {}).items() if k in locked}
    for node_id in sorted(concept_ids(assertions)):
        if node_id in locked:
            continue
        proposed = propose(node_id, rules)
        if proposed:
            kinds[node_id] = proposed
    return {"schema_version": "1.0.0", "kinds": dict(sorted(kinds.items())), "locked": sorted(locked)}, Counter(kinds.values())


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Write node-kinds.json and print the counts."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    assertions = json.loads(area_path(args.area_dir, "@assertions").read_text(encoding="utf-8")).get("assertions", [])
    path = args.area_dir / "node-kinds.json"
    current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    manifest = args.area_dir / "ontology-area.yaml"
    area = load_yaml_file(manifest) if manifest.exists() else {}
    try:
        rules = load_rules(area.get("kinds") if isinstance(area, dict) else None)
    except (ValueError, KeyError, re.error) as exc:
        print(f"kinds: {exc}", file=sys.stderr)
        return 2
    doc, counts = assign(assertions, current, rules)
    if not args.dry_run:
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(dict(counts.most_common())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
