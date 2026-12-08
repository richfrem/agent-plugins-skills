"""First-page data for the report viewer: headline counts and one worked example.

Called from export_ontology_graph.build_graph after concept degrees, descriptions and aliases are attached.
Deterministic: no model calls, no timestamps, stable ordering.
"""
from __future__ import annotations

import re
from typing import Any

META = {"competency_question", "assertion", "source"}
_CAMEL_LOWER = re.compile(r"([a-z0-9])([A-Z])")
_CAMEL_ACRONYM = re.compile(r"([A-Z]+)([A-Z][a-z])")
_CODE_CHARS = re.compile(r"[$`{}=<>|\\]|//|\w+\(|\w+_\w+")
EXAMPLE_NEIGHBOURS = 6
EXAMPLE_SENTENCES = 3


# Turn an ID such as `resource:AKSClusterNodePool` into "AKS Cluster Node Pool".
def humanize_id(nid: str) -> str:
    """Return a readable name for a node ID (CamelCase and snake_case split, acronyms kept)."""
    tail = str(nid).split(":", 1)[-1]
    tail = _CAMEL_ACRONYM.sub(r"\1 \2", _CAMEL_LOWER.sub(r"\1 \2", tail))
    return re.sub(r"[_\-]+", " ", tail).strip()


# True when an evidence excerpt reads as prose a non-specialist can follow (not code or config).
def readable_excerpt(text: str | None) -> bool:
    """Prose test: 40-220 characters, 6+ words, starts with a capital, no code punctuation."""
    if not text:
        return False
    t = text.strip()
    letters = sum(ch.isalpha() or ch.isspace() for ch in t) / max(1, len(t))
    return 40 <= len(t) <= 220 and len(t.split()) >= 6 and t[0].isupper() and letters > 0.85 and not _CODE_CHARS.search(t)


# Totals the first page shows, computed once here so the viewer does no counting.
def first_page_counts(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], summary: dict[str, Any]) -> dict[str, int]:
    """Return the headline counts for the report's first page."""
    claims = [n for n in nodes if n["type"] == "assertion"]
    gating = [n for n in nodes if n.get("promotion_status") and n["promotion_status"] != "eligible" and n["type"] != "competency_question"]
    return {
        "concepts": sum(1 for n in nodes if n["type"] not in META),
        "links": len({(e["source"], e["type"], e["target"]) for e in edges if e.get("direct_concept_edge")}),
        "sources": sum(1 for n in nodes if n["type"] == "source"),
        "claims": len(claims),
        "claims_validated": sum(1 for n in claims if n.get("review_state") == "validated"),
        "claims_unreviewed": sum(1 for n in claims if n.get("review_state") == "unreviewed"),
        "questions": sum(1 for n in nodes if n["type"] == "competency_question"),
        "gating_elements": len(gating),
        "conflicts": len(summary.get("conflicts") or []),
        "stale_claims": int(summary.get("stale_assertions_count") or 0),
        "blocked": sum(1 for n in nodes if n.get("promotion_status") == "blocked"),
    }


def _name(nodes_by_id: dict[str, dict[str, Any]], nid: str) -> str:
    node = nodes_by_id.get(nid) or {}
    return node.get("display_label") or humanize_id(nid)


