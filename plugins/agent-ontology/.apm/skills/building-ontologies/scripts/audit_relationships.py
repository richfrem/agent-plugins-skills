"""Audit the relationship labels of an ontology area against the node types they connect.

Deterministic and read-only. It reads assertions.json of an area (found through the manifest).

    python3 audit_relationships.py --manifest <ontology-area.yaml> [--json] [--overload N] [--fail-on-smells N]

A good edge reads as a sentence: subject, a label that says what the link does for that pair
of types, object. The vocabulary here is small and generic, so the label alone often says too
little. This audit shows where.

Checks
- matrix: claim counts per (subject type, label, object type)
- overloaded labels: a label used across N or more type pairs (default 8) is a catch-all
- off-contract pairs: a pair the label's contract (CONTRACT below) does not list; review, not an error
- smells: id-shape patterns that name the wrong label (a procedure step linked with `requires`,
  a procedure rule linked with `applies_to`, a manual topic linked to a system with `applies_to`),
  each with the label to use instead
- reciprocal pairs: A `requires` B and B `requires` A
- weak evidence: per label, the share of claims marked INFERRED or AMBIGUOUS among those that carry a
  confidence; claims with none are counted as `unmarked`, not as weak
- edge sentences: claims that carry an optional `description` (what the link means in plain words)

See references/relationship-labels.md for the label meanings per type pair.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path
from typing import Any

from audit_graph import load_area

DEFAULT_OVERLOAD = 8
RARE_USES = 2

# Label -> (allowed subject types, allowed object types). A label not listed has no contract.
# `part_of` is checked separately: same type on both sides, or role part_of organization.
CONTRACT: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "constrains": (frozenset({"policy"}), frozenset({"capability", "resource", "entity", "role", "organization"})),
    "governs": (frozenset({"organization", "policy", "role"}), frozenset({"organization", "domain", "capability", "resource", "role", "entity"})),
    "implements": (frozenset({"resource", "organization", "capability"}), frozenset({"capability", "policy", "initiative", "entity"})),
    "enables": (frozenset({"resource", "capability", "organization", "initiative"}), frozenset({"capability", "entity", "resource", "organization", "initiative"})),
    "depends_on": (frozenset({"resource", "capability", "initiative"}), frozenset({"resource", "capability", "entity"})),
    "requires": (frozenset({"capability", "initiative", "role"}), frozenset({"capability", "resource", "entity", "role", "policy"})),
    "supplies_input": (frozenset({"resource", "capability", "entity", "organization"}), frozenset({"resource", "capability", "entity"})),
}
RECIPROCAL_LABELS = frozenset({"requires", "depends_on", "governs", "part_of", "supplies_input"})
STEP_RE = re.compile(r"Step\d+$")
RULE_RE = re.compile(r"Rule\d+$")
TOPIC_RE = re.compile(r"Topic\d+")


def node_type(node_id: str) -> str:
    """Return the type prefix of a node id such as `capability:Foo`."""
    return node_id.split(":", 1)[0]


def node_name(node_id: str) -> str:
    """Return the name part of a node id."""
    return node_id.split(":", 1)[1] if ":" in node_id else node_id


def off_contract(claim: dict[str, Any]) -> bool:
    """Return True when the claim's type pair is not one its label's contract lists."""
    subj, label, obj = node_type(claim["subject"]), claim["relationship"], node_type(claim["object"])
    if label == "part_of":
        return not (subj == obj or (subj, obj) == ("role", "organization"))
    rule = CONTRACT.get(label)
    return bool(rule) and not (subj in rule[0] and obj in rule[1])


def smell(claim: dict[str, Any]) -> tuple[str, str] | None:
    """Return (smell id, advice) when the claim's ids show the label is the wrong one."""
    subj, label, obj = claim["subject"], claim["relationship"], claim["object"]
    s_name, o_name = node_name(subj), node_name(obj)
    if label == "requires" and STEP_RE.search(o_name) and o_name.startswith(s_name):
        return ("step_as_requires", "a procedure step belongs to its procedure: record `step part_of procedure`, and keep `requires` for real prerequisites")
    if label == "applies_to" and RULE_RE.search(s_name) and node_type(obj) == "capability":
        return ("rule_as_applies_to", "a procedure rule limits the procedure: use `constrains`")
    if label == "applies_to" and TOPIC_RE.search(s_name) and node_type(obj) in {"resource", "organization"}:
        return ("topic_scope_as_applies_to", "a manual topic only says which system or organization it is about: use `documents`, marked INFERRED unless the excerpt states the link; a topic that is really a rule (`policy:`) uses `constrains`")
    return None


