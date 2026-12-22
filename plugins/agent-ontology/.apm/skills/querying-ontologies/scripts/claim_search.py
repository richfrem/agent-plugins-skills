"""
claim_search.py
===============

Purpose:
    Rank every visible claim in a knowledge area against a plain-language query.
    Read-only. Keyword ranking (exact ID, phrases, BM25) needs only the standard
    library. Semantic and hybrid ranking use the optional index from semantic_index.py.

Key Input Dependencies:
    query_ontology.py (area loading, visibility check, citations).

Script/Function Index:
    _terms              tokenise text and fold simple plurals
    _claim_fields       searchable fields of one claim
    _trim               drop punctuation around a phrase or ID
    quoted_matches      claims or questions holding every quoted phrase
    _with_phrases       add adjacent word pairs so phrases score higher
    _passages           readable text per claim excerpt, used for embeddings
    rank_claims         BM25 scores for claim documents
    alternate           take the next best claim from each ranked list in turn
    merge_repeats       show claims that share the same evidence once
    load_corpus         load an area's visible, active claims after the visibility check
    search_claims       load an area and return the ranked result packet
    format_search       short text view of the packet
"""

import math
import re
from collections import Counter
from itertools import zip_longest
from pathlib import Path
from typing import Any

import query_ontology as q
import semantic_index
from learning_records import learning_handoff

STRATEGIES = ("lexical", "semantic", "hybrid")
# Cosine below this is dropped. It removes most unrelated claims, not all, so a hit is only a lead.
# A stricter value lost real matches in a small area.
MIN_COSINE = 0.55
BM25_K1 = 1.2
BM25_B = 0.75
# Sentence punctuation that can touch a quoted phrase or an ID without being part of it.
OPENING_MARKS = "([{\"“‘'`"
CLOSING_MARKS = ".,;:!?)]}\"”’'`"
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
def _claim_fields(asn_id: str, asn: dict[str, Any], labels: dict[str, str], aliases: dict[str, list[str]]) -> list[str]:
    """Return endpoint names, aliases, relationship, label, value and excerpts."""
    label = str(asn.get("label", ""))
    parts: list[str] = [str(asn.get("relationship", "")), "" if label == asn_id else label]
    for key in ("subject", "object"):
        node_id = str(asn.get(key) or "")
        parts.append(node_id.split(":", 1)[-1])
        parts.append(labels.get(node_id, ""))
        parts.extend(aliases.get(node_id, []))
    if "value" in asn:
        parts.append(str(asn["value"]))
    parts.extend(str(r.get("excerpt", "")) for r in asn.get("evidence_refs", []) if isinstance(r, dict))
    return parts


def _trim(text: str) -> str:
    """Drop surrounding spaces and sentence punctuation, keeping marks inside the text."""
    return text.strip().lstrip(OPENING_MARKS).rstrip(CLOSING_MARKS).strip()


def quoted_matches(query: str, fields: dict[str, list[str]]) -> set[str]:
    """Match complete quoted phrases within a field, without stemming or dropping stop words."""
    quoted = (_trim(t) for t in re.findall(r'["“]([^"”]+)["”]', query))
    phrases = [" ".join(t.casefold().split()) for t in quoted if t]
    if not phrases:
        return set()
    patterns = [re.compile(r"(?<!\w)" + re.escape(t) + r"(?!\w)") for t in phrases]
    found = set()
    for key, values in fields.items():
        normalized = [" ".join(value.casefold().split()) for value in values]
        if all(any(pattern.search(value) for value in normalized) for pattern in patterns):
            found.add(key)
    return found


# A pair such as "private endpoint" is rarer than its words, so BM25 rewards the phrase.
def _with_phrases(terms: list[str]) -> list[str]:
    """Return terms plus adjacent pairs."""
    return [*terms, *(f"{a} {b}" for a, b in zip(terms, terms[1:]))]


# One passage per distinct excerpt, each led by the claim itself.
def _passages(asn: dict[str, Any], labels: dict[str, str]) -> list[str]:
    """Return readable text to embed for one claim."""
    def name(key: str) -> str:
        node_id = str(asn.get(key) or "")
        return labels.get(node_id) or node_id.split(":", 1)[-1]

    target = str(asn["value"]) if "value" in asn else name("object")
    lead = f"{name('subject')} {str(asn.get('relationship', '')).replace('_', ' ')} {target}."
    excerpts = {str(r.get("excerpt", "")).strip() for r in asn.get("evidence_refs", []) if isinstance(r, dict)}
    return [f"{lead} {text}" for text in sorted(excerpts - {""})] or [lead]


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


# Alternate instead of summing ranks: a claim that is strong in one list must not lose
# to claims that are middling in both.
def alternate(*rankings: list[str]) -> list[str]:
    """Return unique IDs, taking the next best from each list in turn."""
    return list(dict.fromkeys(aid for row in zip_longest(*rankings) for aid in row if aid is not None))


