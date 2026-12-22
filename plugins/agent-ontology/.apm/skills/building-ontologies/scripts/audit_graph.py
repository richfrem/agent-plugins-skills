"""Audit an ontology area for disconnected islands, orphans and missed linkages.

Deterministic and read-only unless --apply-anchors is given. It reads the exported
graph, assertions.json and sources.yaml of an area.

    python3 audit_graph.py --manifest <ontology-area.yaml> [--json] [--apply-anchors] [--fail-on-islands N]

Checks
- components: concept-to-concept connectivity; the largest is "main", others are islands, size 1 is an orphan
- unanchored islands: an island with no system (resource) or organization node
- manual anchors: manuals that produce islands, with candidate systems by name containment
- near-duplicate ids: the same name under different ids or types (for example hand-authored vs mined)
- alias links: an island node whose label is an alias of a node in another component
- domain coverage: whether any `domain` node exists

`source-anchors.json` in the area maps a source folder name to the node that owns
it ({"ordermanual": "resource:OrderService"}). With --apply-anchors each island of an
anchored manual gets one scope claim `anchor enables island-root`, reusing the
evidence of a claim already in that island, marked agent_proposed and INFERRED.
A person still reviews it; nothing here sets a review outcome.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

META = frozenset({"assertion", "source", "competency_question"})
SYSTEM_TYPES = frozenset({"resource", "organization"})
ROOT_TYPES = ("capability", "resource", "entity", "organization", "policy")


# Resolve file locations from the area manifest.
def load_area(manifest: Path) -> dict[str, Path]:
    """Return the graph, assertions, sources and anchors paths for an area."""
    from workspace import DEFAULT_PATHS

    area = manifest.parent
    paths = (yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}).get("paths", {})
    return {
        "area": area,
        "graph": (area / (paths.get("graph") or DEFAULT_PATHS["graph"])).resolve(),
        "assertions": area / paths.get("assertions", "assertions.json"),
        "sources": area / paths.get("sources", "sources.yaml"),
        "anchors": area / "source-anchors.json",
    }


# Group concept nodes into connected components using concept-to-concept edges.
def components(graph: dict[str, Any]) -> tuple[list[list[str]], dict[str, str], dict[str, set[str]]]:
    """Return components (largest first), node types and adjacency."""
    types = {n["id"]: n["type"] for n in graph["nodes"]}
    adj: dict[str, set[str]] = collections.defaultdict(set)
    for edge in graph["edges"]:
        s, t = edge["source"], edge["target"]
        if types.get(s) in META or types.get(t) in META or s not in types or t not in types:
            continue
        adj[s].add(t)
        adj[t].add(s)
    seen: set[str] = set()
    comps: list[list[str]] = []
    for node in (i for i, t in types.items() if t not in META):
        if node in seen:
            continue
        stack, comp = [node], []
        seen.add(node)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps, types, adj


# Name used to compare ids: lower-case letters and digits only.
def norm(node_id: str) -> str:
    """Return the comparable form of the name part of an id."""
    return re.sub(r"[^a-z0-9]", "", node_id.split(":", 1)[-1].lower())


# Manual or source folder a source belongs to, from its locator.
def source_group(locator: str) -> str:
    """Return the folder name after `manuals/`, a `#fragment` id, or the file stem for a bare file."""
    path, _, fragment = locator.partition("#")
    parts = [p for p in re.split(r"[\\/]", path) if p]
    lower = [p.lower() for p in parts]
    if "manuals" in lower:
        idx = lower.index("manuals")
        if idx + 1 < len(parts):
            return parts[idx + 1].lower()
    if fragment:
        return fragment.lower()
    if len(parts) > 1:
        return parts[-2].lower()
    return Path(parts[0]).stem.lower() if parts else "unknown"


# Map every concept to the source groups that evidence its claims.
def groups_by_node(assertions: list[dict[str, Any]], sources: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Return {node_id: {source groups}}."""
    group_of = {s["id"]: source_group(str(s.get("locator", ""))) for s in sources}
    out: dict[str, set[str]] = collections.defaultdict(set)
    for claim in assertions:
        for ref in claim.get("evidence_refs", []) or []:
            group = group_of.get(ref.get("source_id"))
            if group:
                for key in ("subject", "object"):
                    if key in claim:
                        out[claim[key]].add(group)
    return out


