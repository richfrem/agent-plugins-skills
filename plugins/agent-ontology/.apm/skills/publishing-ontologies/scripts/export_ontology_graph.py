#!/usr/bin/env python3
"""
Purpose:
    Build a deterministic, versioned `ontology.graph.json` and standalone
    offline D3 HTML review report from a knowledge-area workspace manifest
    (`--manifest`) or explicit ontology/sources/assertions paths. Reuses
    `validate_ontology.py` and `assertions.py` so CLI diagnostics, promotion
    status, stale-revision flags, conflicts, and classification filtering match
    across JSON and HTML.

Key Input Dependencies:
    - PyYAML (`pip install -r requirements.txt`).
    - constants.py, yaml_loader.py, validate_ontology.py, assertions.py.
    - ../assets/viewer-template.html (prebuilt offline D3 viewer).

Usage:
    python3 export_ontology_graph.py --manifest temp/area/ontology-area.yaml [--max-classification internal] [--omit-restricted] [--require-wave]
    python3 export_ontology_graph.py --ontology ontology.yaml [--sources sources.yaml] [--assertions assertions.json] --out-json graph.json --out-html report.html

Index:
    _promo_status_map                  extract per-element promotion status map
    _load_aliases_maps                 load exact & weak aliases from aliases.json and ontology.yaml
    _add_ontology_nodes_and_edges      convert TBox YAML into scoped nodes & edges
    _add_assertion_nodes_and_edges     convert filtered sources & assertions to graph
    _build_summary                     compute CQ coverage, conflicts & stale counts
    build_graph                        assemble deterministic graph payload
    render_html                        inject safely-escaped JSON into viewer template
    resolve_io_paths                   resolve paths from --manifest and CLI overrides
    build_parser, main                 command line interface
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

_SELF_SCRIPTS = Path(__file__).resolve().parent
_BUILDING_SCRIPTS = _SELF_SCRIPTS.parents[1] / "building-ontologies" / "scripts"
for _p in (_SELF_SCRIPTS, _BUILDING_SCRIPTS):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from assertions import (
    RestrictedExportError,
    filter_by_classification,
    load_and_validate_assertions,
)
from constants import (
    EXIT_ERRORS,
    EXIT_OK,
    EXIT_UNREADABLE,
    EXPORT_CLASSIFICATIONS,
    GRAPH_SCHEMA_VERSION,
)
from generate_learning_nodes import load_learning
from learning_records import publish_learning
from first_page import first_page_counts, humanize_id, worked_example
from overrides import validate_overrides_doc
from promotion import readiness_level
from validate_ontology import validate
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

TEMPLATE_HTML = Path(__file__).resolve().parent.parent / "assets" / "viewer-template.html"
NODE_TYPE_ORDER = {
    "competency_question": 0,
    "entity": 1,
    "attribute": 2,
    "relationship": 3,
    "metric": 4,
    "axiom": 5,
    "guard": 6,
    "action": 7,
    "external_subject": 8,
    "resource": 8,
    "policy": 8,
    "capability": 8,
    "initiative": 8,
    "domain": 8,
    "organization": 8,
    "role": 8,
    "assertion": 9,
    "source": 10,
}

META_NODE_TYPES = frozenset({"competency_question", "assertion", "source"})
CONCEPT_PREFIX_TYPES = {
    "resource:": "resource",
    "azure_resource:": "resource",
    "policy:": "policy",
    "constraint:": "policy",
    "capability:": "capability",
    "initiative:": "initiative",
    "domain:": "domain",
    "organization:": "organization",
    "role:": "role",
    "entity:": "entity",
}


# Build lookup maps for promotion status and blocked reasons from Report.promotion.
def _promo_status_map(promotion: dict[str, Any] | None) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Return (status_by_id, blocked_reasons_by_id) from a promotion summary."""
    status: dict[str, str] = {}
    reasons: dict[str, list[str]] = {}
    if not promotion:
        return status, reasons
    for sid in promotion.get("eligible_ids", []):
        status[sid] = "eligible"
    for sid in promotion.get("excluded_ids", []):
        status[sid] = "excluded"
    for item in promotion.get("blocked", []):
        status[item["id"]] = "blocked"
        reasons[item["id"]] = list(item.get("reasons", []))
    return status, reasons


# Extract review_state label from an ontology element dict.
def _review_state(item: dict[str, Any]) -> str:
    """Return review outcome string or 'unreviewed'."""
    rev = item.get("review")
    if isinstance(rev, dict) and isinstance(rev.get("outcome"), str):
        return rev["outcome"]
    return "unreviewed"


