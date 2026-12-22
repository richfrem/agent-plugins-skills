"""
claim_search.py
===============

Purpose:
    Rank every visible claim in a knowledge area against a plain-language query
    (BM25 keyword ranking). Read-only, deterministic, standard library only.

Key Input Dependencies:
    query_ontology.py (area loading, visibility check, citations).

Script/Function Index:
    _terms              tokenise text and fold simple plurals
    _claim_text         searchable text of one claim
    rank_claims         BM25 scores for claim documents
    search_claims       load an area and return the ranked result packet
    format_search       short text view of the packet
"""

import math
from collections import Counter
from pathlib import Path
from typing import Any

import query_ontology as q

BM25_K1 = 1.2
BM25_B = 0.75
# Words that carry a question's grammar, not its subject. Concept lookup keeps its own shorter list.
QUESTION_WORDS = frozenset(
    "and or be can could should would will if it its we us you your they their this that these those "
    "with without instead than then there here when which who why big much many get out up run".split()
)


# Tokenise like concept lookup, then fold simple plurals so "subnets" finds "subnet".
def _terms(text: str) -> list[str]:
    """Return search terms for `text`."""
    out: list[str] = []
    for word in q._normalize_text(text).split():
        if word in q.QUERY_STOP_WORDS or word in QUESTION_WORDS:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


# Join what a reader would recognise a claim by.
def _claim_text(asn: dict[str, Any], labels: dict[str, str], aliases: dict[str, list[str]]) -> str:
    """Return endpoint names, aliases, relationship, label, value and excerpts."""
    parts: list[str] = [str(asn.get("relationship", "")), str(asn.get("label", ""))]
    for key in ("subject", "object"):
        node_id = str(asn.get(key) or "")
        parts.append(node_id.split(":", 1)[-1])
        parts.append(labels.get(node_id, ""))
        parts.extend(aliases.get(node_id, []))
    if "value" in asn:
        parts.append(str(asn["value"]))
    parts.extend(str(r.get("excerpt", "")) for r in asn.get("evidence_refs", []) if isinstance(r, dict))
    return " ".join(parts)


# Score documents with BM25; only documents sharing a query term are returned.
def rank_claims(docs: dict[str, list[str]], query_terms: list[str]) -> list[tuple[str, float, list[str]]]:
    """Return `(id, score, matched_terms)` sorted by score, then ID."""
    if not docs or not query_terms:
        return []
    counts = {aid: Counter(terms) for aid, terms in docs.items()}
    average = sum(len(t) for t in docs.values()) / len(docs) or 1.0
    wanted = sorted(set(query_terms))
    idf = {}
    for term in wanted:
        found = sum(1 for c in counts.values() if term in c)
        idf[term] = math.log(1 + (len(docs) - found + 0.5) / (found + 0.5))
    ranked = []
    for aid, count in counts.items():
        matched = [t for t in wanted if t in count]
        if not matched:
            continue
        norm = BM25_K1 * (1 - BM25_B + BM25_B * len(docs[aid]) / average)
        score = sum(idf[t] * count[t] * (BM25_K1 + 1) / (count[t] + norm) for t in matched)
        ranked.append((aid, round(score, 4), matched))
    return sorted(ranked, key=lambda r: (-r[1], r[0]))


# Search all visible claims, after the same visibility check as every other operation.
def search_claims(
    query: str,
    manifest: Path | None = None,
    repo: Path | None = None,
    area: str | None = None,
    max_assertions: int = q.DEFAULT_MAX_ASSERTIONS,
) -> dict[str, Any]:
    """Return ranked claims with citations, or an error payload."""
    terms = _terms(query)
    if not terms or max_assertions < 1:
        return {"ok": False, "status": "invalid_request",
                "message": "Search needs query words and --max-assertions of at least 1."}
    mpath, err = q.resolve_manifest(manifest, repo, area)
    if err is not None or mpath is None:
        return err or {"ok": False, "status": q.QUERY_STATUS_MISSING_INPUTS, "message": "Unable to resolve manifest."}
    mdoc, paths = q._load_area_paths(mpath)
    graph, gerr = q._load_graph_payload(mpath, paths["graph"])
    if gerr is not None or graph is None:
        return gerr or {"ok": False, "status": q.QUERY_STATUS_MISSING_INPUTS, "message": "Unable to load graph."}
    hidden = q._check_current_visibility(graph, paths)
    if hidden is not None:
        return hidden
    staleness = q._check_graph_staleness(paths["graph"], paths)
    max_cls, sources, assertions = q._load_allowed_companions(graph, paths)
    aliases, _weak = q._collect_all_aliases(paths)
    labels = {str(n["id"]): str(n.get("label", "")) for n in graph.get("nodes", [])}
    active = {aid: a for aid, a in assertions.items() if not a.get("superseded_by_override")}
    ranked = rank_claims({aid: _terms(_claim_text(a, labels, aliases)) for aid, a in active.items()}, terms)
    conflicts = q._index_conflicts_by_assertion(graph)
    results = []
    for aid, score, matched in ranked[:max_assertions]:
        asn = active[aid]
        edge = {"assertion_id": aid, "type": asn.get("relationship", ""), "disputed": asn.get("disputed")}
        record = q._build_assertion_record(edge, asn, sources, conflicts)
        record.update(score=score, matched_terms=matched, label=asn.get("label"),
                      subject_label=labels.get(str(asn.get("subject")), ""))
        if "value" in asn:
            record["value"] = asn["value"]
        else:
            record["object_label"] = labels.get(str(asn.get("object")), "")
        results.append(record)
    return {
        "ok": True,
        "op": "search",
        "status": q.QUERY_STATUS_MATCHED if results else q.QUERY_STATUS_NO_MATCH,
        "query": query,
        "export_metadata": q._build_export_metadata(mdoc, mpath, paths["graph"], graph, max_cls, staleness),
        "results": results,
        "claims_searched": len(active),
        "total_matches": len(ranked),
        "truncated": len(ranked) > len(results),
    }


# Render the packet for a terminal.
def format_search(packet: dict[str, Any]) -> str:
    """Return one block per ranked claim."""
    if not packet.get("ok"):
        return f"ERROR ({packet.get('status')}): {packet.get('message')}"
    lines = [f"Search: {packet['query']} | {packet['total_matches']} matches in {packet['claims_searched']} claims"
             f" | Stale graph: {packet['export_metadata']['stale_graph']}"]
    for rank, item in enumerate(packet["results"], 1):
        target = item["value"] if "value" in item else item.get("object_label") or item.get("object")
        flag = " [disputed]" if item["disputed"] or item["conflicts"] else ""
        lines.append(f"{rank}. {item['id']}{flag}: {item['subject_label'] or item['subject']}"
                     f" {item['relationship']} {target}")
        for cite in item["evidence"][:1]:
            lines.append(f"   {cite.get('source_id')} @ {cite.get('revision')}: {str(cite.get('excerpt', ''))[:200]}")
    return "\n".join(lines)