# What each source group says: evidence excerpts and the names of the concepts claimed from it, normalised.
def group_mentions(assertions: list[dict[str, Any]], sources: list[dict[str, Any]]) -> dict[str, str]:
    """Return {source group: normalised text}, used to find which systems a manual talks about."""
    group_of = {s["id"]: source_group(str(s.get("locator", ""))) for s in sources}
    parts: dict[str, list[str]] = collections.defaultdict(list)
    for claim in assertions:
        for ref in claim.get("evidence_refs", []) or []:
            group = group_of.get(ref.get("source_id"))
            if group:
                parts[group].append(f"{ref.get('excerpt', '')} {claim['subject'].split(':', 1)[-1]} {claim['object'].split(':', 1)[-1]}")
    return {g: re.sub(r"[^a-z0-9]", "", " ".join(v).lower()) for g, v in parts.items()}


# Pick the island node that best represents the whole island.
def island_root(comp: list[str], adj: dict[str, set[str]]) -> str:
    """Return the highest-degree node of the preferred type."""
    for kind in ROOT_TYPES:
        pool = [n for n in comp if n.startswith(kind + ":") and "Step" not in n]
        if pool:
            return max(pool, key=lambda n: (len(adj[n]), -len(n)))
    return max(comp, key=lambda n: len(adj[n]))


# Systems that sit outside the main graph and whose name starts with the name of a connected system.
def system_island_links(
    islands: list[list[str]], types: dict[str, str], labels: dict[str, Any], main_systems: list[str]
) -> list[dict[str, Any]]:
    """Return islands that hold a system but are not linked to the main graph, with likely parent systems.

    Having a system inside an island does not make the island connected: `BillingAssistant` and
    `PaymentGateway` form a pair of their own. A parent is a main-graph system whose name (3+ letters)
    is the start of the island system's name or of one of its aliases, such as `BILL` in `BILL-A: Billing Assistant`.
    """
    parents = [(norm(s), s) for s in main_systems if len(norm(s)) >= 3]
    out = []
    for comp in islands:
        for node in (n for n in comp if types[n] == "resource"):
            forms = {norm(node)} | {re.sub(r"[^a-z0-9]", "", str(a).lower()) for a in (labels[node].get("aliases") or [])}
            hits = {s: len(p) for p, s in parents for f in forms if f.startswith(p) and f != p}
            if hits:
                best = sorted(hits, key=lambda s: -hits[s])[:3]
                out.append({"system": node, "island_size": len(comp), "likely_parents": best})
    return out


# Evidence for each detached system: which connected systems its own source text talks about.
def satellite_evidence(
    assertions: list[dict[str, Any]], islands: list[list[str]], types: dict[str, str],
    labels: dict[str, Any], main_systems: list[str],
) -> list[dict[str, Any]]:
    """Return, per system outside the main graph, the connected systems named in its evidence.

    Reads the evidence excerpts of every claim that touches the island, so the answer comes from the
    sources and not from the node name. Counts are mentions, not proof of ownership.
    """
    forms = {}
    for s in main_systems:
        names = {norm(s)} | {re.sub(r"[^a-z0-9]", "", str(a).lower()) for a in (labels[s].get("aliases") or [])}
        forms[s] = {f for f in names if len(f) >= 3}
    out = []
    for comp in islands:
        members = set(comp)
        systems = [n for n in comp if types[n] == "resource"]
        if not systems:
            continue
        excerpts = [
            (ref.get("excerpt", ""), ref.get("source_id", ""))
            for c in assertions if c["subject"] in members or c["object"] in members
            for ref in c.get("evidence_refs", []) or []
        ]
        text = re.sub(r"[^a-z0-9]", "", " ".join(e for e, _ in excerpts).lower())
        scored = sorted(
            ((sum(text.count(f) for f in fs), s) for s, fs in forms.items()), key=lambda x: -x[0]
        )
        top = [(s, h) for h, s in scored if h][:3]
        for node in systems:
            out.append({
                "system": node, "island_size": len(comp),
                "mentioned_systems": [f"{s} ({h})" for s, h in top],
                "sources": sorted({sid for _, sid in excerpts})[:3],
                "sample": next((e for e, _ in excerpts if e), ""),
                "procedure_result": bool(re.search(r"ProcedureResult\d*$", node)),
            })
    return out