# Pick one concept and a few plain-language claims about it, so the first page can teach by example.
def worked_example(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], featured: str | None = None) -> dict[str, Any] | None:
    """Return `{concept_id, name, type, description, aliases, neighbours, sentences}` or None.

    Deterministic: the pinned `featured` concept, else the most connected concept that has at least two
    readable claims. Sentences prefer validated, then disputed, then distinct relationship types.
    """
    by_id = {n["id"]: n for n in nodes}
    direct = [e for e in edges if e.get("direct_concept_edge")]
    touching: dict[str, list[dict[str, Any]]] = {}
    for e in direct:
        for end in (e["source"], e["target"]):
            touching.setdefault(end, []).append(e)

    def claim(e: dict[str, Any]) -> dict[str, Any]:
        return by_id.get(f"assertion:{e.get('assertion_id')}") or {}

    def readable_edges(cid: str) -> list[dict[str, Any]]:
        return [e for e in touching.get(cid, []) if any(readable_excerpt(r.get("excerpt")) for r in claim(e).get("evidence_refs") or [])]

    if featured and featured in by_id:
        center = by_id[featured]
    else:
        ranked = sorted((n for n in nodes if n["type"] not in META), key=lambda n: (-(n.get("concept_degree") or 0), n["id"]))
        center = next((n for n in ranked if len(readable_edges(n["id"])) >= 2), ranked[0] if ranked else None)
    if not center:
        return None
    cid = center["id"]

    # Neighbours for the picture: one per relationship type first, then by how connected they are.
    neighbours: list[dict[str, str]] = []
    seen_nodes: set[str] = set()
    seen_types: set[str] = set()
    ordered = sorted(touching.get(cid, []), key=lambda e: (-(by_id.get(e["target"] if e["source"] == cid else e["source"], {}).get("concept_degree") or 0), e["id"]))
    for pass_no in (0, 1):
        for e in ordered:
            other = e["target"] if e["source"] == cid else e["source"]
            if other in seen_nodes or other == cid or (pass_no == 0 and e["type"] in seen_types):
                continue
            neighbours.append({"id": other, "name": _name(by_id, other), "type": by_id.get(other, {}).get("type", ""),
                               "relationship": e["type"], "direction": "out" if e["source"] == cid else "in",
                               "disputed": bool(e.get("disputed"))})
            seen_nodes.add(other)
            seen_types.add(e["type"])
            if len(neighbours) == EXAMPLE_NEIGHBOURS:
                break
        if len(neighbours) == EXAMPLE_NEIGHBOURS:
            break

    # Sentences: readable quote required; validated first, then disputed, then new relationship types.
    names = [n.lower() for n in [_name(by_id, cid), *(center.get("aliases") or [])] if n]

    def best_excerpt(c: dict[str, Any]) -> str:
        return next((r["excerpt"] for r in c.get("evidence_refs") or [] if readable_excerpt(r.get("excerpt"))), "")

    def rank(e: dict[str, Any]) -> tuple:
        c = claim(e)
        text = best_excerpt(c).strip()
        names_it = any(n in text.lower() for n in names)
        return (c.get("review_state") != "validated", not c.get("disputed"), not names_it, not text.endswith("."), e["type"], e["id"])

    sentences: list[dict[str, Any]] = []
    used: set[str] = set()
    candidates = sorted(readable_edges(cid), key=rank)
    for pass_no in (0, 1):  # first one claim per relationship type, then fill
        for e in candidates:
            c = claim(e)
            if c.get("id") in used or (pass_no == 0 and e["type"] in {s["relationship"] for s in sentences}):
                continue
            ref = next(r for r in c.get("evidence_refs") or [] if readable_excerpt(r.get("excerpt")))
            src = by_id.get(f"source:{ref.get('source_id')}", {})
            sentences.append({
                "assertion_id": c.get("id"), "subject": _name(by_id, e["source"]), "relationship": e["type"],
                "object": _name(by_id, e["target"]), "excerpt": ref["excerpt"].strip(),
                "source_title": src.get("label") or ref.get("source_id"), "source_id": ref.get("source_id"),
                "review_state": c.get("review_state", "unreviewed"), "disputed": bool(c.get("disputed")),
            })
            used.add(c.get("id"))
            if len(sentences) == EXAMPLE_SENTENCES:
                break
        if len(sentences) == EXAMPLE_SENTENCES:
            break

    return {
        "concept_id": cid, "name": _name(by_id, cid), "type": center["type"],
        "description": center.get("description") or center.get("definition") or "",
        "aliases": list(center.get("aliases") or [])[:4], "degree": center.get("concept_degree") or 0,
        "neighbours": neighbours, "sentences": sentences,
    }
