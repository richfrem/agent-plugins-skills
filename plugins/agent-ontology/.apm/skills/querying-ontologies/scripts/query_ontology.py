#!/usr/bin/env python3
"""
Purpose:
    Deterministically retrieve bounded, classification-safe evidence packets
    from an existing knowledge area (`ontology-area.yaml`, `ontology.graph.json`,
    `assertions.json`, `sources.yaml`, and `ontology.yaml`) to answer ad hoc
    user questions without modifying competency questions or calling any model
    or network service.

Key Input Dependencies:
    - constants.py, yaml_loader.py, workspace.py in this folder.
    - PyYAML (`pip install -r requirements.txt`).
    - Exported `ontology.graph.json` (plus optional companion `sources.yaml`,
      `assertions.json`, and `ontology.yaml` referenced by `ontology-area.yaml`).

Usage:
    python3 scripts/query_ontology.py --manifest /path/to/ontology-area.yaml --query "Order" --json
    python3 scripts/query_ontology.py --repo /path/to/repo --area order-fulfilment --query "shipment" --json
    python3 scripts/query_ontology.py --repo /path/to/repo --query "returns" --json

Index:
    _normalize_text                    CamelCase-aware lowercase token normalization
    _query_tokens                      extract meaningful search tokens from a query
    _discover_repo_manifests           find all unique area manifests in a repository
    _resolve_named_area                match --area across workspace roots and pointers
    resolve_manifest                   resolve manifest via --manifest or --repo/--area
    _load_area_paths                   resolve graph/ontology/sources/assertions paths
    _check_graph_staleness             compare graph mtime against source input files
    _extract_graph_allowed_sets        extract permitted sources and assertions from graph
    _enrich_allowed_sources            merge source metadata from sources.yaml within scope
    _enrich_allowed_assertions         merge assertion refs from assertions.json within scope
    _load_allowed_companions           load sources/assertions strictly within graph scope
    _graph_evidence_ids                source and assertion ids carried by the graph
    _check_current_visibility          refuse a graph whose evidence is no longer visible
    _extract_synonym_terms             extract normalized alias strings from synonym entries
    _collect_ontology_aliases          gather canonical synonyms from ontology.yaml
    _area_source_category              bucket a source by the area manifest rules, then its kind
    _stamp_source_categories           set each source category and return the expected categories
    _index_node_evidence_text          collect allowed assertion text per concept node
    _score_concept_node                compute deterministic tier and score for one node
    _node_aliases                      merge ontology and graph aliases for one node
    rank_concepts                      rank concept hits (exact > alias > partial > evidence)
    _resolve_citation                  build one allowed citation entry and staleness record
    _build_assertion_record            assemble bounded assertion record with citations
    _index_conflicts_by_assertion      group graph conflict records by assertion id
    _summarize_source_categories       count citations per bucket and list missing gaps
    _collect_concept_details           gather relationships, assertions, related nodes, gaps
    _build_export_metadata             build export/staleness/classification metadata block
    _load_graph_payload                load and validate exported graph JSON
    query_knowledge_area               end-to-end deterministic retrieval entry point
    _format_text_report                render concise human-readable CLI summary
    build_parser, main                 command line interface
"""

import argparse
import json
import math
import re
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_BUILDING_SCRIPTS = Path(__file__).resolve().parents[2] / "building-ontologies" / "scripts"
if _BUILDING_SCRIPTS.is_dir() and str(_BUILDING_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_BUILDING_SCRIPTS))

from constants import (
    AUTHORITY_ROLE_PRIORITY,
    CLASSIFICATION_RANK,
    DEFAULT_MAX_ASSERTIONS,
    DEFAULT_MAX_CANDIDATES,
    DEFAULT_MAX_RELATED,
    DEFAULT_MAX_RELATIONSHIPS,
    EVIDENCE_HANDLING_NOTICE,
    EXIT_ERRORS,
    EXIT_OK,
    EXIT_UNREADABLE,
    MATCH_TIER_DEFINITION,
    MATCH_TIER_EVIDENCE_ONLY,
    MATCH_TIER_EXACT_ALIAS,
    MATCH_TIER_EXACT_CANONICAL,
    MATCH_TIER_LABELS,
    MATCH_TIER_PARTIAL_NAME,
    META_NODE_TYPES,
    QUERY_STATUS_AMBIGUOUS,
    QUERY_STATUS_AMBIGUOUS_WORKSPACE,
    QUERY_STATUS_MATCHED,
    QUERY_STATUS_MISSING_INPUTS,
    QUERY_STATUS_NO_MATCH,
    QUERY_STATUS_STALE_VISIBILITY,
    QUERY_STOP_WORDS,
)
from workspace import (
    DEFAULT_PATHS,
    DEFAULT_SEARCH_ROOTS,
    MANIFEST_FILENAME,
    _load_pointers,
    locate_workspace,
)
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml


# Normalize CamelCase and punctuation into lowercase space-separated words.
def _normalize_text(raw: str) -> str:
    """Split CamelCase and strip non-alphanumeric separators into lowercase text."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(raw or ""))
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return re.sub(r"[^a-z0-9]+", " ", spaced.lower()).strip()


# Extract non-stop query tokens for deterministic matching.
def _query_tokens(query: str) -> list[str]:
    """Return ordered meaningful tokens from `query` after stop-word removal."""
    words = _normalize_text(query).split()
    filtered = [w for w in words if w not in QUERY_STOP_WORDS]
    return filtered if filtered else words


# Discover all unique knowledge-area manifests registered or stored in a repo.
def _discover_repo_manifests(repo_root: Path) -> list[dict[str, str]]:
    """Return sorted unique `{id, title, manifest}` entries found in `repo_root`."""
    resolved = repo_root.resolve()
    seen: set[Path] = set()
    found: list[dict[str, str]] = []
    for entry in _load_pointers(resolved).values():
        mpath = Path(entry.get("manifest", ""))
        if mpath.exists() and mpath.resolve() not in seen:
            seen.add(mpath.resolve())
            found.append({
                "id": str(entry.get("id", mpath.parent.name)),
                "title": str(entry.get("title", "")),
                "manifest": str(mpath.resolve()),
            })
    for rel_root in DEFAULT_SEARCH_ROOTS:
        base = resolved / rel_root
        if not base.exists():
            continue
        for mpath in sorted(base.rglob(MANIFEST_FILENAME)):
            if mpath.resolve() in seen:
                continue
            try:
                doc = load_yaml_file(mpath)
            except Exception:
                continue
            if isinstance(doc, dict):
                seen.add(mpath.resolve())
                found.append({
                    "id": str(doc.get("id", mpath.parent.name)),
                    "title": str(doc.get("title", "")),
                    "manifest": str(mpath.resolve()),
                })
    return sorted(found, key=lambda item: (item["id"], item["manifest"]))


# Match a named area with `locate_workspace`, then by looser name matching.
def _resolve_named_area(
    repo: Path,
    area: str,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Resolve `--area` by ID or title across workspace roots and pointers."""
    loc = locate_workspace(repo, area)
    if (loc.get("found") or loc.get("ok")) and loc.get("manifest"):
        return Path(loc["manifest"]).resolve(), None
    if not loc.get("ambiguous"):
        needle = _normalize_text(area)
        discovered = _discover_repo_manifests(repo)
        id_hits = [d for d in discovered if _normalize_text(d["id"]) == needle]
        title_hits = [d for d in discovered if _normalize_text(d["title"]) == needle]
        matches = id_hits or title_hits
        if len(matches) == 1:
            return Path(matches[0]["manifest"]).resolve(), None
        if len(matches) > 1:
            return None, {
                "ok": False,
                "status": QUERY_STATUS_AMBIGUOUS_WORKSPACE,
                "message": f"Multiple knowledge areas match '{area}' in {repo}.",
                "candidates": matches,
            }
    status = QUERY_STATUS_AMBIGUOUS_WORKSPACE if loc.get("ambiguous") else QUERY_STATUS_MISSING_INPUTS
    return None, {
        "ok": False,
        "status": status,
        "message": loc.get("error", "Workspace not found"),
        "candidates": loc.get("candidates") or loc.get("matches", []),
    }