UI_NAME = re.compile(r"(Screen|Tab|Button|Inbox|Toolbar|Window|Menu|Page|Form|Dialog|Panel)$")


# Systems that are connected but thinly: one system link, a screen with no parent, or a description that only repeats the name.
def weak_systems(assertions: list[dict[str, Any]], types: dict[str, str], labels: dict[str, Any]) -> dict[str, list[Any]]:
    """Return {single_link, ui_without_parent, name_only_description} lists for systems in the graph."""
    systems = {n for n, t in types.items() if t == "resource"}
    links: dict[str, set[str]] = collections.defaultdict(set)
    parented: set[str] = set()
    for c in assertions:
        s, o = c["subject"], c["object"]
        if s in systems and o in systems and s != o:
            links[s].add(o)
            links[o].add(s)
        if c["relationship"] == "part_of":
            parented.add(s)
    single = [[s, next(iter(links[s]))] for s in sorted(systems) if len(links[s]) == 1]
    ui = [s for s in sorted(systems) if UI_NAME.search(s.split(":", 1)[1]) and s not in parented]
    echo = []
    for s in sorted(systems):
        node = labels.get(s) or {}
        desc = str(node.get("description") or "")
        known = set(re.findall(r"[a-z0-9]+", " ".join([s.split(":", 1)[1], *map(str, node.get("aliases") or []), str(node.get("full_name") or "")]).lower()))
        extra = [w for w in re.findall(r"[a-z0-9]+", desc.lower()) if w not in known and w not in {"the", "of", "and", "a", "an", "for", "to"}]
        if desc and len(extra) < 3:
            echo.append(s)
    return {"single_link": single, "ui_without_parent": ui, "name_only_description": echo}


