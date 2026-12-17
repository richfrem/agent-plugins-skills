"""Assign a plain-language kind to every concept so the viewer can tell them apart.

    python3 assign_kinds.py --area-dir <area> [--dry-run]

Reads the concept ids in the area's assertions file and writes `node-kinds.json`:

    {"schema_version": "1.0.0", "kinds": {"resource:OrderService": "application"}, "locked": ["resource:BCeID"]}

Kinds by claim type (see references/domain-analysis.md):
  resource   -> application | platform | interface | manual_topic
  capability -> workflow | step | function | manual_topic
  policy     -> rule | legal | access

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

PLATFORM = re.compile(r"(Oracle|AEM|BCeID|SharePoint|Azure|Dynamics|PowerPlatform|Adobe|Citrix|OpenShift|Kubernetes|Windows|SQL|Network|Server|Database|Keycloak|Gateway)", re.I)
INTERFACE = re.compile(r"(Interface|Integration|Feed|Connector|Exchange|Api|Endpoints?|RestModule|Services?|WebServices?|WS)$|^(Interface)", re.I)
# Technologies a name pattern would miss (ORDS is case-sensitive: "Records" must not match). Checked before INTERFACE so
# a product such as SystinetWebServices stays a platform. Anything else: list the id under `locked` in node-kinds.json.
TECHNOLOGY = re.compile(
    r"(?<![A-Za-z])ORDS|JBoss|WebLogic|Tomcat|NGINX|Splunk|Sysdig|SpringBoot|Quarkus|SiteMinder|Middleware|PLSQL|Systinet"
    r"|^(Java|DotNet|React|VueJS|MuleSoft|MergeBase|ObjStore|ObjectRepository)$"
)
TOPIC = re.compile(r"Topic\d+")
LEGAL = re.compile(r"(Act|Regulation|Directive|Legislation|Statute|Standard|Guardrail)", re.I)
ACCESS = re.compile(r"(Role|Access|Permission|Security|Privilege|Authori[sz]ation)", re.I)


# Propose a kind for one concept id from its type prefix and name.
def propose(node_id: str) -> str | None:
    """Return the kind for `node_id`, or None when its type has no kinds."""
    kind, _, name = node_id.partition(":")
    if kind == "resource":
        if TOPIC.search(name):
            return "manual_topic"
        if TECHNOLOGY.search(name):
            return "platform"
        if INTERFACE.search(name):
            return "interface"
        return "platform" if PLATFORM.search(name) else "application"
    if kind == "capability":
        if TOPIC.search(name):
            return "manual_topic"
        if re.search(r"Step\d+$", name):
            return "step"
        return "workflow" if name.endswith("Procedure") else "function"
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
def assign(assertions: list[dict[str, Any]], current: dict[str, Any]) -> tuple[dict[str, Any], Counter]:
    """Return the updated document and a count of kinds assigned."""
    locked = set(current.get("locked", []))
    kinds = {k: v for k, v in current.get("kinds", {}).items() if k in locked}
    for node_id in sorted(concept_ids(assertions)):
        if node_id in locked:
            continue
        proposed = propose(node_id)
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
    doc, counts = assign(assertions, current)
    if not args.dry_run:
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(dict(counts.most_common())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