def audit(assertions: list[dict[str, Any]], overload: int = DEFAULT_OVERLOAD) -> dict[str, Any]:
    """Compute the relationship report from a list of claims; one that states a `value` is not an edge."""
    assertions = [a for a in assertions if "object" in a]
    matrix = collections.Counter((node_type(a["subject"]), a["relationship"], node_type(a["object"])) for a in assertions)
    pairs_by_label: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)
    for (s, label, o) in matrix:
        pairs_by_label[label].add((s, o))
    uses = collections.Counter(a["relationship"] for a in assertions)
    overloaded = sorted(
        ({"label": label, "type_pairs": len(p), "claims": uses[label]} for label, p in pairs_by_label.items() if len(p) >= overload),
        key=lambda r: -r["type_pairs"],
    )
    odd: dict[tuple[str, str, str], list[str]] = collections.defaultdict(list)
    smells: dict[str, dict[str, Any]] = {}
    for a in assertions:
        if off_contract(a):
            odd[(node_type(a["subject"]), a["relationship"], node_type(a["object"]))].append(a["id"])
        found = smell(a)
        if found:
            entry = smells.setdefault(found[0], {"advice": found[1], "claims": 0, "examples": []})
            entry["claims"] += 1
            if len(entry["examples"]) < 3:
                entry["examples"].append(f"{a['subject']} {a['relationship']} {a['object']}")
    edges = {(a["subject"], a["relationship"], a["object"]) for a in assertions}
    reciprocal = sorted(
        {tuple(sorted((s, o))) + (label,) for (s, label, o) in edges if label in RECIPROCAL_LABELS and s != o and (o, label, s) in edges}
    )
    weak: dict[str, dict[str, Any]] = {}
    for label in uses:
        group = [a for a in assertions if a["relationship"] == label]
        marked = [a for a in group if a.get("confidence")]
        loose = sum(1 for a in marked if a["confidence"] != "EXTRACTED")
        share = round(loose / len(marked), 2) if marked else 0.0
        weak[label] = {"claims": len(group), "unmarked": len(group) - len(marked), "not_extracted": loose, "share": share}
    return {
        "claims": len(assertions),
        "labels_used": dict(uses.most_common()),
        "matrix": [{"subject": s, "label": label, "object": o, "claims": n} for (s, label, o), n in matrix.most_common()],
        "overloaded_labels": overloaded,
        "rare_labels": sorted(label for label, n in uses.items() if n <= RARE_USES),
        "off_contract": [{"subject": s, "label": label, "object": o, "claims": len(ids), "example": ids[0]} for (s, label, o), ids in sorted(odd.items(), key=lambda kv: -len(kv[1]))],
        "smells": smells,
        "smell_claims": sum(v["claims"] for v in smells.values()),
        "reciprocal": [list(r) for r in reciprocal],
        "weak_evidence": weak,
        "with_edge_sentence": sum(1 for a in assertions if str(a.get("description") or "").strip()),
    }


def render(report: dict[str, Any]) -> str:
    """Return the report as text."""
    lines = [f"Claims: {report['claims']}; labels used: {len(report['labels_used'])}; with an edge sentence: {report['with_edge_sentence']}"]
    lines.append("Labels: " + ", ".join(f"{k}={v}" for k, v in report["labels_used"].items()))
    if report["overloaded_labels"]:
        lines.append("Overloaded labels (catch-alls; split by type pair, see references/relationship-labels.md):")
        lines += [f"  {r['label']}: {r['claims']} claims over {r['type_pairs']} type pairs" for r in report["overloaded_labels"]]
    if report["smells"]:
        lines.append(f"Wrong-label smells ({report['smell_claims']} claims):")
        for name, entry in report["smells"].items():
            lines.append(f"  {name}: {entry['claims']} claims. {entry['advice']}")
            lines += [f"    e.g. {e}" for e in entry["examples"]]
    if report["off_contract"]:
        lines.append("Pairs outside the label contract (review):")
        lines += [f"  {r['claims']:>4}  {r['subject']} {r['label']} {r['object']}  e.g. {r['example']}" for r in report["off_contract"][:15]]
    if report["reciprocal"]:
        lines.append("Reciprocal pairs (A and B each point at the other):")
        lines += [f"  {a} <-> {b} ({label})" for a, b, label in report["reciprocal"][:10]]
    if report["rare_labels"]:
        lines.append("Labels used at most twice: " + ", ".join(report["rare_labels"]))
    heavy = [(k, v) for k, v in report["weak_evidence"].items() if v["share"] >= 0.5 and v["claims"] - v["unmarked"] >= 10]
    if heavy:
        lines.append("Labels where half or more of the marked claims are not EXTRACTED: " + ", ".join(f"{k} ({v['not_extracted']}/{v['claims'] - v['unmarked']})" for k, v in heavy))
    unmarked = sum(v["unmarked"] for v in report["weak_evidence"].values())
    if unmarked:
        lines.append(f"Claims with no confidence recorded: {unmarked} of {report['claims']}")
    return "\n".join(lines)


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Run the audit; exit 1 when smells exceed the allowed number."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--overload", type=int, default=DEFAULT_OVERLOAD, help="type pairs at which a label counts as a catch-all")
    parser.add_argument("--fail-on-smells", type=int, default=None, metavar="N", help="exit 1 when more than N claims show a wrong-label smell")
    args = parser.parse_args(argv)
    paths = load_area(args.manifest)
    assertions = json.loads(paths["assertions"].read_text(encoding="utf-8")).get("assertions", [])
    report = audit(assertions, args.overload)
    print(json.dumps(report, indent=2) if args.json else render(report))
    return 1 if args.fail_on_smells is not None and report["smell_claims"] > args.fail_on_smells else 0


if __name__ == "__main__":
    sys.exit(main())