# Run all checks and return the report.
def audit(paths: dict[str, Path]) -> dict[str, Any]:
    """Compute the audit report for an area."""
    graph = json.loads(paths["graph"].read_text(encoding="utf-8"))
    claims = json.loads(paths["assertions"].read_text(encoding="utf-8")).get("assertions", [])
    assertions = [c for c in claims if "object" in c]  # a claim that states a `value` links nothing
    sources = (yaml.safe_load(paths["sources"].read_text(encoding="utf-8")) or {}).get("sources", [])
    anchors = json.loads(paths["anchors"].read_text(encoding="utf-8")) if paths["anchors"].exists() else {}
    comps, types, adj = components(graph)
    main = set(comps[0]) if comps else set()
    node_groups = groups_by_node(claims, sources)
    labels = {n["id"]: n for n in graph["nodes"]}
    islands = []
    for comp in comps[1:]:
        groups = sorted({g for n in comp for g in node_groups.get(n, ())})
        root = island_root(comp, adj)
        islands.append({
            "size": len(comp), "root": root, "groups": groups,
            "has_system": any(types[n] in SYSTEM_TYPES for n in comp),
            "anchor": next((anchors[g] for g in groups if g in anchors), None),
            "tbox_only": not any(n in node_groups for n in comp),
        })
    by_group: dict[str, int] = collections.Counter(g for i in islands for g in i["groups"][:1])
    systems = [n for n, t in types.items() if t == "resource" and n in main]
    candidates = {}
    group_text = group_mentions(assertions, sources)
    for group in by_group:
        if group in anchors:
            continue
        flat = re.sub(r"[^a-z0-9]", "", group)
        scored = []
        for s in systems:
            name = norm(s)
            if len(name) < 3:
                continue
            forms = {name} | {re.sub(r"[^a-z0-9]", "", str(a).lower()) for a in (labels[s].get("aliases") or [])}
            hits = sum(group_text.get(group, "").count(f) for f in forms if len(f) >= 3) + (50 if name in flat else 0)
            if hits:
                scored.append((hits, s))
        candidates[group] = [f"{s} ({h})" for h, s in sorted(scored, key=lambda x: (-x[0], -len(adj[x[1]])))[:3]]
    by_norm: dict[str, set[str]] = collections.defaultdict(set)
    for node in types:
        if types[node] not in META:
            by_norm[norm(node)].add(node)
    duplicates = sorted(sorted(v) for v in by_norm.values() if len(v) > 1)
    alias_links = []
    comp_of = {n: i for i, c in enumerate(comps) for n in c}
    alias_index: dict[str, str] = {}
    for node in labels.values():
        for alias in node.get("aliases") or []:
            alias_index.setdefault(re.sub(r"[^a-z0-9]", "", str(alias).lower()), node["id"])
    for isl_node in (n for c in comps[1:] for n in c):
        target = alias_index.get(norm(isl_node))
        if target and target != isl_node and comp_of.get(target) != comp_of.get(isl_node):
            alias_links.append([isl_node, target])
    system_islands = system_island_links(comps[1:], types, labels, systems)
    satellites = satellite_evidence(assertions, comps[1:], types, labels, systems)
    return {
        "concepts": len(types) - sum(1 for t in types.values() if t in META),
        "components": len(comps),
        "main_size": len(comps[0]) if comps else 0,
        "orphans": [i["root"] for i in islands if i["size"] == 1],
        "islands": len(islands),
        "islands_without_system": sum(1 for i in islands if not i["has_system"]),
        "system_islands": system_islands,
        "satellites": satellites,
        "weak_systems": weak_systems(assertions, types, labels),
        "islands_by_manual": dict(by_group.most_common()),
        "unanchored_manuals": candidates,
        "tbox_islands": [i["root"] for i in islands if i["tbox_only"]],
        "near_duplicate_ids": duplicates,
        "alias_implied_links": alias_links,
        "domain_nodes": sum(1 for t in types.values() if t == "domain"),
        "question_coverage": question_coverage(claims),
        "_islands": islands,
        "_comps": comps,
        "_adj": adj,
    }


# Add one scope claim per island of an anchored manual.
def apply_anchors(paths: dict[str, Path], report: dict[str, Any]) -> int:
    """Append scope claims linking anchors to island roots; return how many."""
    doc = json.loads(paths["assertions"].read_text(encoding="utf-8"))
    claims = doc["assertions"]
    existing = {(c["subject"], c["relationship"], c.get("object")) for c in claims}
    added = 0
    for isl in report["_islands"]:
        anchor, root = isl["anchor"], isl["root"]
        if not anchor or anchor == root or (root, "applies_to", anchor) in existing:
            continue
        base = next((c for c in claims if root in (c["subject"], c.get("object")) and c.get("evidence_refs")), None)
        if not base:
            continue
        claims.append({
            "id": f"{base['id']}-SCOPE", "subject": root, "relationship": "applies_to", "object": anchor,
            "established_by": "agent_proposed", "authority_role": base.get("authority_role", "advisory"),
            "confidence": "INFERRED", "cq_ids": base.get("cq_ids", []), "evidence_refs": base["evidence_refs"][:1],
        })
        existing.add((root, "applies_to", anchor))
        added += 1
    if added:
        paths["assertions"].write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return added