# Claims often repeat one excerpt; show it once and list the others. Disputed claims always stay.
def merge_repeats(ids: list[str], corpus: dict[str, Any]) -> tuple[list[str], dict[str, list[str]]]:
    """Return `(kept_ids, {kept_id: ids_with_the_same_evidence})`."""
    first: dict[tuple[tuple[str, str], ...], str] = {}
    same: dict[str, list[str]] = {}
    kept: list[str] = []
    for aid in ids:
        asn = corpus["claims"][aid]
        key = tuple(sorted((str(r.get("source_id")), str(r.get("excerpt", ""))) for r in asn.get("evidence_refs", [])))
        protected = asn.get("disputed") or corpus["conflicts"].get(aid) or not any(text for _sid, text in key)
        if not protected and key in first:
            same.setdefault(first[key], []).append(aid)
            continue
        if not protected:
            first[key] = aid
        kept.append(aid)
    return kept, same


# Shared by search and index building, so both see exactly the same claims.
def load_corpus(
    manifest: Path | None = None, repo: Path | None = None, area: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return `(corpus, error)`; superseded and hidden claims are never included."""
    mpath, err = q.resolve_manifest(manifest, repo, area)
    if err is not None or mpath is None:
        return None, err or {"ok": False, "status": q.QUERY_STATUS_MISSING_INPUTS, "message": "Unable to resolve manifest."}
    mdoc, paths = q._load_area_paths(mpath)
    graph, gerr = q._load_graph_payload(mpath, paths["graph"])
    if gerr is not None or graph is None:
        return None, gerr or {"ok": False, "status": q.QUERY_STATUS_MISSING_INPUTS, "message": "Unable to load graph."}
    hidden = q._check_current_visibility(graph, paths)
    if hidden is not None:
        return None, hidden
    staleness = q._check_graph_staleness(paths["graph"], paths)
    ceiling, sources, assertions = q._load_allowed_companions(graph, paths)
    aliases, _weak = q._collect_all_aliases(paths)
    nodes = {str(n["id"]): n for n in graph.get("nodes", [])}
    labels = {nid: str(n.get("label", "")) for nid, n in nodes.items()}
    claims = {aid: a for aid, a in assertions.items() if not a.get("superseded_by_override")}
    superseded = set(assertions) - set(claims)
    fields = {aid: _claim_fields(aid, a, labels, aliases) for aid, a in claims.items()}
    return {
        "learning_context": learning_handoff(mpath.parent, graph),
        "manifest": mpath, "ceiling": ceiling, "sources": sources, "claims": claims, "labels": labels,
        "superseded": superseded,
        "overridden": {nid for nid, n in nodes.items() if n.get("has_human_override")},
        "fields": fields,
        "terms": {aid: _with_phrases(_terms(" ".join(parts))) for aid, parts in fields.items()},
        "passages": {aid: _passages(a, labels) for aid, a in claims.items()},
        "conflicts": q._index_conflicts_by_assertion(graph),
        "export_metadata": q._build_export_metadata(mdoc, mpath, paths["graph"], graph, ceiling, staleness),
    }, None


# Rank with the requested strategy, saying plainly when hybrid fell back to keywords.
def _rank(
    query: str, corpus: dict[str, Any], strategy: str, index_dir: Path | None,
) -> tuple[list[tuple[str, float | None]], dict[str, dict[str, Any]], str, str | None]:
    """Return `(ranked, detail_by_id, effective_strategy, fallback_reason)`."""
    detail: dict[str, dict[str, Any]] = {}
    lexical = rank_claims(corpus["terms"], _with_phrases(_terms(query))) if strategy != "semantic" else []
    words = {_trim(word) for word in query.lower().split()}
    exact = [aid for aid in corpus["claims"] if aid.lower() in words]
    lexical = [(aid, float("inf"), ["exact id"]) for aid in sorted(exact)] + [r for r in lexical if r[0] not in exact]
    phrases = quoted_matches(query, corpus.get("fields", {})) if strategy != "semantic" else set()
    if phrases:
        missing = phrases.difference(row[0] for row in lexical)
        lexical.extend((aid, 0.0, []) for aid in sorted(missing))
        lexical.sort(key=lambda row: (row[0] not in exact, row[0] not in phrases))
    for rank, (aid, _score, matched) in enumerate(lexical, 1):
        detail[aid] = {"keyword_rank": rank, "matched_terms": matched}
        if aid in phrases:
            detail[aid]["exact_phrase"] = True
    if strategy == "lexical":
        return [(aid, score) for aid, score, _m in lexical], detail, strategy, None
    try:
        target = semantic_index.index_path(corpus["manifest"].parent, index_dir)
        cosine = semantic_index.score_claims(query, corpus["passages"], corpus["ceiling"], target)
    except semantic_index.IndexUnavailable as exc:
        if strategy == "semantic":
            raise
        return [(aid, score) for aid, score, _m in lexical], detail, "lexical", str(exc)
    near = sorted(((a, s) for a, s in cosine.items() if s >= MIN_COSINE), key=lambda r: (-r[1], r[0]))
    for rank, (aid, score) in enumerate(near, 1):
        detail.setdefault(aid, {}).update(semantic_rank=rank, cosine=round(score, 4))
    if strategy == "semantic":
        return near, detail, strategy, None
    order = alternate([r[0] for r in lexical], [r[0] for r in near])
    order.sort(key=lambda aid: (aid not in exact, aid not in phrases))
    return [(aid, None) for aid in order], detail, strategy, None


# Search all visible claims, after the same visibility check as every other operation.
def search_claims(
    query: str,
    manifest: Path | None = None,
    repo: Path | None = None,
    area: str | None = None,
    max_assertions: int = q.DEFAULT_MAX_ASSERTIONS,
    strategy: str = "lexical",
    index_dir: Path | None = None,
    also: list[str] | None = None,
    corpus: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return ranked claims with citations, or an error payload.

    `also` holds rewordings: each is searched on its own and the best of every list is kept.
    """
    if not _terms(query) or max_assertions < 1 or strategy not in STRATEGIES:
        return {"ok": False, "status": "invalid_request",
                "message": "Search needs query words, a known --strategy and --max-assertions of at least 1."}
    if corpus is None:
        corpus, err = load_corpus(manifest, repo, area)
        if err is not None or corpus is None:
            return err or {"ok": False, "status": q.QUERY_STATUS_MISSING_INPUTS, "message": "Unable to load the area."}
    try:
        ranked, detail, used, reason = _rank(query, corpus, strategy, index_dir)
        others = [_rank(text, corpus, strategy, index_dir) for text in also or [] if _terms(text)]
        if others:
            for _ids, more, _used, _reason in others:
                for aid, values in more.items():
                    existing = detail.setdefault(aid, values)
                    if values.get("exact_phrase"):
                        existing["exact_phrase"] = True
                    if "exact id" in values.get("matched_terms", []):
                        existing["matched_terms"] = values["matched_terms"]
            ranked = [(aid, None) for aid in alternate(*([r[0] for r in run[0]] for run in [(ranked,), *others]))]
    except semantic_index.IndexUnavailable as exc:
        return {"ok": False, "status": "semantic_unavailable", "message": f"Semantic search cannot run: {exc}."}
    if others:
        ranked.sort(key=lambda row: ("exact id" not in detail[row[0]].get("matched_terms", []),
                                     not detail[row[0]].get("exact_phrase", False)))
    labels = corpus["labels"]
    scores = dict(ranked)
    kept, same = merge_repeats([aid for aid, _score in ranked], corpus)
    results = []
    for aid in kept[:max_assertions]:
        score = scores[aid]
        asn = corpus["claims"][aid]
        edge = {"assertion_id": aid, "type": asn.get("relationship", ""), "disputed": asn.get("disputed")}
        record = q._build_assertion_record(edge, asn, corpus["sources"], corpus["conflicts"])
        record.update(detail.get(aid, {}), score=None if score in (None, float("inf")) else round(score, 4),
                      same_evidence_ids=same.get(aid, []),
                      label=asn.get("label"), subject_label=labels.get(str(asn.get("subject")), ""),
                      has_human_override=bool({str(asn.get("subject")), str(asn.get("object"))} & corpus["overridden"]))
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
        "strategy": used,
        "requested_strategy": strategy,
        "fallback_reason": reason,
        "export_metadata": corpus["export_metadata"],
        "results": results,
        "claims_searched": len(corpus["claims"]),
        "total_matches": len(ranked),
        "truncated": len(kept) > len(results),
    }


# Render the packet for a terminal.
def format_search(packet: dict[str, Any]) -> str:
    """Return one block per ranked claim."""
    if not packet.get("ok"):
        return f"ERROR ({packet.get('status')}): {packet.get('message')}"
    lines = [f"Search: {packet['query']} | {packet['total_matches']} matches in {packet['claims_searched']} claims"
             f" | Strategy: {packet['strategy']} | Stale graph: {packet['export_metadata']['stale_graph']}"]
    if packet["fallback_reason"]:
        lines.append(f"Keyword search only: {packet['fallback_reason']}")
    for rank, item in enumerate(packet["results"], 1):
        target = item["value"] if "value" in item else item.get("object_label") or item.get("object")
        flag = " [disputed]" if item["disputed"] or item["conflicts"] else ""
        flag += " [human override on concept]" if item["has_human_override"] else ""
        lines.append(f"{rank}. {item['id']}{flag}: {item['subject_label'] or item['subject']}"
                     f" {item['relationship']} {target}")
        for cite in item["evidence"][:1]:
            lines.append(f"   {cite.get('source_id')} @ {cite.get('revision')}: {str(cite.get('excerpt', ''))[:200]}")
    return "\n".join(lines)