# Resolve the target `ontology-area.yaml` from --manifest or --repo/--area.
def resolve_manifest(
    manifest: Path | None,
    repo: Path | None,
    area: str | None,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Return `(manifest_path, error_payload)` where one of the two is None."""
    if manifest is not None:
        resolved = manifest.resolve()
        if resolved.exists():
            return resolved, None
        return None, {
            "ok": False,
            "status": QUERY_STATUS_MISSING_INPUTS,
            "missing_files": [str(resolved)],
            "message": f"Manifest not found: {resolved}",
        }
    if repo is None:
        return None, {
            "ok": False,
            "status": QUERY_STATUS_MISSING_INPUTS,
            "missing_files": [],
            "message": "Provide --manifest <path/to/ontology-area.yaml> or --repo <dir> [--area <name>].",
        }
    if area:
        return _resolve_named_area(repo, area)
    discovered = _discover_repo_manifests(repo)
    if len(discovered) == 1:
        return Path(discovered[0]["manifest"]).resolve(), None
    if len(discovered) > 1:
        return None, {
            "ok": False,
            "status": QUERY_STATUS_AMBIGUOUS_WORKSPACE,
            "message": f"Multiple knowledge areas found in {repo}; pass --area <id> or --manifest.",
            "candidates": discovered,
        }
    return None, {
        "ok": False,
        "status": QUERY_STATUS_MISSING_INPUTS,
        "missing_files": [str(repo.resolve() / MANIFEST_FILENAME)],
        "message": f"No knowledge-area manifest found under {repo}.",
    }


# Resolve all workspace file paths declared in `ontology-area.yaml`.
def _load_area_paths(manifest_path: Path) -> tuple[dict[str, Any], dict[str, Path]]:
    """Read manifest YAML and return `(manifest_doc, resolved_paths_map)`."""
    doc = load_yaml_file(manifest_path)
    if not isinstance(doc, dict):
        raise ValueError(f"Manifest {manifest_path} must be a YAML mapping")
    raw_paths = doc.get("paths")
    path_map = raw_paths if isinstance(raw_paths, dict) else {}
    base = manifest_path.parent
    paths: dict[str, Path] = {}
    for key, default_rel in DEFAULT_PATHS.items():
        val = path_map.get(key)
        rel = val if isinstance(val, str) else default_rel
        paths[key] = (base / rel).resolve()
    return doc, paths


# Detect whether `ontology.graph.json` is older than any source input file.
def _check_graph_staleness(graph_path: Path, paths: dict[str, Path]) -> tuple[str, bool, list[str]]:
    """Return `(graph_mtime_iso_utc, is_stale, newer_input_names)`."""
    graph_mtime = graph_path.stat().st_mtime
    iso_utc = datetime.fromtimestamp(graph_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    newer = [
        key for key in ("ontology", "sources", "assertions", "overrides")
        if paths.get(key) is not None and paths[key].exists() and paths[key].stat().st_mtime > graph_mtime + 1e-6
    ]
    return iso_utc, bool(newer), newer


# Extract permitted source and assertion records directly from the exported graph.
def _extract_graph_allowed_sets(
    graph: dict[str, Any],
    max_rank: int,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return `(allowed_sources, allowed_assertions)` present in `graph` within `max_rank`."""
    sources: dict[str, dict[str, Any]] = {}
    assertions: dict[str, dict[str, Any]] = {}
    for node in graph.get("nodes", []):
        ntype = node.get("type")
        if ntype == "source":
            cls = str(node.get("export_classification", "internal"))
            if CLASSIFICATION_RANK.get(cls, 99) <= max_rank:
                sources[str(node["id"]).removeprefix("source:")] = dict(node)
        elif ntype == "assertion":
            assertions[str(node["id"]).removeprefix("assertion:")] = dict(node)
    return sources, assertions


# Enrich allowed sources from `sources.yaml` without admitting omitted or restricted items.
def _enrich_allowed_sources(
    src_path: Path | None,
    allowed_sources: dict[str, dict[str, Any]],
    max_rank: int,
) -> None:
    """Update `allowed_sources` in place with title/locator/revision from `sources.yaml`."""
    if not src_path or not src_path.exists():
        return
    try:
        sdoc = load_yaml_file(src_path)
    except Exception:
        return
    entries = sdoc.get("sources", []) if isinstance(sdoc, dict) else []
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        sid = str(raw.get("id", ""))
        cls = str(raw.get("export_classification", "internal"))
        if sid not in allowed_sources or CLASSIFICATION_RANK.get(cls, 99) > max_rank:
            continue
        cur = allowed_sources[sid]
        cur["title"] = raw.get("title") or cur.get("label") or sid
        cur["kind"] = raw.get("kind") or cur.get("kind")
        cur["locator"] = raw.get("locator") or cur.get("locator")
        cur["revision"] = str(raw.get("revision", cur.get("revision", "")))
        cur["export_classification"] = cls
        if raw.get("summary"):
            cur["summary"] = raw["summary"]


# Enrich allowed assertions from `assertions.json` strictly within allowed source scope.
def _enrich_allowed_assertions(
    asn_path: Path | None,
    allowed_sources: dict[str, dict[str, Any]],
    allowed_assertions: dict[str, dict[str, Any]],
) -> None:
    """Update `allowed_assertions` in place while dropping refs to omitted sources."""
    if not asn_path or not asn_path.exists():
        return
    try:
        adoc = json.loads(asn_path.read_text(encoding="utf-8"))
    except Exception:
        return
    entries = adoc.get("assertions", []) if isinstance(adoc, dict) else []
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        aid = str(raw.get("id", ""))
        if aid not in allowed_assertions:
            continue
        refs = [
            r for r in raw.get("evidence_refs", [])
            if isinstance(r, dict) and str(r.get("source_id", "")) in allowed_sources
        ]
        allowed_assertions[aid]["evidence_refs"] = refs
        if raw.get("review") and not allowed_assertions[aid].get("review"):
            allowed_assertions[aid]["review"] = raw["review"]


# Load companion sources.yaml and assertions.json strictly within graph scope.
def _load_allowed_companions(
    graph: dict[str, Any],
    paths: dict[str, Path],
) -> tuple[str, dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return `(max_classification, allowed_sources, allowed_assertions)`."""
    summary = graph.get("summary")
    filtered = summary.get("filtered", {}) if isinstance(summary, dict) else {}
    max_cls = str(filtered.get("max_classification", "internal"))
    max_rank = CLASSIFICATION_RANK.get(max_cls, CLASSIFICATION_RANK["internal"])
    allowed_sources, allowed_assertions = _extract_graph_allowed_sets(graph, max_rank)
    _enrich_allowed_sources(paths.get("sources"), allowed_sources, max_rank)
    _enrich_allowed_assertions(paths.get("assertions"), allowed_sources, allowed_assertions)
    return max_cls, allowed_sources, allowed_assertions


# Gather every source and assertion id whose content the exported graph carries.
def _graph_evidence_ids(graph: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Return `(source_ids, assertion_ids)` found on graph nodes and edges."""
    sources: set[str] = set()
    assertions: set[str] = set()
    for item in [*graph.get("nodes", []), *graph.get("edges", [])]:
        if item.get("type") == "source":
            sources.add(str(item.get("id", "")).removeprefix("source:"))
        elif item.get("type") == "assertion":
            assertions.add(str(item.get("id", "")).removeprefix("assertion:"))
        refs = item.get("evidence_refs") or []
        sources.update(str(r.get("source_id", "")) for r in refs if isinstance(r, dict))
    return sources, assertions


# Compare the graph's evidence with the current registry before anything is searched.
def _check_current_visibility(graph: dict[str, Any], paths: dict[str, Path]) -> dict[str, Any] | None:
    """Return an error payload when graph evidence is not visible today, else None.

    The message names no source, claim or concept, because those may now be hidden.
    """
    source_ids, assertion_ids = _graph_evidence_ids(graph)
    if not source_ids and not assertion_ids:
        return None
    blocked = {
        "ok": False,
        "status": QUERY_STATUS_STALE_VISIBILITY,
        "message": (
            "The exported graph holds evidence whose current visibility is restricted or cannot be "
            "verified. Validate the area and export the graph again before querying."
        ),
    }
    filtered = (graph.get("summary") or {}).get("filtered") or {}
    ceiling = CLASSIFICATION_RANK.get(str(filtered.get("max_classification", "internal")))
    try:
        sources_doc = load_yaml_file(paths["sources"])
        current = {
            str(s.get("id", "")): CLASSIFICATION_RANK.get(str(s.get("export_classification")))
            for s in sources_doc["sources"]
        }
        asn_path = paths.get("assertions")
        if asn_path and asn_path.exists():
            for asn in json.loads(asn_path.read_text(encoding="utf-8"))["assertions"]:
                if str(asn.get("id", "")) in assertion_ids:
                    source_ids.update(str(r.get("source_id", "")) for r in asn.get("evidence_refs") or [])
    except Exception:  # any unreadable or malformed input means visibility is unverified
        return blocked
    for sid in source_ids:
        rank = current.get(sid)
        if ceiling is None or rank is None or rank > ceiling:
            return blocked
    return None


# Extract clean alias strings from a list of string or `{system, term}` synonyms.
def _extract_synonym_terms(raw_syns: Any) -> list[str]:
    """Return deduplicated sorted alias strings from a synonym list."""
    if not isinstance(raw_syns, list):
        return []
    terms: set[str] = set()
    for syn in raw_syns:
        val = syn.get("term") if isinstance(syn, dict) else syn
        if isinstance(val, str) and val.strip():
            terms.add(val.strip())
    return sorted(terms)


# Collect recorded synonyms/aliases from `ontology.yaml` keyed by concept node id.
def _collect_ontology_aliases(ontology_path: Path | None) -> dict[str, list[str]]:
    """Return `{node_id: [alias_term, ...]}` extracted from `ontology.yaml`."""
    if not ontology_path or not ontology_path.exists():
        return {}
    try:
        doc = load_yaml_file(ontology_path)
    except Exception:
        return {}
    semantic = doc.get("semantic") if isinstance(doc, dict) else None
    if not isinstance(semantic, dict):
        return {}
    aliases: dict[str, list[str]] = {}
    for ent in semantic.get("entities", []):
        ent_id = ent.get("id") or ent.get("name") if isinstance(ent, dict) else None
        if ent_id:
            terms = _extract_synonym_terms(ent.get("synonyms"))
            if terms:
                aliases[f"entity:{ent_id}"] = terms
    return aliases


# Load area-level aliases.json separating exact aliases from related/broad/narrow aliases.
def _load_area_aliases(aliases_path: Path | None) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return `(exact_aliases, weak_aliases)` from optional `aliases.json`."""
    if not aliases_path or not aliases_path.exists():
        return {}, {}
    try:
        raw = json.loads(aliases_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, {}
    if not isinstance(raw, dict):
        return {}, {}
    exact: dict[str, list[str]] = {}
    weak: dict[str, list[str]] = {}
    for cid, entries in raw.items():
        if not isinstance(cid, str) or not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, str) and entry.strip():
                exact.setdefault(cid, []).append(entry.strip())
            elif isinstance(entry, dict):
                term = entry.get("literal_form") or entry.get("term")
                if not isinstance(term, str) or not term.strip():
                    continue
                pred = str(entry.get("predicate", "exact")).lower()
                (exact if pred == "exact" else weak).setdefault(cid, []).append(term.strip())
    return exact, weak


# Merge ontology.yaml synonyms and area-level aliases.json into exact and weak maps.
def _collect_all_aliases(paths: dict[str, Path]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return `(exact_aliases, weak_aliases)` across `ontology.yaml` and `aliases.json`."""
    exact = _collect_ontology_aliases(paths.get("ontology"))
    area_exact, area_weak = _load_area_aliases(paths.get("aliases"))
    for cid, terms in area_exact.items():
        merged = list(dict.fromkeys([*exact.get(cid, []), *terms]))
        exact[cid] = merged
    return exact, area_weak


# Classify a source the way the report viewer does (categoryOf in publishing-ontologies/scripts/viewer/src/inspector.js).
def _area_source_category(src: dict[str, Any], rules: list[dict[str, Any]]) -> str:
    """Return the explicit `category`, else the first matching manifest rule, else the source kind."""
    if src.get("category"):
        return str(src["category"])
    kind, loc = str(src.get("kind") or ""), str(src.get("locator") or "").lower()
    for rule in rules:
        match = rule.get("match") if isinstance(rule.get("match"), dict) else {}
        if kind in (match.get("kind") or []) or any(str(s).lower() in loc for s in match.get("locator_contains") or []):
            return str(rule["id"])
    return kind or "other"


# Resolve every source's category once, from the area's own settings where it has them.
def _stamp_source_categories(allowed_sources: dict[str, dict[str, Any]], viewer: Any) -> list[str]:
    """Set `source_category` on each source in place; return the categories whose absence is a gap."""
    cfg = viewer if isinstance(viewer, dict) else {}
    raw_rules, raw_expected = cfg.get("source_categories"), cfg.get("expected_categories")
    rules = [r for r in raw_rules if isinstance(r, dict) and r.get("id")] if isinstance(raw_rules, list) else []
    expected = [str(c) for c in raw_expected] if isinstance(raw_expected, list) else []
    for src in allowed_sources.values():
        src["source_category"] = _area_source_category(src, rules)
    return expected


# Index allowed evidence excerpts and relationship verbs per concept node.
def _index_node_evidence_text(
    graph: dict[str, Any],
    allowed_assertions: dict[str, dict[str, Any]],
) -> dict[str, str]:
    """Return `{concept_id: combined_evidence_text}` using only allowed assertions."""
    chunks: dict[str, list[str]] = {}
    for edge in graph.get("edges", []):
        if edge.get("direct_concept_edge"):
            aid = str(edge.get("assertion_id", ""))
            targets = (str(edge.get("source", "")), str(edge.get("target", "")))
        elif edge.get("type") == "about" and str(edge.get("source", "")).startswith("assertion:"):
            aid = str(edge["source"]).removeprefix("assertion:")
            targets = (str(edge.get("target", "")),)
        else:
            continue
        if aid and aid not in allowed_assertions:
            continue
        asn = allowed_assertions.get(aid, {})
        refs = asn.get("evidence_refs", edge.get("evidence_refs", []))
        excerpts = [str(r["excerpt"]) for r in refs if isinstance(r, dict) and r.get("excerpt")]
        text = " ".join([str(edge.get("type", "")), *excerpts])
        for nid in targets:
            chunks.setdefault(nid, []).append(text)
    return {nid: " ".join(vals) for nid, vals in chunks.items()}


# Count how many query tokens appear in normalized or compact text.
def _count_token_hits(tokens: list[str], hay: str) -> int:
    """Return number of tokens present in `hay` or its whitespace-stripped form."""
    compact = hay.replace(" ", "")
    return sum(1 for t in tokens if t in hay or t in compact)


# Compute inverse document frequency for query tokens across non-meta concepts.
def _compute_concept_idf(
    nodes: list[dict[str, Any]],
    tokens: list[str],
    exact_aliases_by_id: dict[str, list[str]],
    weak_aliases_by_id: dict[str, list[str]] | None = None,
) -> dict[str, float]:
    """Return `{token: idf_weight}` using `log(1 + N / (1 + df))`."""
    concept_nodes = [n for n in nodes if n.get("type") not in META_NODE_TYPES]
    n_total = max(1, len(concept_nodes))
    weak_map = weak_aliases_by_id or {}
    df: dict[str, int] = {t: 0 for t in tokens}
    for node in concept_nodes:
        nid = str(node["id"])
        short_id = nid.split(":", 1)[-1]
        hay = _normalize_text(" ".join([
            str(node.get("label", "")),
            short_id,
            *exact_aliases_by_id.get(nid, []),
            *weak_map.get(nid, []),
        ]))
        compact = hay.replace(" ", "")
        for t in tokens:
            if t in hay or t in compact:
                df[t] += 1
    return {t: math.log(1.0 + n_total / (1.0 + df[t])) for t in tokens}


# Score one concept node deterministically against a normalized query.
def _score_concept_node(
    node: dict[str, Any],
    norm_query: str,
    compact_query: str,
    tokens: list[str],
    aliases: list[str],
    evidence_text: str,
    weak_aliases: list[str] | None = None,
    idf_map: dict[str, float] | None = None,
) -> tuple[int, float, float, int, str] | None:
    """Return `(tier, idf_score, specificity, token_hits, reason)` or None if no match."""
    short_id = str(node["id"]).split(":", 1)[-1]
    canonical_forms = [_normalize_text(str(node.get("label", ""))), _normalize_text(short_id)]
    weights = idf_map or {t: 1.0 for t in tokens}

    def _idf_sum(hay: str) -> float:
        compact = hay.replace(" ", "")
        return round(sum(weights.get(t, 1.0) for t in tokens if t in hay or t in compact), 4)

    if norm_query in canonical_forms or compact_query in [f.replace(" ", "") for f in canonical_forms]:
        return (MATCH_TIER_EXACT_CANONICAL, sum(weights.values()), 1.0, len(tokens), "exact canonical name match")

    alias_forms = [_normalize_text(a) for a in aliases]
    if norm_query in alias_forms or compact_query in [f.replace(" ", "") for f in alias_forms]:
        return (MATCH_TIER_EXACT_ALIAS, sum(weights.values()), 1.0, len(tokens), "exact recorded alias match")

    weak_forms = [_normalize_text(a) for a in (weak_aliases or [])]
    name_hay = " ".join(canonical_forms + alias_forms + weak_forms).strip()
    name_hits = _count_token_hits(tokens, name_hay)
    if name_hits == len(tokens):
        best_len = min((len(f.split()) for f in canonical_forms + alias_forms + weak_forms if f), default=len(tokens))
        return (MATCH_TIER_PARTIAL_NAME, _idf_sum(name_hay), round(min(1.0, len(tokens) / max(1, best_len)), 4), name_hits, "partial canonical/alias name match")

    def_hay = _normalize_text(f"{name_hay} {node.get('definition', '')} {node.get('tool', '')}")
    if _count_token_hits(tokens, def_hay) == len(tokens):
        return (MATCH_TIER_DEFINITION, _idf_sum(def_hay), 0.5, len(tokens), "definition/metadata match")

    ev_norm = _normalize_text(evidence_text)
    ev_hits = _count_token_hits(tokens, ev_norm)
    if ev_hits == len(tokens):
        return (MATCH_TIER_EVIDENCE_ONLY, _idf_sum(ev_norm), 0.25, ev_hits, "evidence text match only")
    if name_hits > 0:
        return (MATCH_TIER_EVIDENCE_ONLY + 1, _idf_sum(name_hay), round(name_hits / len(tokens), 4), name_hits, "partial-token name match")
    if ev_hits > 0:
        return (MATCH_TIER_EVIDENCE_ONLY + 2, _idf_sum(ev_norm), round(ev_hits / len(tokens), 4), ev_hits, "partial-token evidence match")
    return None


# Merge ontology-file aliases and graph-node synonyms for one node.
def _node_aliases(node: dict[str, Any], aliases_by_id: dict[str, list[str]]) -> list[str]:
    """Return sorted deduplicated aliases for `node`."""
    merged = set(aliases_by_id.get(str(node["id"]), []))
    merged.update(_extract_synonym_terms(node.get("synonyms")))
    return sorted(merged)


# Rank all non-meta concept nodes deterministically against `query`.
def rank_concepts(
    graph: dict[str, Any],
    query: str,
    aliases_by_id: dict[str, list[str]],
    allowed_assertions: dict[str, dict[str, Any]],
    weak_aliases_by_id: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Return deterministically sorted search hit dicts for `query`."""
    tokens = _query_tokens(query)
    if not tokens:
        return []
    norm_query, compact_query = " ".join(tokens), "".join(tokens)
    ev_by_node = _index_node_evidence_text(graph, allowed_assertions)
    weak_map = weak_aliases_by_id or {}
    idf_map = _compute_concept_idf(graph.get("nodes", []), tokens, aliases_by_id, weak_map)

    scored: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for node in graph.get("nodes", []):
        if node.get("type") in META_NODE_TYPES:
            continue
        nid = str(node["id"])
        aliases = _node_aliases(node, aliases_by_id)
        weak_aliases = sorted(set(weak_map.get(nid, [])))
        res = _score_concept_node(
            node, norm_query, compact_query, tokens, aliases, ev_by_node.get(nid, ""),
            weak_aliases=weak_aliases, idf_map=idf_map,
        )
        if res is None:
            continue
        tier, idf_score, specificity, token_hits, reason = res
        degree = int(node.get("concept_degree", 0))
        sort_key = (tier, -idf_score, -specificity, -token_hits, -degree, nid)
        scored.append((sort_key, {
            "id": nid,
            "type": node.get("type"),
            "label": node.get("label", nid),
            "definition": node.get("definition"),
            "concept_degree": degree,
            "review_state": node.get("review_state", "unreviewed"),
            "promotion_status": node.get("promotion_status"),
            "has_human_override": bool(node.get("has_human_override")),
            "human_overrides": node.get("human_overrides", []),
            "aliases": sorted(set(aliases + weak_aliases)),
            "match_tier": MATCH_TIER_LABELS.get(min(tier, MATCH_TIER_EVIDENCE_ONLY), "evidence_only"),
            "match_tier_rank": tier,
            "match_reason": reason,
            "idf_score": idf_score,
        }))
    scored.sort(key=lambda item: item[0])
    named_hits = [item[1] for item in scored if item[1]["match_tier_rank"] <= MATCH_TIER_DEFINITION]
    if named_hits:
        return named_hits
    ev_hits = [item[1] for item in scored if item[1]["match_tier_rank"] <= MATCH_TIER_EVIDENCE_ONLY]
    return ev_hits if ev_hits else [item[1] for item in scored]


# Resolve one evidence reference against `allowed_sources` and detect staleness.
def _resolve_citation(
    ref: dict[str, Any],
    allowed_sources: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
    """Return `(citation_dict, stale_ref_dict)` or `(None, None)` if source is omitted."""
    sid = str(ref.get("source_id", ""))
    if sid not in allowed_sources:
        return None, None
    src = allowed_sources[sid]
    cited_rev = str(ref.get("revision", ""))
    current_rev = str(src.get("revision", cited_rev))
    is_stale = bool(cited_rev and current_rev and cited_rev != current_rev)
    stale_rec = {"source_id": sid, "cited_revision": cited_rev, "current_revision": current_rev} if is_stale else None
    citation = {
        "source_id": sid,
        "source_title": src.get("title") or src.get("label") or sid,
        "source_kind": src.get("kind"),
        "source_category": src.get("source_category") or src.get("kind") or "other",
        "locator": src.get("locator"),
        "revision": cited_rev or current_rev,
        "current_source_revision": current_rev,
        "stale": is_stale,
        "export_classification": src.get("export_classification"),
        "excerpt": ref.get("excerpt"),
    }
    for field in ("line_start", "line_end", "source_role", "source_sha256", "representation",
                  "hash_normalization", "source_object_id", "source_state"):
        if field in ref:
            citation[field] = ref[field]
    if src.get("summary"):
        citation["source_summary"] = src["summary"]
    return citation, stale_rec


# Assemble one bounded assertion record with resolved allowed source citations.
def _build_assertion_record(
    edge: dict[str, Any],
    asn: dict[str, Any],
    allowed_sources: dict[str, dict[str, Any]],
    conflicts_by_aid: dict[str, list[dict[str, str]]],
) -> dict[str, Any]:
    """Return structured assertion dict with citations, review state, stale/conflict flags."""
    aid = str(edge.get("assertion_id", str(asn.get("id", "")).removeprefix("assertion:")))
    citations: list[dict[str, Any]] = []
    stale_refs: list[dict[str, str]] = []
    raw_refs = asn.get("evidence_refs", edge.get("evidence_refs", []))
    for ref in raw_refs:
        if not isinstance(ref, dict):
            continue
        cit, stale = _resolve_citation(ref, allowed_sources)
        if cit is not None:
            citations.append(cit)
        if stale is not None:
            stale_refs.append(stale)
    citations.sort(key=lambda c: (c["source_category"], c["source_id"], c["revision"]))
    return {
        "id": aid,
        "subject": edge.get("source", asn.get("subject")),
        "relationship": edge.get("type"),
        "object": edge.get("target", asn.get("object")),
        "authority_role": asn.get("authority_role", edge.get("authority_role")),
        "established_by": asn.get("established_by", edge.get("established_by")),
        "review_state": asn.get("review_state", "unreviewed"),
        "review": asn.get("review"),
        "disputed": bool(asn.get("disputed") or edge.get("disputed")),
        "needs_re_review": bool(stale_refs or asn.get("needs_re_review") or edge.get("needs_re_review")),
        "stale_evidence": stale_refs,
        "superseded_by_override": asn.get("superseded_by_override", edge.get("superseded_by_override")),
        "conflicts": conflicts_by_aid.get(aid, []),
        "evidence": citations,
    }


# Index open conflicts from graph summary by both disputing and target assertion IDs.
def _index_conflicts_by_assertion(graph: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    """Return `{assertion_id: [conflict_dict, ...]}`."""
    conflicts: dict[str, list[dict[str, str]]] = {}
    summary = graph.get("summary")
    raw_list = summary.get("conflicts", []) if isinstance(summary, dict) else []
    for c in raw_list:
        for key in ("assertion_id", "target_id"):
            val = c.get(key)
            if val:
                conflicts.setdefault(str(val), []).append(c)
    return conflicts


# Count citations per evidence category and list the expected ones that are missing.
def _summarize_source_categories(assertions: list[dict[str, Any]], expected: list[str]) -> dict[str, Any]:
    """Return `{counts, gaps}` for the `expected` categories plus any others cited."""
    cat_counts = {k: 0 for k in expected}
    for asn in assertions:
        for ev in asn["evidence"]:
            cat = ev["source_category"]
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
    return {"counts": cat_counts, "gaps": [k for k in expected if cat_counts[k] == 0]}


# Gather bounded relationships, assertions, related concepts, and category gaps for one concept.
def _collect_concept_details(
    concept_id: str,
    graph: dict[str, Any],
    allowed_sources: dict[str, dict[str, Any]],
    allowed_assertions: dict[str, dict[str, Any]],
    limits: tuple[int, int, int],
    expected: list[str],
) -> dict[str, Any]:
    """Return `{relationships, assertions, related_nodes, source_categories, flags}`."""
    max_rels, max_asns, max_rel_nodes = limits
    node_by_id = {str(n["id"]): n for n in graph.get("nodes", [])}
    conflicts_by_aid = _index_conflicts_by_assertion(graph)
    relationships: list[dict[str, Any]] = []
    assertions: list[dict[str, Any]] = []
    seen_aids: set[str] = set()
    neighbor_ids: set[str] = set()

    for edge in graph.get("edges", []):
        src_id, tgt_id = str(edge.get("source", "")), str(edge.get("target", ""))
        if concept_id not in (src_id, tgt_id):
            continue
        other_id = tgt_id if src_id == concept_id else src_id
        other = node_by_id.get(other_id)
        aid = str(edge.get("assertion_id", ""))
        if aid and aid not in allowed_assertions:
            continue
        is_conflict_edge = edge.get("type") == "contradicts" and other_id.startswith("assertion:")
        if not other or (other.get("type") in META_NODE_TYPES and not is_conflict_edge):
            continue
        if not is_conflict_edge:
            neighbor_ids.add(other_id)
        relationships.append({
            "direction": "outgoing" if src_id == concept_id else "incoming",
            "relationship": edge.get("type"),
            "other_id": other_id,
            "other_label": other.get("label", other_id),
            "other_type": other.get("type"),
            "assertion_id": aid or None,
            "authority_role": edge.get("authority_role"),
            "disputed": bool(edge.get("disputed")) or is_conflict_edge,
        })
        if aid and aid not in seen_aids:
            seen_aids.add(aid)
            assertions.append(_build_assertion_record(edge, allowed_assertions[aid], allowed_sources, conflicts_by_aid))

    conflict_aids = {c["assertion_id"] for aid in seen_aids for c in conflicts_by_aid.get(aid, [])}
    for key, asn in allowed_assertions.items():
        if key.startswith("assertion:"):
            continue
        aid = str(asn.get("id", "")).removeprefix("assertion:")
        if not aid or aid in seen_aids:
            continue
        if concept_id in (str(asn.get("subject", "")), str(asn.get("object", ""))) or aid in conflict_aids:
            seen_aids.add(aid)
            synthetic_edge = {"assertion_id": aid, "type": asn.get("relationship", ""), "disputed": asn.get("relationship") == "contradicts"}
            assertions.append(_build_assertion_record(synthetic_edge, asn, allowed_sources, conflicts_by_aid))

    relationships.sort(key=lambda r: (r["direction"], str(r["relationship"]), r["other_id"], str(r["assertion_id"] or "")))
    assertions.sort(key=lambda a: (0 if (a["disputed"] or a["conflicts"]) else 1, AUTHORITY_ROLE_PRIORITY.get(str(a.get("authority_role", "")), 9), a["id"]))
    related = sorted(
        [
            {"id": nid, "type": node_by_id[nid].get("type"), "label": node_by_id[nid].get("label", nid), "concept_degree": int(node_by_id[nid].get("concept_degree", 0))}
            for nid in neighbor_ids
        ],
        key=lambda n: (-n["concept_degree"], n["id"]),
    )
    return {
        "source_locations": [citation for item in assertions for citation in item["evidence"]
                             if item["subject"] == concept_id and citation.get("source_role")],
        "relationships": relationships[:max_rels],
        "assertions": assertions[:max_asns],
        "related_nodes": related[:max_rel_nodes],
        "source_categories": _summarize_source_categories(assertions, expected),
        "flags": {
            "has_conflicts": any(a["disputed"] or a["conflicts"] for a in assertions),
            "has_stale_evidence": any(a["needs_re_review"] or a["stale_evidence"] for a in assertions),
            "total_relationships": len(relationships),
            "total_assertions": len(assertions),
            "total_related_nodes": len(related),
            "truncated_relationships": len(relationships) > max_rels,
            "truncated_assertions": len(assertions) > max_asns,
            "truncated_related_nodes": len(related) > max_rel_nodes,
        },
    }


# Build the export metadata block reporting revision, staleness, and classification bounds.
def _build_export_metadata(
    mdoc: dict[str, Any],
    mpath: Path,
    graph_path: Path,
    graph: dict[str, Any],
    max_cls: str,
    staleness: tuple[str, bool, list[str]],
) -> dict[str, Any]:
    """Return structured export metadata dict."""
    ont = graph.get("ontology", {})
    filtered = graph.get("summary", {}).get("filtered", {})
    graph_mtime_utc, stale_graph, newer_inputs = staleness
    return {
        "area_id": mdoc.get("id", mpath.parent.name),
        "area_title": mdoc.get("title", ""),
        "manifest_path": str(mpath),
        "graph_path": str(graph_path),
        "ontology_name": ont.get("name", "unknown"),
        "ontology_version": str(ont.get("version", "0.0.0")),
        "schema_version": graph.get("schema_version"),
        "mode": graph.get("mode"),
        "max_classification": max_cls,
        "omitted_sources": int(filtered.get("omitted_sources", 0)),
        "omitted_assertions": int(filtered.get("omitted_assertions", 0)),
        "graph_mtime_utc": graph_mtime_utc,
        "stale_graph": stale_graph,
        "newer_inputs": newer_inputs,
        "export_fingerprint": graph.get("summary", {}).get("export_fingerprint"),
        "evidence_handling": EVIDENCE_HANDLING_NOTICE,
    }


# Load the exported graph JSON or return a structured missing_inputs error payload.
def _load_graph_payload(mpath: Path, graph_path: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return `(graph_dict, error_payload)`."""
    if not graph_path.exists():
        return None, {
            "ok": False,
            "status": QUERY_STATUS_MISSING_INPUTS,
            "missing_files": [str(graph_path)],
            "message": f"Exported graph missing: {graph_path}. Run export_ontology_graph.py --manifest {mpath}.",
        }
    try:
        return json.loads(graph_path.read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, {"ok": False, "status": QUERY_STATUS_MISSING_INPUTS, "missing_files": [str(graph_path)], "message": str(exc)}


# Resolve an exact concept_id directly from graph nodes without fuzzy ranking.
def _lookup_exact_concept(
    graph: dict[str, Any],
    concept_id: str,
    exact_aliases: dict[str, list[str]],
    weak_aliases: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Return a single-element hit list when `concept_id` exists in `graph`."""
    for node in graph.get("nodes", []):
        if str(node.get("id")) == concept_id and node.get("type") not in META_NODE_TYPES:
            aliases = sorted(set(_node_aliases(node, exact_aliases) + weak_aliases.get(concept_id, [])))
            return [{
                "id": concept_id,
                "type": node.get("type"),
                "label": node.get("label", concept_id),
                "definition": node.get("definition"),
                "concept_degree": int(node.get("concept_degree", 0)),
                "review_state": node.get("review_state", "unreviewed"),
                "promotion_status": node.get("promotion_status"),
                "has_human_override": bool(node.get("has_human_override")),
                "human_overrides": node.get("human_overrides", []),
                "aliases": aliases,
                "match_tier": MATCH_TIER_LABELS[MATCH_TIER_EXACT_CANONICAL],
                "match_tier_rank": MATCH_TIER_EXACT_CANONICAL,
                "match_reason": "exact concept_id lookup",
            }]
    return []


# End-to-end deterministic retrieval for an ad hoc question against a knowledge area.
def query_knowledge_area(
    query: str,
    manifest: Path | None = None,
    repo: Path | None = None,
    area: str | None = None,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
    max_relationships: int = DEFAULT_MAX_RELATIONSHIPS,
    max_assertions: int = DEFAULT_MAX_ASSERTIONS,
    max_related: int = DEFAULT_MAX_RELATED,
    concept_id: str | None = None,
) -> dict[str, Any]:
    """Resolve workspace, load graph within classification bounds, and return structured retrieval packet."""
    mpath, err = resolve_manifest(manifest, repo, area)
    if err is not None or mpath is None:
        return err or {"ok": False, "status": QUERY_STATUS_MISSING_INPUTS, "message": "Unable to resolve manifest."}
    yaml_errors: tuple[type[BaseException], ...] = (OSError, ValueError, DuplicateKeyError)
    if yaml is not None:
        yaml_errors = (*yaml_errors, yaml.YAMLError)
    try:
        mdoc, paths = _load_area_paths(mpath)
    except yaml_errors as exc:
        return {"ok": False, "status": QUERY_STATUS_MISSING_INPUTS, "missing_files": [str(mpath)], "message": str(exc)}

    graph, gerr = _load_graph_payload(mpath, paths["graph"])
    if gerr is not None or graph is None:
        return gerr or {"ok": False, "status": QUERY_STATUS_MISSING_INPUTS, "message": "Unable to load graph."}

    hidden = _check_current_visibility(graph, paths)
    if hidden is not None:
        return hidden
    staleness = _check_graph_staleness(paths["graph"], paths)
    max_cls, allowed_sources, allowed_assertions = _load_allowed_companions(graph, paths)
    expected = _stamp_source_categories(allowed_sources, mdoc.get("viewer"))
    export_meta = _build_export_metadata(mdoc, mpath, paths["graph"], graph, max_cls, staleness)
    exact_aliases, weak_aliases = _collect_all_aliases(paths)
    if concept_id:
        hits = _lookup_exact_concept(graph, concept_id, exact_aliases, weak_aliases)
    else:
        hits = rank_concepts(graph, query, exact_aliases, allowed_assertions, weak_aliases_by_id=weak_aliases)

    if not hits:
        return {
            "ok": True,
            "status": QUERY_STATUS_NO_MATCH,
            "query": query,
            "export_metadata": export_meta,
            "matched_concept": None,
            "candidates": [],
            "relationships": [],
            "source_locations": [],
            "assertions": [],
            "related_nodes": [],
            "source_categories": _summarize_source_categories([], expected),
            "flags": {"has_conflicts": False, "has_stale_evidence": False, "stale_graph": staleness[1]},
        }

    top = hits[0]
    same_tier = sum(1 for h in hits if h["match_tier_rank"] == top["match_tier_rank"])
    is_exact = top["match_tier_rank"] in (MATCH_TIER_EXACT_CANONICAL, MATCH_TIER_EXACT_ALIAS)
    status = QUERY_STATUS_MATCHED if (is_exact and same_tier == 1) or len(hits) == 1 else QUERY_STATUS_AMBIGUOUS
    details = _collect_concept_details(
        top["id"], graph, allowed_sources, allowed_assertions, (max_relationships, max_assertions, max_related), expected
    )
    details["flags"]["stale_graph"] = staleness[1]
    details["flags"]["has_human_override"] = bool(top.get("has_human_override"))
    return {
        "ok": True,
        "status": status,
        "query": query,
        "export_metadata": export_meta,
        "matched_concept": top,
        "candidates": hits[:max_candidates],
        "relationships": details["relationships"],
        "source_locations": details["source_locations"],
        "assertions": details["assertions"],
        "related_nodes": details["related_nodes"],
        "source_categories": details["source_categories"],
        "flags": details["flags"],
    }


def stale_text(meta: dict[str, Any]) -> str:
    """Say which files are newer than the exported graph, so a reader knows what may be out of date."""
    if not meta["stale_graph"]:
        return "False"
    return f"True (changed since the last export: {', '.join(meta['newer_inputs']) or 'unknown'})"


# Format a concise human-readable summary for non-JSON terminal runs.
def _format_text_report(packet: dict[str, Any]) -> str:
    """Render a compact text view of `packet` for terminal inspection."""
    if not packet.get("ok"):
        return f"ERROR ({packet.get('status')}): {packet.get('message')}"
    if "op" in packet and "status" not in packet:
        return json.dumps(packet, indent=2, sort_keys=True)
    meta = packet["export_metadata"]
    lines = [
        f"Area: {meta['area_id']} ({meta['ontology_name']} v{meta['ontology_version']})",
        f"Status: {packet['status']} | Query: {packet['query']}",
        f"Export: {meta['graph_mtime_utc']} | Classification <= {meta['max_classification']} | Stale graph: {stale_text(meta)}",
    ]
    top = packet.get("matched_concept")
    if top:
        lines.append(f"Top match: {top['id']} ({top['match_tier']}: {top['match_reason']})")
        lines.append(f"Assertions: {len(packet['assertions'])} | Relationships: {len(packet['relationships'])} | Related: {len(packet['related_nodes'])}")
        lines.append(f"Gaps: {', '.join(packet['source_categories']['gaps']) or 'none'}")
    for source in packet.get("source_locations", []):
        line = f":{source['line_start']}" if source.get("line_start") else ""
        stale = " [stale]" if source["stale"] or source.get("source_state") == "stale" else ""
        lines.append(f"Source ({source['source_role']}): {source['locator']}{line} @ {source['revision']}{stale}")
    if len(packet.get("candidates", [])) > 1:
        lines.append("Candidates: " + ", ".join(f"{c['id']} [{c['match_tier']}]" for c in packet["candidates"]))
    return "\n".join(lines)


# Compare policy, configuration, runtime_behavior, and verification claims for one concept.
def _op_compare_control(
    concept_id: str,
    graph: dict[str, Any],
    allowed_sources: dict[str, dict[str, Any]],
    allowed_assertions: dict[str, dict[str, Any]],
    expected: list[str],
) -> dict[str, Any]:
    """Group all claims for `concept_id` by authority layer and attach conflict details."""
    details = _collect_concept_details(concept_id, graph, allowed_sources, allowed_assertions, (500, 1000, 100), expected)
    layers: dict[str, list[dict[str, Any]]] = {
        "policy": [], "configuration": [], "verification": [], "runtime_behavior": [], "advisory": [], "other": []
    }
    for asn in details["assertions"]:
        role = str(asn.get("authority_role", "other"))
        layers.get(role, layers["other"]).append(asn)
    conflicts = [a for a in details["assertions"] if a.get("disputed") or a.get("conflicts")]
    return {
        "concept_id": concept_id,
        "layers": layers,
        "conflicts": conflicts,
        "source_categories": details["source_categories"],
        "missing_observation": len(layers["verification"]) == 0,
    }


# Trace bounded upstream or downstream dependency/impact paths from one concept.
def _op_trace_impact(
    concept_id: str,
    graph: dict[str, Any],
    direction: str = "both",
    max_hops: int = 2,
    max_paths: int = 40,
    relations: set[str] | None = None,
    allowed_assertions: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return bounded BFS paths over `direct_concept_edge` edges sorted by weakest confidence."""
    node_by_id = {str(n["id"]): n for n in graph.get("nodes", [])}
    asns = allowed_assertions or {}
    out_adj: dict[str, list[tuple[str, str, str]]] = {}
    in_adj: dict[str, list[tuple[str, str, str]]] = {}
    for e in graph.get("edges", []):
        if not e.get("direct_concept_edge"):
            continue
        r = str(e.get("type", ""))
        if relations is not None and r not in relations:
            continue
        s, t, aid = str(e.get("source", "")), str(e.get("target", "")), str(e.get("assertion_id", ""))
        if s in node_by_id and t in node_by_id:
            out_adj.setdefault(s, []).append((t, r, aid))
            in_adj.setdefault(t, []).append((s, r, aid))

    est_rank = {"human_authored": 2, "parser": 2, "agent_proposed": 1}

    def _hop_record(dir_label: str, cur: str, rel: str, nxt: str, aid: str) -> dict[str, Any]:
        asn = asns.get(aid, {})
        return {
            "direction": dir_label,
            "from": cur,
            "relationship": rel,
            "to": nxt,
            "assertion_id": aid,
            "established_by": asn.get("established_by", "agent_proposed"),
            "authority_role": asn.get("authority_role", "advisory"),
            "disputed": bool(asn.get("disputed", False)),
        }

    def _path_sort_key(trail: list[dict[str, Any]]) -> tuple[int, int, int, int]:
        any_disputed = any(h.get("disputed") for h in trail)
        min_est = min((est_rank.get(str(h.get("established_by", "")), 0) for h in trail), default=0)
        worst_auth = max((AUTHORITY_ROLE_PRIORITY.get(str(h.get("authority_role", "advisory")), 99) for h in trail), default=99)
        return (len(trail), 1 if any_disputed else 0, -min_est, worst_auth)

    def _bfs(adj: dict[str, list[tuple[str, str, str]]], dir_label: str) -> list[list[dict[str, Any]]]:
        paths: list[list[dict[str, Any]]] = []
        queue: deque[tuple[str, list[dict[str, Any]], set[str]]] = deque([(concept_id, [], {concept_id})])
        while queue and len(paths) < max_paths:
            cur, trail, seen = queue.popleft()
            if len(trail) >= max_hops:
                continue
            for nxt, rel, aid in sorted(adj.get(cur, [])):
                if nxt in seen:
                    continue
                new_trail = [*trail, _hop_record(dir_label, cur, rel, nxt, aid)]
                paths.append(new_trail)
                if len(paths) >= max_paths:
                    break
                queue.append((nxt, new_trail, seen | {nxt}))
        paths.sort(key=_path_sort_key)
        return paths

    upstream = _bfs(in_adj, "upstream") if direction in ("upstream", "both") else []
    downstream = _bfs(out_adj, "downstream") if direction in ("downstream", "both") else []
    return {"concept_id": concept_id, "max_hops": max_hops, "upstream": upstream, "downstream": downstream}


# Compute area-wide or CQ-scoped evidence category counts and gaps.
def _op_evidence_gaps(
    graph: dict[str, Any],
    allowed_sources: dict[str, dict[str, Any]],
    allowed_assertions: dict[str, dict[str, Any]],
    expected: list[str],
    cq: str | None = None,
) -> dict[str, Any]:
    """Summarize distinct source/revision coverage for the `expected` categories plus any others cited."""
    counts = {k: 0 for k in expected}
    seen_revs: dict[str, set[tuple[str, str]]] = {k: set() for k in expected}
    for key, asn in allowed_assertions.items():
        if key.startswith("assertion:"):
            continue
        if cq and cq not in (asn.get("cq_ids") or []):
            continue
        for ref in asn.get("evidence_refs", []):
            sid = str(ref.get("source_id", ""))
            rev = str(ref.get("revision", ""))
            src = allowed_sources.get(sid, {})
            cat = str(src.get("source_category") or src.get("kind") or "other")
            counts[cat] = counts.get(cat, 0) + 1
            seen_revs.setdefault(cat, set()).add((sid, rev))
    gaps = [k for k in expected if counts.get(k, 0) == 0]
    return {
        "cq": cq or "ALL",
        "expected_categories": expected,
        "citation_counts": counts,
        "distinct_sources": {k: len(v) for k, v in seen_revs.items()},
        "gaps": gaps,
    }


# Summarize policy/config/verification/conflict readiness across top governed concepts.
def _op_readiness(
    graph: dict[str, Any],
    allowed_sources: dict[str, dict[str, Any]],
    allowed_assertions: dict[str, dict[str, Any]],
    cq: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Return readiness rows for concepts that have policy or verification claims."""
    rows: dict[str, dict[str, int]] = {}
    for key, asn in allowed_assertions.items():
        if key.startswith("assertion:"):
            continue
        if cq and cq not in (asn.get("cq_ids") or []):
            continue
        role = str(asn.get("authority_role", ""))
        is_conflict = asn.get("relationship") == "contradicts"
        for nid in (str(asn.get("subject", "")), str(asn.get("object", ""))):
            if not nid or nid.startswith("assertion:") or nid.startswith("source:"):
                continue
            r = rows.setdefault(nid, {"policy": 0, "configuration": 0, "verification": 0, "conflicts": 0})
            if role in ("policy", "configuration", "verification"):
                r[role] += 1
            if is_conflict:
                r["conflicts"] += 1
    governed = [
        {"concept_id": nid, **counts, "ready": counts["policy"] > 0 and counts["verification"] > 0 and counts["conflicts"] == 0}
        for nid, counts in rows.items()
        if counts["policy"] > 0 or counts["conflicts"] > 0
    ]
    governed.sort(key=lambda r: (-r["conflicts"], -r["policy"], r["concept_id"]))
    return {"cq": cq or "ALL", "total_governed": len(governed), "rows": governed[:limit]}


# Dispatch typed analysis operations (`compare-control`, `trace-impact`, `evidence-gaps`, `readiness`).
def run_analysis(
    op: str,
    query: str = "",
    manifest: Path | None = None,
    repo: Path | None = None,
    area: str | None = None,
    cq: str | None = None,
    direction: str = "both",
    max_hops: int = 2,
    expected_fingerprint: str | None = None,
    concept_id: str | None = None,
    relations: set[str] | None = None,
) -> dict[str, Any]:
    """Execute a typed deterministic analysis operation against a knowledge area."""
    if op == "query":
        return query_knowledge_area(query=query, manifest=manifest, repo=repo, area=area, concept_id=concept_id)
    mpath, err = resolve_manifest(manifest, repo, area)
    if err is not None or mpath is None:
        return err or {"ok": False, "status": QUERY_STATUS_MISSING_INPUTS, "message": "Unable to resolve manifest."}
    mdoc, paths = _load_area_paths(mpath)
    graph, gerr = _load_graph_payload(mpath, paths["graph"])
    if gerr is not None or graph is None:
        return gerr or {"ok": False, "status": QUERY_STATUS_MISSING_INPUTS, "message": "Unable to load graph."}
    hidden = _check_current_visibility(graph, paths)
    if hidden is not None:
        return hidden
    staleness = _check_graph_staleness(paths["graph"], paths)
    max_cls, allowed_sources, allowed_assertions = _load_allowed_companions(graph, paths)
    export_meta = _build_export_metadata(mdoc, mpath, paths["graph"], graph, max_cls, staleness)
    fp_mismatch = bool(expected_fingerprint and export_meta.get("export_fingerprint") and expected_fingerprint != export_meta["export_fingerprint"])
    expected = _stamp_source_categories(allowed_sources, mdoc.get("viewer"))

    if op == "evidence-gaps":
        data = _op_evidence_gaps(graph, allowed_sources, allowed_assertions, expected, cq=cq)
        return {"ok": True, "op": op, "fingerprint_mismatch": fp_mismatch, "export_metadata": export_meta, "result": data}
    if op == "readiness":
        data = _op_readiness(graph, allowed_sources, allowed_assertions, cq=cq)
        return {"ok": True, "op": op, "fingerprint_mismatch": fp_mismatch, "export_metadata": export_meta, "result": data}

    exact_aliases, weak_aliases = _collect_all_aliases(paths)
    if concept_id:
        hits = _lookup_exact_concept(graph, concept_id, exact_aliases, weak_aliases)
    else:
        hits = rank_concepts(graph, query, exact_aliases, allowed_assertions, weak_aliases_by_id=weak_aliases)
    if not hits:
        return {"ok": True, "op": op, "status": QUERY_STATUS_NO_MATCH, "query": query or (concept_id or ""), "fingerprint_mismatch": fp_mismatch, "export_metadata": export_meta}
    cid = hits[0]["id"]
    if op == "compare-control":
        data = _op_compare_control(cid, graph, allowed_sources, allowed_assertions, expected)
    elif op == "trace-impact":
        data = _op_trace_impact(cid, graph, direction=direction, max_hops=max_hops, relations=relations, allowed_assertions=allowed_assertions)
    else:
        return {"ok": False, "status": "invalid_op", "message": f"Unknown op: {op}"}
    return {"ok": True, "op": op, "matched_concept": hits[0], "fingerprint_mismatch": fp_mismatch, "export_metadata": export_meta, "result": data}


# Build the CLI argument parser.
def build_parser() -> argparse.ArgumentParser:
    """Return configured argument parser for `query_ontology.py`."""
    parser = argparse.ArgumentParser(description="Deterministically retrieve ontology evidence for ad hoc questions.")
    parser.add_argument("--manifest", help="Path to ontology-area.yaml")
    parser.add_argument("--repo", help="Repository root for automatic knowledge-area discovery")
    parser.add_argument("--area", help="Knowledge area id or title (used with --repo)")
    parser.add_argument("--query", default="", help="Short concept/keyword query extracted from the user question")
    parser.add_argument("--id", dest="concept_id", default=None, help="Exact concept node ID (e.g. resource:OrderService)")
    parser.add_argument("--op", default="query", choices=["query", "ask", "search", "compare-control", "trace-impact", "evidence-gaps", "readiness"], help="Analysis operation")
    parser.add_argument("--cq", help="Optional competency question ID filter (e.g. CQ6)")
    parser.add_argument("--direction", default="both", choices=["upstream", "downstream", "both"], help="Traversal direction for trace-impact")
    parser.add_argument("--max-hops", type=int, default=2, help="Max hops for trace-impact")
    parser.add_argument("--request", help="JSON string or path to JSON request copied from the HTML viewer")
    parser.add_argument("--max-candidates", type=int, default=DEFAULT_MAX_CANDIDATES)
    parser.add_argument("--max-relationships", type=int, default=DEFAULT_MAX_RELATIONSHIPS)
    parser.add_argument("--max-assertions", type=int, default=DEFAULT_MAX_ASSERTIONS)
    parser.add_argument("--max-related", type=int, default=DEFAULT_MAX_RELATED)
    parser.add_argument("--strategy", choices=["lexical", "semantic", "hybrid"], help="Claim ranking; default hybrid for --op ask, lexical for --op search")
    parser.add_argument("--also", action="append", default=[], help="A rewording to search as well (repeatable; --op ask or search)")
    parser.add_argument("--index-dir", type=Path, help="Vector index folder for semantic or hybrid search")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON retrieval packet")
    return parser


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Run deterministic retrieval and print JSON or text report."""
    args = build_parser().parse_args(argv)
    req: dict[str, Any] = {}
    if args.request:
        rpath = Path(args.request)
        raw_req = rpath.read_text(encoding="utf-8") if rpath.is_file() else args.request
        req = json.loads(raw_req)
    op = str(req.get("op") or args.op)
    cid = req.get("concept_id") or args.concept_id
    query = str(req.get("query") or cid or args.query)
    if op in ("query", "compare-control", "trace-impact") and not query.strip():
        print(json.dumps({"ok": False, "status": "missing_query", "message": f"--query, --id, or --request concept_id is required for op={op}"}), file=sys.stderr)
        return 1
    if op == "ask":
        from saved_answers import ask, format_ask

        packet = ask(
            str(req.get("query") or args.query),
            manifest=Path(args.manifest) if args.manifest else None,
            repo=Path(args.repo) if args.repo else None,
            area=args.area or req.get("area_id"),
            also=args.also,
            max_assertions=args.max_assertions,
            strategy=args.strategy or "hybrid",
            index_dir=args.index_dir,
        )
        print(json.dumps(packet, indent=2, sort_keys=True) if args.json else format_ask(packet))
        return EXIT_OK if packet.get("ok") else EXIT_ERRORS
    if op == "search":
        from claim_search import format_search, search_claims

        packet = search_claims(
            str(req.get("query") or args.query),
            manifest=Path(args.manifest) if args.manifest else None,
            repo=Path(args.repo) if args.repo else None,
            area=args.area or req.get("area_id"),
            max_assertions=args.max_assertions,
            strategy=args.strategy or "lexical",
            index_dir=args.index_dir,
            also=args.also,
        )
        print(json.dumps(packet, indent=2, sort_keys=True) if args.json else format_search(packet))
        return EXIT_OK if packet.get("ok") else EXIT_ERRORS
    if op == "query":
        packet = query_knowledge_area(
            query=query,
            manifest=Path(args.manifest) if args.manifest else None,
            repo=Path(args.repo) if args.repo else None,
            area=args.area,
            max_candidates=args.max_candidates,
            max_relationships=args.max_relationships,
            max_assertions=args.max_assertions,
            max_related=args.max_related,
            concept_id=str(cid) if cid else None,
        )
    else:
        packet = run_analysis(
            op=op,
            query=query,
            manifest=Path(args.manifest) if args.manifest else None,
            repo=Path(args.repo) if args.repo else None,
            area=args.area or req.get("area_id"),
            cq=req.get("cq") or args.cq,
            direction=str(req.get("direction") or args.direction),
            max_hops=int(req.get("max_hops") or args.max_hops),
            expected_fingerprint=req.get("export_fingerprint"),
            concept_id=str(cid) if cid else None,
        )
    print(json.dumps(packet, indent=2, sort_keys=True) if args.json else _format_text_report(packet))
    if not packet.get("ok"):
        return EXIT_UNREADABLE if packet.get("status") == QUERY_STATUS_MISSING_INPUTS else EXIT_ERRORS
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
