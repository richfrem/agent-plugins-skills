"""Propose report perspectives for an area from the concepts it actually has.

    python3 suggest_perspectives.py --manifest <ontology-area.yaml> [--graph <ontology.graph.json>] [--json]

The report's "Perspective" chips are presets for "Types shown". The defaults are domain-neutral, and every area is
different, so the right set comes from the area's own content, not from the skill. This script reports the facts a
person needs to choose them:

  - how many concepts sit in each type family (counts only; it reads ids and types, never meaning);
  - which default perspectives are empty in this area (the report hides them anyway);
  - which perspective holds a large share of all concepts, a sign it should be split by the area's own domains.

It then prints a `viewer:` block to paste into ontology-area.yaml. The labels in that block are the neutral defaults
on purpose: rename them in the area's own words, taken from its competency questions and most-connected concepts, and
confirm them with the area's owner. Run it again after each ingest wave. Nothing here is written to disk.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

META_TYPES = {"competency_question", "assertion", "source"}

# Mirrors scripts/viewer/src/config.js (a test keeps the two in step).
TYPE_FAMILY = {
    "resource": "resource", "capability": "capability", "action": "capability", "policy": "policy", "guard": "policy",
    "initiative": "initiative", "domain": "area", "external_subject": "initiative", "entity": "schema",
    "attribute": "schema", "relationship": "schema", "organization": "actor", "role": "actor", "metric": "schema",
    "axiom": "schema", "source": "source", "assertion": "assertion",
}
KIND_FAMILY = {
    "application": "application", "platform": "platform", "interface": "interface", "workflow": "workflow",
    "step": "step", "function": "function", "manual_topic": "topic", "rule": "rule", "legal": "legal", "access": "access",
}
DEFAULT_PERSPECTIVES = [
    ("systems", "Systems and tools", ["resource", "application", "platform", "interface"]),
    ("work", "Workflows and steps", ["capability", "workflow", "step", "function", "topic"]),
    ("rules", "Rules and policies", ["policy", "rule", "legal", "access"]),
    ("people", "People and organizations", ["actor"]),
    ("records", "Data and records", ["schema"]),
    ("goals", "Goals and initiatives", ["initiative"]),
    ("areas", "Domains and areas", ["area"]),
]
LARGE_SHARE = 0.4


# Family of one graph node: its kind refines its type, as in the viewer.
def family_of(node: dict[str, Any]) -> str:
    """Return the type family for `node`, defaulting to "schema" like the viewer."""
    return KIND_FAMILY.get(node.get("kind") or "") or TYPE_FAMILY.get(node.get("type") or "") or "schema"


# Count concepts per family, leaving out questions, claims and sources.
def tally(nodes: list[dict[str, Any]]) -> Counter[str]:
    """Return concept counts by family for the non-meta nodes."""
    return Counter(family_of(n) for n in nodes if n.get("type") not in META_TYPES)


# Build the report: counts, empty and oversized perspectives, and a paste-ready viewer block.
def suggest(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Return counts, empty perspectives, split candidates and a proposed `viewer.perspectives` list."""
    counts = tally(nodes)
    total = sum(counts.values()) or 1
    kept, empty, large = [], [], []
    for key, label, families in DEFAULT_PERSPECTIVES:
        present = [f for f in families if counts.get(f)]
        size = sum(counts[f] for f in present)
        if not present:
            empty.append(key)
            continue
        kept.append({"key": key, "label": label, "families": present, "concepts": size})
        if size / total >= LARGE_SHARE:
            large.append({"key": key, "label": label, "share": round(size / total, 2)})
    return {"total_concepts": sum(counts.values()), "families": dict(counts.most_common()),
            "perspectives": kept, "empty_perspectives": empty, "consider_splitting": large}


# Render the proposal as a viewer block for ontology-area.yaml.
def render_yaml(result: dict[str, Any]) -> str:
    """Return a `viewer:` block with the proposed perspectives, labels left as neutral placeholders."""
    lines = ["viewer:", "  # Rename each label in this area's own words, then confirm with the area's owner.", "  perspectives:"]
    for p in result["perspectives"]:
        fams = ", ".join(p["families"])
        lines.append(f"    - {{key: {p['key']}, label: \"{p['label']}\", families: [{fams}]}}")
    return "\n".join(lines)


# Find the exported graph next to the manifest unless one is given.
def resolve_graph(manifest: str | None, graph: str | None) -> Path:
    """Return the path from `--graph`, or the one the manifest names, or the default."""
    if graph:
        return Path(graph)
    if not manifest:
        raise SystemExit("Give --manifest or --graph.")
    from workspace import DEFAULT_PATHS
    from yaml_loader import load_yaml_file

    area = Path(manifest).resolve()
    doc = load_yaml_file(area)
    paths = (doc.get("paths") if isinstance(doc, dict) else None) or {}
    return area.parent / (paths.get("graph") or DEFAULT_PATHS["graph"])


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the proposal; exit 2 when the graph file is missing."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifest")
    ap.add_argument("--graph")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    path = resolve_graph(args.manifest, args.graph)
    if not path.is_file():
        print(f"Graph not found: {path}. Run export_ontology_graph.py first.", file=sys.stderr)
        return 2
    result = suggest(json.loads(path.read_text(encoding="utf-8"))["nodes"])
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"{result['total_concepts']:,} concepts by family:")
    for fam, n in result["families"].items():
        print(f"  {fam:<12}{n:>7,}")
    if result["empty_perspectives"]:
        print("Empty in this area (hidden in the report):", ", ".join(result["empty_perspectives"]))
    for big in result["consider_splitting"]:
        print(f"Large: '{big['label']}' holds {big['share']:.0%} of concepts. Consider splitting it by this area's own domains.")
    print("\n" + render_yaml(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