# Convert TBox ontology sections into scoped graph nodes and edges.
def _add_ontology_nodes_and_edges(
    doc: dict[str, Any],
    nodes: dict[str, dict[str, Any]],
    edges: list[dict[str, str]],
    promo_status: dict[str, str],
    blocked_reasons: dict[str, list[str]],
) -> None:
    """Populate `nodes` and `edges` from competency_questions, semantic, and kinetic."""
    def add_edge(src: str, etype: str, dst: str) -> None:
        edges.append({"id": f"edge:{src}->{etype}->{dst}", "source": src, "target": dst, "type": etype, "label": etype.replace("_", " ")})

    def attach_common(nid: str, item: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
        base["review_state"] = _review_state(item)
        base["promotion_status"] = promo_status.get(nid, "unreviewed")
        if nid in blocked_reasons:
            base["blocked_reasons"] = blocked_reasons[nid]
        if isinstance(item.get("evidence"), list):
            base["evidence"] = item["evidence"]
        if isinstance(item.get("review"), dict):
            base["review"] = item["review"]
        return base

    for cq in doc.get("competency_questions") or []:
        cid = cq["id"]
        nodes[f"cq:{cid}"] = {
            "id": f"cq:{cid}", "type": "competency_question",
            "label": f"{cid}: {cq.get('question', '')}", "decision": cq.get("decision", ""),
            "review_state": "n/a", "promotion_status": "eligible",
        }
    sem = doc.get("semantic") or {}
    for ent in sem.get("entities") or []:
        eid = f"entity:{ent['id']}"
        nodes[eid] = attach_common(eid, ent, {
            "id": eid, "type": "entity", "label": ent["id"], "layer": "semantic",
            "definition": ent.get("definition", ""),
        })
        for cq in ent.get("serves") or []:
            add_edge(eid, "serves", f"cq:{cq}")
        for attr in ent.get("attributes") or []:
            aid = f"attr:{ent['id']}.{attr['name']}"
            nodes[aid] = attach_common(aid, attr, {
                "id": aid, "type": "attribute", "label": f"{ent['id']}.{attr['name']}",
                "layer": "semantic", "data_type": attr.get("type", ""),
                "source_of_truth": attr.get("source_of_truth", ""),
            })
            add_edge(aid, "belongs_to", eid)
            for cq in attr.get("serves") or []:
                add_edge(aid, "serves", f"cq:{cq}")
    for rel in sem.get("relationships") or []:
        rid = f"rel:{rel['id']}"
        nodes[rid] = attach_common(rid, rel, {"id": rid, "type": "relationship", "label": rel["id"], "layer": "semantic"})
        add_edge(f"entity:{rel['from']}", "from_rel", rid)
        add_edge(rid, "to_rel", f"entity:{rel['to']}")
        for cq in rel.get("serves") or []:
            add_edge(rid, "serves", f"cq:{cq}")
    for met in sem.get("metrics") or []:
        mid = f"metric:{met['id']}"
        nodes[mid] = attach_common(mid, met, {
            "id": mid, "type": "metric", "label": met["id"], "layer": "semantic",
            "definition": met.get("definition", ""), "owner": met.get("owner", ""),
        })
        for cq in met.get("serves") or []:
            add_edge(mid, "serves", f"cq:{cq}")
    for ax in sem.get("axioms") or []:
        axid = f"axiom:{ax['id']}"
        nodes[axid] = attach_common(axid, ax, {"id": axid, "type": "axiom", "label": ax["id"], "layer": "semantic"})
        add_edge(axid, "subject", f"entity:{ax['subject']}")
        add_edge(axid, "object", f"entity:{ax['object']}")
    kin = doc.get("kinetic") or {}
    for g in kin.get("guards") or []:
        gid = f"guard:{g['id']}"
        nodes[gid] = attach_common(gid, g, {
            "id": gid, "type": "guard", "label": g["id"], "layer": "kinetic",
            "kind": g.get("kind"), "check": g.get("check"), "message": g.get("message", ""),
        })
        add_edge(gid, "checks", f"attr:{g['entity']}.{g['path']}")
    for act in kin.get("actions") or []:
        aid = f"action:{act['id']}"
        nodes[aid] = attach_common(aid, act, {
            "id": aid, "type": "action", "label": act["id"], "layer": "kinetic",
            "tool": act.get("tool", ""), "risk": act.get("risk", ""),
            "transition": act.get("transition"), "approval": act.get("approval"),
        })
        add_edge(aid, "targets", f"entity:{act['entity']}")
        for pre in act.get("preconditions") or []:
            add_edge(aid, "requires_guard", f"guard:{pre}")
        for cq in act.get("serves") or []:
            add_edge(aid, "serves", f"cq:{cq}")


# Convert filtered sources and assertions into graph nodes/edges with zero dangling endpoints.
def _add_assertion_nodes_and_edges(
    sources_by_id: dict[str, dict[str, Any]],
    assertions: list[dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    edges: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Add source/assertion nodes, direct concept edges, and return conflict rows."""
    def infer_concept_type(nid: str) -> str:
        for prefix, ntype in CONCEPT_PREFIX_TYPES.items():
            if nid.startswith(prefix):
                return ntype
        return "external_subject"

    def ensure_node(nid: str) -> None:
        if nid not in nodes:
            nodes[nid] = {
                "id": nid, "type": infer_concept_type(nid),
                "label": nid.split(":", 1)[-1], "review_state": "n/a",
            }

    def add_edge(src: str, etype: str, dst: str, extra: dict[str, Any] | None = None) -> None:
        ensure_node(src)
        ensure_node(dst)
        edge: dict[str, Any] = {"id": f"edge:{src}->{etype}->{dst}", "source": src, "target": dst, "type": etype}
        if etype not in {"about", "addresses", "evidenced_by"}:
            edge["label"] = etype.replace("_", " ")  # every concept-to-concept edge carries a readable label
        if extra:
            edge.update(extra)
        if edge.get("direct_concept_edge"):
            # One edge per claim: claims sharing subject, relationship and object must all survive.
            edge["id"] = f"{edge['id']}#{edge['assertion_id']}"
        edges.append(edge)

    for sid, src in sorted(sources_by_id.items()):
        nid = f"source:{sid}"
        nodes[nid] = {
            "id": nid, "type": "source", "label": src.get("title") or sid,
            "kind": src.get("kind"), "locator": src.get("locator"),
            "revision": str(src.get("revision", "")),
            "export_classification": src.get("export_classification"),
            "review_state": "n/a",
        }
        if src.get("summary"):
            nodes[nid]["summary"] = src["summary"]
        if src.get("category"):
            nodes[nid]["category"] = src["category"]

    disputed_targets: set[str] = set()
    conflicts: list[dict[str, str]] = []
    for asn in assertions:
        if asn.get("relationship") == "contradicts" and isinstance(asn.get("object"), str):
            target = asn["object"].removeprefix("assertion:")
            disputed_targets.add(target)
            conflicts.append({
                "assertion_id": asn["id"],
                "target_id": target,
                "message": asn.get("summary") or f"{asn['id']} contradicts {target}",
            })

    for asn in assertions:
        aid = f"assertion:{asn['id']}"
        is_disputed = asn["id"] in disputed_targets or asn.get("relationship") == "contradicts"
        node: dict[str, Any] = {
            "id": aid, "type": "assertion", "label": asn.get("label") or asn["id"],
            "relationship": asn["relationship"], "subject": asn["subject"],
            "established_by": asn["established_by"], "authority_role": asn["authority_role"],
            "evidence_refs": asn.get("evidence_refs", []),
            "review_state": asn.get("review_state", "unreviewed"),
            "needs_re_review": bool(asn.get("needs_re_review")),
            "stale_evidence_refs": asn.get("stale_evidence_refs", []),
            "disputed": is_disputed,
        }
        if "object" in asn:
            node["object"] = asn["object"]
        if "value" in asn:
            node["value"] = asn["value"]
        if "review" in asn:
            node["review"] = asn["review"]
        if "unresolved_note" in asn:
            node["unresolved_note"] = asn["unresolved_note"]
        nodes[aid] = node
        add_edge(aid, "about", asn["subject"])
        obj = asn.get("object")
        if isinstance(obj, str):
            add_edge(aid, asn["relationship"], obj)
            # Direct concept-to-concept edge carrying assertion provenance for clean default canvas.
            subj = asn["subject"]
            ensure_node(subj)
            ensure_node(obj)
            if (
                nodes[subj]["type"] not in META_NODE_TYPES
                and nodes[obj]["type"] not in META_NODE_TYPES
                and subj != obj
            ):
                add_edge(subj, asn["relationship"], obj, {
                    "direct_concept_edge": True,
                    "assertion_id": asn["id"],
                    "label": asn.get("label") or asn["relationship"],
                    "cq_ids": list(asn.get("cq_ids") or []),
                    "established_by": asn["established_by"],
                    "authority_role": asn["authority_role"],
                    "evidence_refs": asn.get("evidence_refs", []),
                    "disputed": is_disputed,
                    "needs_re_review": bool(asn.get("needs_re_review")),
                    "unresolved_note": asn.get("unresolved_note"),
                })
        for cq_id in asn.get("cq_ids") or []:
            add_edge(aid, "addresses", f"cq:{cq_id}")
        for ref in asn.get("evidence_refs") or []:
            add_edge(aid, "evidenced_by", f"source:{ref['source_id']}")
    return conflicts


# Attach `concept_degree` (count of distinct meaningful concept neighbors) to every node.
def _attach_concept_degrees(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]) -> None:
    """Compute distinct concept-neighbor degree excluding CQs, assertions, and sources."""
    concept_neighbors: dict[str, set[str]] = {
        nid: set() for nid, n in nodes.items() if n["type"] not in META_NODE_TYPES
    }
    for edge in edges:
        src, dst = edge["source"], edge["target"]
        if src in concept_neighbors and dst in concept_neighbors and src != dst:
            concept_neighbors[src].add(dst)
            concept_neighbors[dst].add(src)
    for nid, node in nodes.items():
        node["concept_degree"] = len(concept_neighbors.get(nid, set()))


# Compute deterministic summary counts strictly from the filtered graph.
def _build_summary(
    doc: dict[str, Any],
    report: Any,
    assertions: list[dict[str, Any]],
    edges: list[dict[str, str]],
    conflicts: list[dict[str, str]],
    filtered: dict[str, Any],
) -> dict[str, Any]:
    """Build CQ coverage, conflict summary, stale count and promotion status."""
    cq_coverage: list[dict[str, Any]] = []
    for cq in doc.get("competency_questions") or []:
        cid = cq["id"]
        cq_node = f"cq:{cid}"
        linked_elems = sum(1 for e in edges if e["target"] == cq_node and e["type"] == "serves")
        linked_asns = sorted(a["id"] for a in assertions if cid in (a.get("cq_ids") or []))
        entry: dict[str, Any] = {
            "id": cid,
            "question": cq.get("question", ""),
            "element_count": linked_elems,
            "assertion_ids": linked_asns,
            "summary_note": f"{linked_elems} model element(s), {len(linked_asns)} assertion(s)",
        }
        if cq.get("category"):
            entry["category"] = cq["category"]
        if cq.get("previous_question"):
            entry["previous_question"] = cq["previous_question"]
        cq_coverage.append(entry)
    return {
        "ok": not report.errors,
        "promotion_ready": bool(report.promotion and report.promotion.get("ready")),
        "readiness": readiness_level(report.errors),
        "review": report.review_counts,
        "cq_coverage": cq_coverage,
        "conflicts": conflicts,
        "stale_assertions_count": sum(1 for a in assertions if a.get("needs_re_review")),
        "filtered": filtered,
    }


# Apply active Human / BAE overrides as top-precedence sources of truth.
def _apply_human_overrides(
    overrides: list[dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    conflicts: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], int]:
    """Attach BAE overrides to target concepts and resolve superseded conflicts."""
    active = [o for o in overrides if isinstance(o, dict) and o.get("status") == "active"]
    superseded_by: dict[str, str] = {}
    for ovr in active:
        target = ovr.get("target_id")
        if isinstance(target, str) and target in nodes:
            nodes[target].setdefault("human_overrides", []).append(ovr)
            nodes[target]["has_human_override"] = True
        for aid in ovr.get("supersedes_assertion_ids") or []:
            superseded_by[str(aid)] = str(ovr["id"])
    for aid, oid in superseded_by.items():
        if f"assertion:{aid}" in nodes:
            nodes[f"assertion:{aid}"]["superseded_by_override"] = oid
            nodes[f"assertion:{aid}"]["disputed"] = False
    for edge in edges:
        if edge.get("assertion_id") in superseded_by:
            edge["superseded_by_override"] = superseded_by[edge["assertion_id"]]
            edge["disputed"] = False
    open_conflicts: list[dict[str, str]] = []
    resolved_conflicts: list[dict[str, str]] = []
    for c in conflicts:
        if c["assertion_id"] in superseded_by or c["target_id"] in superseded_by:
            oid = superseded_by.get(c["assertion_id"]) or superseded_by.get(c["target_id"])
            resolved_conflicts.append({**c, "resolved_by_override": str(oid)})
        else:
            open_conflicts.append(c)
    return open_conflicts, resolved_conflicts, len(active)


# Load exact and weak aliases from `aliases.json` and `ontology.yaml` for viewer search.
def _load_aliases_maps(area_dir: Path, doc: dict[str, Any]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return `(exact_by_id, weak_by_id)` from `aliases.json` and `ontology.yaml`."""
    exact: dict[str, set[str]] = {}
    weak: dict[str, set[str]] = {}
    raw_ont_aliases = doc.get("aliases")
    if isinstance(raw_ont_aliases, dict):
        for nid, vals in raw_ont_aliases.items():
            if isinstance(vals, list):
                exact.setdefault(str(nid), set()).update(str(v).strip() for v in vals if str(v).strip())
    aliases_file = area_dir / "aliases.json"
    if aliases_file.is_file():
        raw = json.loads(aliases_file.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for canonical, entries in raw.items():
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    if not isinstance(entry, dict) or not isinstance(entry.get("literal_form"), str):
                        continue
                    lit = entry["literal_form"].strip()
                    if not lit:
                        continue
                    if entry.get("predicate") == "exact":
                        exact.setdefault(str(canonical), set()).add(lit)
                    else:
                        weak.setdefault(str(canonical), set()).add(lit)
    return (
        {k: sorted(v) for k, v in exact.items() if v},
        {k: sorted(v) for k, v in weak.items() if v},
    )


# Assemble the canonical, byte-deterministic graph JSON payload.
def _fold_system_twins(nodes: dict[str, dict[str, Any]], edges: list[dict[str, str]]) -> list[str]:
    """Merge a schema entity into the system of the same name (entity:OrderService into resource:OrderService)."""
    twins = {
        nid: "resource:" + nid.split(":", 1)[1]
        for nid, n in nodes.items()
        if n["type"] == "entity" and ("resource:" + nid.split(":", 1)[1]) in nodes
    }
    for old, new in twins.items():
        entity, system = nodes.pop(old), nodes[new]
        for field in ("definition", "description"):
            if entity.get(field) and not system.get(field) and not system.get("description"):
                system["description"] = entity[field]
        system.setdefault("serves", entity.get("serves"))
    kept = []
    for e in edges:
        e["source"] = twins.get(e["source"], e["source"])
        e["target"] = twins.get(e["target"], e["target"])
        if e["source"] != e["target"]:
            kept.append(e)
    edges[:] = kept
    return sorted(twins)


def build_graph(
    doc: dict[str, Any],
    sources_by_id: dict[str, dict[str, Any]],
    assertions: list[dict[str, Any]],
    max_classification: str = "internal",
    omit_restricted: bool = False,
    overrides: list[dict[str, Any]] | None = None,
    viewer: dict[str, Any] | None = None,
    descriptions: dict[str, str] | None = None,
    qa_catalogue: list[dict[str, Any]] | None = None,
    aliases: dict[str, list[str]] | None = None,
    weak_aliases: dict[str, list[str]] | None = None,
    overview: dict[str, Any] | None = None,
    learning: dict[str, Any] | None = None,
    kinds: dict[str, str] | None = None,
    titles: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate ontology, filter assertions, apply BAE overrides, and build graph.

    `viewer` is the optional `viewer:` block of `ontology-area.yaml` (source categories for the report).
    """
    report = validate(doc, check_promotion=True)
    kept_sources, kept_assertions, omitted = filter_by_classification(
        sources_by_id, assertions, max_classification=max_classification, omit_restricted=omit_restricted
    )
    promo_status, blocked_reasons = _promo_status_map(report.promotion)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    _add_ontology_nodes_and_edges(doc, nodes, edges, promo_status, blocked_reasons)
    conflicts = _add_assertion_nodes_and_edges(kept_sources, kept_assertions, nodes, edges)
    _fold_system_twins(nodes, edges)
    open_conflicts, resolved_conflicts, active_override_count = _apply_human_overrides(
        overrides or [], nodes, edges, conflicts
    )
    unique_edges = {e["id"]: e for e in edges}
    sorted_edges = sorted(unique_edges.values(), key=lambda e: (e["source"], e["type"], e["target"], e["id"]))
    _attach_concept_degrees(nodes, sorted_edges)
    if descriptions:
        for nid, desc in descriptions.items():
            if nid in nodes and desc and not nodes[nid].get("description") and not nodes[nid].get("definition"):
                nodes[nid]["description"] = str(desc).strip()
    if aliases:
        for nid, forms in aliases.items():
            if nid in nodes and forms:
                nodes[nid]["aliases"] = sorted(set(forms))
    if weak_aliases:
        for nid, forms in weak_aliases.items():
            if nid in nodes and forms:
                nodes[nid]["weak_aliases"] = sorted(set(forms))
    if kinds:
        for nid, kind in kinds.items():
            if nid in nodes and kind:
                nodes[nid]["kind"] = str(kind)
    for node in nodes.values():
        if node["type"] not in META_NODE_TYPES:
            node.setdefault("display_label", humanize_id(node["id"]))
            if titles and titles.get(node["id"]):
                node["display_label"] = node["label"] = titles[node["id"]]
    sorted_nodes = sorted(nodes.values(), key=lambda n: (NODE_TYPE_ORDER.get(n["type"], 99), n["id"]))
    filtered_info = {"max_classification": max_classification, **omitted}
    ont = doc.get("ontology") or {}
    summary = _build_summary(doc, report, kept_assertions, sorted_edges, open_conflicts, filtered_info)
    summary["human_overrides_count"] = active_override_count
    summary["resolved_conflicts"] = resolved_conflicts
    summary["provenance"] = {
        "parser_extracted": sum(1 for a in kept_assertions if a.get("established_by") == "parser"),
        "agent_proposed": sum(1 for a in kept_assertions if a.get("established_by") == "agent_proposed"),
        "policy": sum(1 for a in kept_assertions if a.get("authority_role") == "policy"),
        "configuration": sum(1 for a in kept_assertions if a.get("authority_role") == "configuration"),
        "observation": sum(1 for a in kept_assertions if a.get("authority_role") == "observation"),
        "verification": sum(1 for a in kept_assertions if a.get("authority_role") == "verification"),
    }
    fp_hash = hashlib.sha256(
        json.dumps(
            {
                "name": ont.get("name", "unknown"),
                "version": str(ont.get("version", "0.0.0")),
                "max_classification": max_classification,
                "nodes": [n["id"] for n in sorted_nodes],
                "edges": [e["id"] for e in sorted_edges],
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:12]
    summary["export_fingerprint"] = fp_hash
    summary["counts"] = first_page_counts(sorted_nodes, sorted_edges, summary)
    overview = dict(overview or {})
    overview["example"] = worked_example(sorted_nodes, sorted_edges, overview.get("featured_concept"))
    overview["learning"] = learning if learning is not None else load_learning(None)[0]
    return {
        "schema_version": GRAPH_SCHEMA_VERSION,
        "mode": "draft",
        "ontology": {
            "name": ont.get("name", "unknown"),
            "version": str(ont.get("version", "0.0.0")),
            "domain": ont.get("domain", ""),
            "status": ont.get("status", "draft"),
            "abox_source": (doc.get("abox") or {}).get("source", "unknown"),
        },
        "summary": summary,
        "overview": overview or {},
        "viewer": viewer or {},
        "qa_catalogue": qa_catalogue or [],
        "nodes": sorted_nodes,
        "edges": sorted_edges,
        "diagnostics": {
            "errors": report.errors,
            "warnings": report.warnings,
            "blocked": (report.promotion or {}).get("blocked", []),
        },
    }


# Smaller copy of the graph for the HTML report only: edge citations live once, on the assertion node.
def slim_graph(graph: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of `graph` whose edges drop `evidence_refs` when their assertion node holds them.

    The report reads an edge's citations from `assertion:<id>` when the edge has none; the JSON file is unchanged.
    """
    held = {n["id"] for n in graph["nodes"] if n["type"] == "assertion" and n.get("evidence_refs")}
    slim_edges = [
        {k: v for k, v in e.items() if k != "evidence_refs"}
        if e.get("assertion_id") and f"assertion:{e['assertion_id']}" in held else e
        for e in graph["edges"]
    ]
    return {**graph, "edges": slim_edges}


# Read the optional `viewer:` block (source categories) from the area manifest.
def _manifest_viewer(manifest: str | None) -> dict[str, Any]:
    """Return the manifest's `viewer` mapping, or an empty dict."""
    if not manifest:
        return {}
    doc = load_yaml_file(Path(manifest).resolve())
    block = doc.get("viewer") if isinstance(doc, dict) else None
    block = block if isinstance(block, dict) else {}
    for warning in viewer_warnings(block):
        print(f"warning: viewer: {warning}", file=sys.stderr)
    return block


# Type families the viewer can group by (keep in step with FAMILY_STYLE in scripts/viewer/src/config.js).
VIEWER_FAMILIES = {
    "resource", "application", "platform", "interface", "capability", "workflow", "step", "function", "topic",
    "policy", "rule", "legal", "access", "actor", "schema", "initiative", "area",
}


# Describe problems in `viewer.perspectives` and `viewer.family_labels`; the viewer ignores bad entries.
def viewer_warnings(viewer: dict[str, Any]) -> list[str]:
    """Return one message per malformed or ignored perspective or family label."""
    out: list[str] = []
    seen = {"concepts", "provenance"}
    persp = viewer.get("perspectives")
    if persp is not None and not isinstance(persp, list):
        out.append("`perspectives` must be a list; the defaults are used")
    for p in persp if isinstance(persp, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("key"), str) or not isinstance(p.get("label"), str):
            out.append(f"perspective {p!r} needs a string `key` and `label`; ignored")
            continue
        if p["key"] in seen:
            out.append(f"perspective key `{p['key']}` is reserved or repeated; ignored")
        seen.add(p["key"])
        fams = p.get("families") if isinstance(p.get("families"), list) else []
        unknown = [f for f in fams if f not in VIEWER_FAMILIES]
        if unknown:
            out.append(f"perspective `{p['key']}` has unknown families {unknown}; ignored")
        if not [f for f in fams if f in VIEWER_FAMILIES]:
            out.append(f"perspective `{p['key']}` has no known families; dropped")
    labels = viewer.get("family_labels")
    for fam in labels if isinstance(labels, dict) else []:
        if fam not in VIEWER_FAMILIES:
            out.append(f"family label for unknown family `{fam}` ignored")
    return out


# Read optional title and `overview:` brief metadata from the area manifest.
def _manifest_overview(manifest: str | None) -> dict[str, Any]:
    """Return the manifest's `overview` metadata plus top-level `title`, or an empty dict."""
    if not manifest:
        return {}
    doc = load_yaml_file(Path(manifest).resolve())
    if not isinstance(doc, dict):
        return {}
    block = doc.get("overview")
    out: dict[str, Any] = dict(block) if isinstance(block, dict) else {}
    if isinstance(doc.get("title"), str) and doc["title"].strip() and not out.get("title"):
        out["title"] = doc["title"].strip()
    return out


# Learning resource for the "Learn ontologies" view: the bundled seed plus any area override.
def _learning_for(manifest: str | None) -> dict[str, Any]:
    """Return the merged learning nodes for the area, printing override problems as warnings."""
    area_dir = Path(manifest).resolve().parent if manifest else None
    mdoc = load_yaml_file(Path(manifest).resolve()) if manifest else None
    viewer = mdoc.get("viewer") if isinstance(mdoc, dict) and isinstance(mdoc.get("viewer"), dict) else None
    doc, problems = load_learning(area_dir, viewer)
    for p in problems:
        print(f"warning: {p}", file=sys.stderr)
    return doc


# Inject safely escaped JSON into the prebuilt offline viewer HTML template.
def render_html(graph: dict[str, Any], template_path: Path = TEMPLATE_HTML) -> str:
    """Return standalone offline HTML containing the embedded graph JSON."""
    template = template_path.read_text(encoding="utf-8")
    payload = (
        json.dumps(graph, sort_keys=True)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    return template.replace("__ONTOLOGY_GRAPH_JSON__", payload, 1)


# Resolve input/output paths from `--manifest` plus explicit CLI overrides.
def resolve_io_paths(args: argparse.Namespace) -> dict[str, Path | None]:
    """Return resolved paths dict `{ontology, sources, assertions, out_json, out_html}`."""
    paths: dict[str, Path | None] = {
        "ontology": None, "sources": None, "assertions": None, "overrides": None,
        "out_json": None, "out_html": None,
    }
    if args.manifest:
        mpath = Path(args.manifest).resolve()
        mdoc = load_yaml_file(mpath)
        mp = mdoc.get("paths") if isinstance(mdoc, dict) and isinstance(mdoc.get("paths"), dict) else {}
        base = mpath.parent
        for key, mkey in [
            ("ontology", "ontology"), ("sources", "sources"), ("assertions", "assertions"),
            ("overrides", "overrides"), ("out_json", "graph"), ("out_html", "report"),
        ]:
            if isinstance(mp.get(mkey), str):
                paths[key] = (base / mp[mkey]).resolve()
        if paths["overrides"] is None and (base / "overrides.json").exists():
            paths["overrides"] = (base / "overrides.json").resolve()
    for key in ("ontology", "sources", "assertions", "overrides", "out_json", "out_html"):
        val = getattr(args, key, None)
        if val:
            paths[key] = Path(val).resolve()
    return paths


# Build the command line parser.
def build_parser() -> argparse.ArgumentParser:
    """Return CLI argument parser supporting --manifest and standalone overrides."""
    parser = argparse.ArgumentParser(description="Export ontology graph JSON and offline D3 HTML report.")
    parser.add_argument("--meta-only", action="store_true",
                        help="write only the standalone meta-ontology page (outputs/meta-ontology.html, git-ignored); "
                             "takes export_learning_page.py's --input and --out")
    parser.add_argument("--manifest", help="path to ontology-area.yaml workspace manifest")
    parser.add_argument("--ontology", help="override path to ontology.yaml")
    parser.add_argument("--sources", help="override path to sources.yaml")
    parser.add_argument("--assertions", help="override path to assertions.json")
    parser.add_argument("--overrides", help="override path to overrides.json (BAE/SME overrides)")
    parser.add_argument("--descriptions", help="optional JSON map of concept_id -> short description")
    parser.add_argument("--learning-records", action="store_true",
                        help="Prepare optional local education records on canonical area export")
    parser.add_argument("--out-json", help="override output path for ontology.graph.json")
    parser.add_argument("--out-html", help="override output path for standalone HTML report")
    parser.add_argument("--max-classification", default="internal", choices=sorted(EXPORT_CLASSIFICATIONS))
    parser.add_argument("--html-payload", choices=["full", "slim"], default="full",
                        help="slim drops citations on non-direct edges from the HTML copy only")
    parser.add_argument("--omit-restricted", action="store_true", help="explicitly omit items above max-classification")
    parser.add_argument("--require-wave", action="store_true",
                        help="refuse unless the area's wave gate allows the final export (needs --manifest)")
    return parser


# Refresh an existing vector index so nobody has to remember a second command.
def _refresh_search_index(manifest: str | None, out_json: Path | None) -> str | None:
    """Return None if the area has no index, else `refreshed` or why it was not."""
    if not manifest or out_json is None:
        return None
    from workspace import DEFAULT_PATHS

    area_dir = Path(manifest).resolve().parent
    doc = load_yaml_file(Path(manifest))
    declared = (doc.get("paths") or {}).get("graph") if isinstance(doc, dict) else None
    graph_path = (area_dir / (declared or DEFAULT_PATHS["graph"])).resolve()
    if out_json.resolve() != graph_path or not (area_dir / "outputs" / "search" / "claims.npz").exists():
        return None
    script = Path(__file__).resolve().parents[2] / "querying-ontologies" / "scripts" / "semantic_index.py"
    if not script.is_file():
        return "not refreshed: querying-ontologies is not installed"
    result = subprocess.run([sys.executable, str(script), "--manifest", str(manifest)], capture_output=True, text=True)
    if result.returncode == 0:
        return "refreshed"
    return f"not refreshed, keyword search will be used: {(result.stderr.strip().splitlines() or ['unknown error'])[-1]}"


# A saved answer is free text written from its claims, so it is only as visible as they are.
def split_releasable_answers(
    answers: list[Any], graph: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Return `(answers_to_embed, withheld_ids)`; withhold any answer citing a claim not in `graph`."""
    visible = {n["id"].removeprefix("assertion:") for n in graph["nodes"] if n.get("type") == "assertion"}
    filtered = graph["summary"].get("filtered") or {}
    omitted = bool(filtered.get("omitted_sources") or filtered.get("omitted_assertions"))
    kept: list[dict[str, Any]] = []
    withheld: list[str] = []
    for answer in answers:
        if not isinstance(answer, dict):
            continue
        cited = answer.get("claim_ids") or []
        # Without citations nothing shows what the text rests on, so it cannot go in a reduced export.
        if set(map(str, cited)) <= visible and (cited or not omitted):
            kept.append(answer)
        else:
            withheld.append(str(answer.get("id", "?")))
    return kept, withheld


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Load inputs, build graph, write JSON and/or HTML, and return exit code."""
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--meta-only" in raw:
        # Standalone meta-ontology page: no area inputs, only the learning resource (export_learning_page.py).
        from export_learning_page import main as learning_main

        return learning_main([a for a in raw if a != "--meta-only"])
    args = build_parser().parse_args(argv)
    if yaml is None:
        print("PyYAML is required: pip install -r requirements.txt", file=sys.stderr)
        return EXIT_UNREADABLE
    if args.require_wave:
        from workflow_gate import blocked_reason

        reason = blocked_reason(Path(args.manifest).resolve().parent, "export") if args.manifest else "--manifest is required"
        if reason:
            print(f"export blocked by wave gate: {reason}", file=sys.stderr)
            return EXIT_ERRORS
    try:
        if args.learning_records and (not args.manifest or args.out_json):
            print("--learning-records requires the manifest graph destination", file=sys.stderr)
            return EXIT_ERRORS
        io_paths = resolve_io_paths(args)
        if io_paths["ontology"] is None:
            print("Provide --manifest or --ontology", file=sys.stderr)
            return EXIT_ERRORS
        doc = load_yaml_file(io_paths["ontology"])
        sources_by_id, assertions, asn_errors = load_and_validate_assertions(
            io_paths["sources"], io_paths["assertions"]
        )
        if asn_errors:
            print(json.dumps({"ok": False, "assertion_errors": asn_errors}, indent=2), file=sys.stderr)
            return EXIT_ERRORS
        overrides_list: list[dict[str, Any]] = []
        if io_paths["overrides"] and io_paths["overrides"].exists():
            ovr_doc = json.loads(io_paths["overrides"].read_text(encoding="utf-8"))
            ovr_errors = validate_overrides_doc(ovr_doc)
            if ovr_errors:
                print(json.dumps({"ok": False, "override_errors": ovr_errors}, indent=2), file=sys.stderr)
                return EXIT_ERRORS
            overrides_list = ovr_doc.get("overrides", [])
            known_ids = {a["id"] for a in assertions}
            unknown = sorted({
                str(aid) for o in overrides_list if o.get("status") == "active"
                for aid in o.get("supersedes_assertion_ids") or [] if str(aid) not in known_ids
            })
            if unknown:
                message = f"active override supersedes unknown assertion ids: {', '.join(unknown)}"
                print(json.dumps({"ok": False, "override_errors": [{"where": "overrides", "message": message}]}),
                      file=sys.stderr)
                return EXIT_ERRORS
        desc_path = Path(args.descriptions) if args.descriptions else (
            Path(args.manifest).resolve().parent / "concept_descriptions.json"
            if args.manifest
            else io_paths["ontology"].parent / "concept_descriptions.json"
        )
        descriptions_map: dict[str, str] = {}
        if desc_path.exists():
            raw_desc = json.loads(desc_path.read_text(encoding="utf-8"))
            if isinstance(raw_desc, dict):
                descriptions_map = {str(k): str(v) for k, v in raw_desc.items() if isinstance(v, str) and v.strip()}
        qa_path = desc_path.parent / "qa_catalogue.json"
        qa_list: list[dict[str, Any]] = []
        if qa_path.exists():
            raw_qa = json.loads(qa_path.read_text(encoding="utf-8"))
            if isinstance(raw_qa, list):
                qa_list = [q for q in raw_qa if isinstance(q, dict)]
        exact_aliases, weak_aliases = _load_aliases_maps(desc_path.parent, doc)
        kinds_path = desc_path.parent / "node-kinds.json"
        kinds_map = json.loads(kinds_path.read_text(encoding="utf-8")).get("kinds", {}) if kinds_path.is_file() else {}
        titles_path = desc_path.parent / "titles.json"
        titles_map = json.loads(titles_path.read_text(encoding="utf-8")) if titles_path.is_file() else {}
        graph = build_graph(
            doc, sources_by_id, assertions,
            max_classification=args.max_classification,
            omit_restricted=args.omit_restricted,
            overrides=overrides_list,
            viewer=_manifest_viewer(args.manifest),
            descriptions=descriptions_map,
            qa_catalogue=qa_list,
            aliases=exact_aliases,
            weak_aliases=weak_aliases,
            overview=_manifest_overview(args.manifest),
            learning=_learning_for(args.manifest),
            kinds=kinds_map,
            titles=titles_map,
        )
    except RestrictedExportError as exc:
        print(json.dumps({"ok": False, "error": str(exc), "blocked_sources": exc.source_ids}, indent=2), file=sys.stderr)
        return EXIT_ERRORS
    except (OSError, UnicodeDecodeError, DuplicateKeyError, yaml.YAMLError, json.JSONDecodeError) as exc:
        print(f"export load error: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE

    if io_paths["out_json"]:
        io_paths["out_json"].parent.mkdir(parents=True, exist_ok=True)
        io_paths["out_json"].write_text(json.dumps(graph, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    answers_withheld: list[str] = []
    if io_paths["out_html"]:
        io_paths["out_html"].parent.mkdir(parents=True, exist_ok=True)
        html_graph = slim_graph(graph) if args.html_payload == "slim" else dict(graph)
        answers_path = desc_path.parent / "answers.json"
        if answers_path.is_file():
            raw_ans = json.loads(answers_path.read_text(encoding="utf-8"))
            ans_list = raw_ans.get("answers", []) if isinstance(raw_ans, dict) else []
            if isinstance(ans_list, list) and ans_list:
                kept_answers, answers_withheld = split_releasable_answers(ans_list, graph)
                if kept_answers:
                    html_graph["answers"] = kept_answers
        io_paths["out_html"].write_text(render_html(html_graph), encoding="utf-8")
    learning_status = None
    if args.manifest and not args.out_json and io_paths["out_json"]:
        try:
            learning_status = publish_learning(Path(args.manifest).resolve().parent, graph, args.learning_records)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"Learning records could not be prepared: {exc}", file=sys.stderr)
            return EXIT_ERRORS
    search_index = _refresh_search_index(args.manifest, io_paths["out_json"])
    print(json.dumps({
        "ok": True,
        **({"learning_records": learning_status} if learning_status else {}),
        **({"search_index": search_index} if search_index else {}),
        **({"answers_withheld": answers_withheld} if answers_withheld else {}),
        "nodes": len(graph["nodes"]),
        "edges": len(graph["edges"]),
        "out_json": str(io_paths["out_json"]) if io_paths["out_json"] else None,
        "out_html": str(io_paths["out_html"]) if io_paths["out_html"] else None,
    }, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
