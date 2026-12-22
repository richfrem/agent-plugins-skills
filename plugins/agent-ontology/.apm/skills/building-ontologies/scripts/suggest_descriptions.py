"""Suggest short summaries for concepts that have none (or only a templated one).

Builds each summary from the node's own claims: its type, and the best-connected
nodes it is linked to. The text is a navigation aid, not evidence, so it says
what the node is connected to and never invents what it does.

    python3 suggest_descriptions.py --area-dir <area> [--replace-pattern REGEX ...] [--dry-run]

Writes concept_descriptions.json. Existing real descriptions are never changed.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

from workspace import area_file

TYPE_PHRASE = {
    "resource": "System or component", "capability": "Capability", "policy": "Rule or standard",
    "initiative": "Initiative", "entity": "Business object", "organization": "Organization",
    "role": "Role", "domain": "Domain",
}
# Descriptions that only restate how the node was mined; they are replaced.
DEFAULT_TEMPLATED = [
    r"^Concept participating in",
    r"^An outcome or result produced by",
    r"^A documented .* (action|procedure) in",
    r"^The documented .* procedure for",
    r", a system or component named in the application inventory",
]
VERBS = {
    "enables": "enables", "requires": "requires", "depends_on": "depends on", "constrains": "constrains",
    "governs": "governs", "implements": "implements", "invokes": "invokes", "deploys": "deploys",
    "supplies_input": "supplies input to", "applies_to": "applies to", "documents": "is documented with", "part_of": "is part of",
}


# Split CamelCase ids into readable words.
def readable(node_id: str) -> str:
    """Return the name part of a type:Name id with spaces between words."""
    name = node_id.split(":", 1)[-1]
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", name)


# Join names as "A, B and C".
def join_names(names: list[str]) -> str:
    """Return a readable list."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# Build one summary from a node's claims.
def summarize(node_id: str, out_links: dict[str, set[str]], in_links: dict[str, set[str]], degree: collections.Counter) -> str | None:
    """Return a one-sentence summary, or None when the node has no concept links."""
    kind = TYPE_PHRASE.get(node_id.split(":", 1)[0])
    if not kind:
        return None
    parts: list[str] = []
    for rel, targets in sorted(out_links.items(), key=lambda kv: -len(kv[1]))[:2]:
        names = [readable(t) for t in sorted(targets, key=lambda t: -degree[t])[:3]]
        parts.append(f"{VERBS.get(rel, rel.replace('_', ' '))} {join_names(names)}")
    incoming = sorted({s for srcs in in_links.values() for s in srcs}, key=lambda s: -degree[s])[:3]
    if incoming:
        parts.append(f"is linked from {join_names([readable(s) for s in incoming])}")
    return f"{kind} that {'; '.join(parts)}." if parts else None


# Compute summaries for every concept lacking a real description.
def suggest(area_dir: Path, patterns: list[str]) -> dict[str, str]:
    """Return {node_id: summary} for nodes that need one."""
    claims = json.loads((area_file(area_dir, "assertions")).read_text(encoding="utf-8")).get("assertions", [])
    path = area_dir / "concept_descriptions.json"
    existing: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    templated = [re.compile(p) for p in patterns]
    out_links: dict[str, dict[str, set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    in_links: dict[str, dict[str, set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    degree: collections.Counter = collections.Counter()
    for claim in claims:
        s, o, r = claim.get("subject"), claim.get("object"), claim.get("relationship", "relates_to")
        if not s or not o:
            continue
        out_links[s][r].add(o)
        in_links[o][r].add(s)
        degree[s] += 1
        degree[o] += 1
    result: dict[str, str] = {}
    for node_id in degree:
        current = existing.get(node_id, "").strip()
        if current and not any(p.search(current) for p in templated):
            continue
        text = summarize(node_id, out_links.get(node_id, {}), in_links.get(node_id, {}), degree)
        if text:
            result[node_id] = text
    return result


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Parse arguments and write the suggested summaries."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--replace-pattern", action="append", default=[], help="extra regex marking a description as templated")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    found = suggest(args.area_dir, DEFAULT_TEMPLATED + args.replace_pattern)
    if not args.dry_run:
        path = args.area_dir / "concept_descriptions.json"
        existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        existing.update(found)
        path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "dry_run": args.dry_run, "described": len(found), "sample": dict(list(found.items())[:3])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