# Number of claims that serve each competency question.
def question_coverage(assertions: list[dict[str, Any]]) -> dict[str, int]:
    """Return {question id: claim count}, ordered by id; a question with 0 claims cannot be answered yet."""
    counts: dict[str, int] = {}
    for claim in assertions:
        for q in claim.get("cq_ids") or []:
            counts[q] = counts.get(q, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (len(kv[0]), kv[0])))


# Render a short human-readable summary.
def render(report: dict[str, Any]) -> str:
    """Return the report as text."""
    lines = [
        f"Concepts: {report['concepts']}; components: {report['components']}; main component: {report['main_size']}",
        f"Islands: {report['islands']} ({report['islands_without_system']} with no system or organization); orphans: {len(report['orphans'])}",
        f"Domain nodes: {report['domain_nodes']}",
        "Claims per competency question: " + ", ".join(f"{k}={v}" for k, v in report["question_coverage"].items()),
        "Islands by manual: " + ", ".join(f"{k}={v}" for k, v in list(report["islands_by_manual"].items())[:12]),
    ]
    if report["unanchored_manuals"]:
        lines.append("Manuals needing an anchor in source-anchors.json (candidate systems):")
        lines += [f"  {g}: {', '.join(c) or 'no known system mentioned'}" for g, c in report["unanchored_manuals"].items()]
    if report["system_islands"]:
        lines.append("Systems cut off from the main graph (island holds a system but no link to a parent system):")
        lines += [f"  {s['system']} (island of {s['island_size']}) likely part of {', '.join(s['likely_parents'])}" for s in report["system_islands"][:15]]
    if report["satellites"]:
        junk = [s for s in report["satellites"] if s["procedure_result"]]
        lines.append(f"Detached systems: {len(report['satellites'])} ({len(junk)} named `…ProcedureResultN`, likely procedure outcomes mistyped as systems)")
        lines += [f"  {s['system']}: sources mention {', '.join(s['mentioned_systems']) or 'no connected system'}"
                  for s in report["satellites"] if not s["procedure_result"]][:20]
    weak = report["weak_systems"]
    lines.append(f"Thin systems: {len(weak['single_link'])} with one system link; {len(weak['ui_without_parent'])} screens/tabs with no part_of parent; {len(weak['name_only_description'])} whose description only repeats the name")
    lines += [f"  no parent: {s}" for s in weak["ui_without_parent"][:15]]
    lines += [f"  name-only description: {s}" for s in weak["name_only_description"][:15]]
    lines.append("  For each, run lookup_term.py, then record the answer with apply_corrections.py (see references/resolving-unknowns.md)")
    if report["tbox_islands"]:
        lines.append(f"Hand-authored (TBox) islands with no claims: {', '.join(report['tbox_islands'][:8])}")
    if report["near_duplicate_ids"]:
        lines.append("Near-duplicate ids: " + "; ".join(" = ".join(g) for g in report["near_duplicate_ids"][:10]))
    if report["alias_implied_links"]:
        lines.append("Alias-implied links (confirm and merge or link): " + "; ".join(f"{a} ~ {b}" for a, b in report["alias_implied_links"][:10]))
    return "\n".join(lines)


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Run the audit; exit 1 when islands exceed the allowed number."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--apply-anchors", action="store_true", help="add scope claims for anchored manuals (re-export afterwards)")
    parser.add_argument("--fail-on-islands", type=int, default=None, metavar="N", help="exit 1 when more than N islands remain")
    args = parser.parse_args(argv)
    paths = load_area(args.manifest)
    report = audit(paths)
    added = apply_anchors(paths, report) if args.apply_anchors else 0
    public = {k: v for k, v in report.items() if not k.startswith("_")}
    public["scope_claims_added"] = added
    print(json.dumps(public, indent=2) if args.json else render(report) + (f"\nScope claims added: {added}" if args.apply_anchors else ""))
    return 1 if args.fail_on_islands is not None and report["islands"] > args.fail_on_islands else 0


if __name__ == "__main__":
    sys.exit(main())
