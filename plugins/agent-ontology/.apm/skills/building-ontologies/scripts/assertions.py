"""
Purpose:
    Validate companion `sources.yaml` and `assertions.json` files for a
    knowledge area, detect revision-bound stale evidence (preserving prior
    evidence and human review decisions), and enforce explicit fail-closed
    classification filtering before graph/HTML export.

Key Input Dependencies:
    - constants.py, yaml_loader.py, validate_ontology.py in this folder.
    - PyYAML (`requirements.txt`).

Usage:
    from assertions import load_and_validate_assertions, filter_by_classification

Index:
    RestrictedExportError              raised when restricted items lack --omit-restricted
    _check_source_summary              validate the optional per-source summary digest
    validate_sources                   validate sources.yaml entries and return id map
    _check_evidence_refs               validate source_id + revision and flag stale refs
    _check_assertion_review            validate optional assertion review record
    _check_relation_graph              enforce self-loop, endpoint prefix, and acyclic rules
    validate_assertions                validate assertions.json against sources & revisions
    filter_by_classification           fail-closed or explicit transitive omission of restricted items
    _references_dropped                check evidence_refs/subject/object for omitted IDs
    load_and_validate_assertions       load files, validate and return structured state
"""

import re
import json
from pathlib import Path
from typing import Any

from constants import (
    ASSERTION_RELATION_RULES,
    ASSERTION_RELATIONSHIPS,
    AUTHORITY_ROLES,
    CLASSIFICATION_RANK,
    ESTABLISHED_BY_VALUES,
    EXPORT_CLASSIFICATIONS,
    MAX_SOURCE_SUMMARY_CHARS,
    OUTCOMES,
    OUTCOMES_NEEDING_NOTE,
    SOURCE_KINDS,
)
from validate_ontology import is_non_empty_str, is_valid_date, is_valid_id
from yaml_loader import load_yaml_file


# Raised when export encounters sources above max_classification without --omit-restricted.
class RestrictedExportError(Exception):
    """Error carrying the blocked source IDs exceeding permitted classification."""

    def __init__(self, source_ids: list[str], max_classification: str) -> None:
        """Initialize with offending source IDs and the classification ceiling."""
        self.source_ids = source_ids
        self.max_classification = max_classification
        super().__init__(
            f"sources {source_ids} exceed max classification '{max_classification}'; "
            "pass --omit-restricted to exclude them explicitly"
        )


# Validate the optional per-source `summary` (a dense digest of the whole file).
def _check_source_summary(where: str, summary: Any, errors: list[dict[str, str]]) -> None:
    """Flag a present-but-blank or over-long `summary`; absence is allowed."""
    if summary is None:
        return
    if not is_non_empty_str(summary if isinstance(summary, str) else ""):
        errors.append({"where": where, "message": "`summary` must be a non-empty string when present"})
    elif len(summary) > MAX_SOURCE_SUMMARY_CHARS:
        errors.append({"where": where, "message": f"`summary` exceeds {MAX_SOURCE_SUMMARY_CHARS} characters"})


# Validate `sources.yaml` entries and return (sources_by_id, errors).
def validate_sources(doc: Any) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    """Validate source records and return an id-keyed map plus error findings."""
    errors: list[dict[str, str]] = []
    sources_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(doc, dict) or not isinstance(doc.get("sources"), list):
        errors.append({"where": "sources", "message": "sources.yaml must contain a `sources` list"})
        return sources_by_id, errors
    for idx, raw in enumerate(doc["sources"]):
        where = f"sources[{idx}]"
        if not isinstance(raw, dict):
            errors.append({"where": where, "message": "source entry must be a mapping"})
            continue
        sid = raw.get("id")
        if not is_valid_id(sid):
            errors.append({"where": where, "message": "missing or invalid source `id`"})
            continue
        if sid in sources_by_id:
            errors.append({"where": f"{where} ({sid})", "message": "duplicate source id"})
            continue
        if raw.get("kind") not in SOURCE_KINDS:
            errors.append({"where": f"{where} ({sid})", "message": f"`kind` must be one of {sorted(SOURCE_KINDS)}"})
        if "category" in raw and not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", str(raw["category"])):
            errors.append({"where": f"{where} ({sid})", "message": "`category` must be a short lowercase slug"})
        if raw.get("export_classification") not in EXPORT_CLASSIFICATIONS:
            errors.append({
                "where": f"{where} ({sid})",
                "message": f"`export_classification` must be one of {sorted(EXPORT_CLASSIFICATIONS)}",
            })
        for req in ("locator", "revision"):
            if not is_non_empty_str(str(raw.get(req) or "")):
                errors.append({"where": f"{where} ({sid})", "message": f"missing `{req}`"})
        _check_source_summary(f"{where} ({sid})", raw.get("summary"), errors)
        for key in ("read_on", "checked_on"):
            if raw.get(key) is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(raw[key])):
                errors.append({"where": f"{where} ({sid})", "message": f"`{key}` must be a date like 2026-01-31"})
        sources_by_id[sid] = raw
    return sources_by_id, errors


# Validate evidence_refs on one assertion and detect stale reviewed revisions.
def _check_evidence_refs(
    where: str,
    raw_refs: Any,
    sources_by_id: dict[str, dict[str, Any]],
    errors: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Verify each ref has known source_id + revision; return stale ref records."""
    stale: list[dict[str, str]] = []
    if not isinstance(raw_refs, list) or not raw_refs:
        errors.append({"where": where, "message": "missing non-empty `evidence_refs` list"})
        return stale
    for ridx, ref in enumerate(raw_refs):
        rwhere = f"{where}.evidence_refs[{ridx}]"
        if not isinstance(ref, dict):
            errors.append({"where": rwhere, "message": "evidence_ref must be a mapping"})
            continue
        sid, rev = ref.get("source_id"), ref.get("revision")
        if not isinstance(sid, str) or sid not in sources_by_id:
            errors.append({"where": rwhere, "message": f"unknown `source_id` '{sid}'"})
            continue
        if not is_non_empty_str(str(rev or "")):
            errors.append({"where": rwhere, "message": "missing `revision` on evidence_ref"})
            continue
        if "line_start" in ref:
            ls = ref["line_start"]
            if isinstance(ls, bool) or not isinstance(ls, int) or ls < 1:
                errors.append({"where": rwhere, "message": "`line_start` must be a positive integer"})
        current_rev = str(sources_by_id[sid].get("revision", ""))
        if str(rev) != current_rev:
            stale.append({"source_id": sid, "reviewed_revision": str(rev), "current_revision": current_rev})
    return stale


# Validate review record on one assertion if present.
def _check_assertion_review(where: str, raw_review: Any, errors: list[dict[str, str]]) -> str:
    """Validate optional assertion `review` and return its review_state label."""
    if raw_review is None:
        return "unreviewed"
    if not isinstance(raw_review, dict) or raw_review.get("outcome") not in OUTCOMES:
        errors.append({"where": where, "message": f"`review.outcome` must be one of {sorted(OUTCOMES)}"})
        return "unreviewed"
    outcome = raw_review["outcome"]
    if not is_non_empty_str(raw_review.get("by")) or not is_valid_date(raw_review.get("on")):
        errors.append({"where": where, "message": "`review` needs string `by` and YYYY-MM-DD `on`"})
    if outcome in OUTCOMES_NEEDING_NOTE and not is_non_empty_str(raw_review.get("note")):
        errors.append({"where": where, "message": f"`review.note` is required for {outcome} assertion"})
    return outcome


# Enforce relation-level self-loop, endpoint prefix, and acyclic DFS constraints.
def _check_relation_graph(
    assertions: list[dict[str, Any]],
    errors: list[dict[str, str]],
) -> None:
    """Validate self-loops, ASSERTION_RELATION_RULES prefixes, and acyclic relations."""
    adj_by_rel: dict[str, dict[str, list[str]]] = {}
    for idx, rec in enumerate(assertions):
        subj, rel, obj = rec.get("subject"), rec.get("relationship"), rec.get("object")
        if not isinstance(subj, str) or not isinstance(obj, str) or not isinstance(rel, str):
            continue
        label = f"assertions[{idx}] ({rec.get('id', '?')})"
        if subj == obj:
            errors.append({"where": label, "message": f"self-loop on `{rel}` ({subj})"})
        rule = ASSERTION_RELATION_RULES.get(rel)
        if not rule:
            continue
        from_p = rule.get("from_prefixes")
        if from_p and subj.split(":", 1)[0] not in from_p:
            errors.append({"where": label, "message": f"`{rel}` subject `{subj}` must start with {sorted(from_p)}"})
        to_p = rule.get("to_prefixes")
        if to_p and obj.split(":", 1)[0] not in to_p:
            errors.append({"where": label, "message": f"`{rel}` object `{obj}` must start with {sorted(to_p)}"})
        if rule.get("acyclic"):
            adj_by_rel.setdefault(rel, {}).setdefault(subj, []).append(obj)
    for rel, adj in adj_by_rel.items():
        state: dict[str, int] = {}
        for start in adj:
            if state.get(start, 0) != 0:
                continue
            stack: list[tuple[str, int]] = [(start, 0)]
            state[start] = 1
            while stack:
                node, pos = stack[-1]
                neighbors = adj.get(node, [])
                if pos < len(neighbors):
                    stack[-1] = (node, pos + 1)
                    nxt = neighbors[pos]
                    if state.get(nxt) == 1:
                        errors.append({"where": f"assertions ({rel})", "message": f"cycle detected on `{rel}` involving {node} -> {nxt}"})
                    elif state.get(nxt, 0) == 0:
                        state[nxt] = 1
                        stack.append((nxt, 0))
                else:
                    state[node] = 2
                    stack.pop()


# Validate `assertions.json` records against declared sources and enrich stale state.
def validate_assertions(
    doc: Any,
    sources_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Validate assertions and attach `review_state`, `needs_re_review`, `stale_evidence_refs`."""
    errors: list[dict[str, str]] = []
    enriched: list[dict[str, Any]] = []
    if not isinstance(doc, dict) or not isinstance(doc.get("assertions"), list):
        errors.append({"where": "assertions", "message": "assertions.json must contain an `assertions` list"})
        return enriched, errors
    seen: set[str] = set()
    for idx, raw in enumerate(doc["assertions"]):
        where = f"assertions[{idx}]"
        if not isinstance(raw, dict):
            errors.append({"where": where, "message": "assertion must be a mapping"})
            continue
        aid = raw.get("id")
        if not is_valid_id(aid):
            errors.append({"where": where, "message": "missing or invalid assertion `id`"})
            continue
        if aid in seen:
            errors.append({"where": f"{where} ({aid})", "message": "duplicate assertion id"})
            continue
        seen.add(aid)
        label = f"{where} ({aid})"
        if not is_non_empty_str(raw.get("subject")):
            errors.append({"where": label, "message": "missing `subject`"})
        if raw.get("relationship") not in ASSERTION_RELATIONSHIPS:
            errors.append({"where": label, "message": f"`relationship` must be in {sorted(ASSERTION_RELATIONSHIPS)}"})
        if ("object" in raw) == ("value" in raw):
            errors.append({"where": label, "message": "assertion must specify exactly one of `object` or `value`"})
        if raw.get("established_by") not in ESTABLISHED_BY_VALUES:
            errors.append({"where": label, "message": f"`established_by` must be in {sorted(ESTABLISHED_BY_VALUES)}"})
        if raw.get("authority_role") not in AUTHORITY_ROLES:
            errors.append({"where": label, "message": f"`authority_role` must be in {sorted(AUTHORITY_ROLES)}"})
        stale = _check_evidence_refs(label, raw.get("evidence_refs"), sources_by_id, errors)
        dates = {key: raw[key] for key in ("created_on", "updated_on") if key in raw}
        invalid_dates = [key for key, value in dates.items() if not is_valid_date(value)]
        for key in invalid_dates:
            errors.append({"where": label, "message": f"`{key}` must be a date like 2026-01-31"})
        if len(dates) == 2 and not invalid_dates and dates["updated_on"] < dates["created_on"]:
            errors.append({"where": label, "message": "`updated_on` precedes `created_on`"})
        review_state = _check_assertion_review(label, raw.get("review"), errors)
        rec = dict(raw)
        rec["review_state"] = review_state
        rec["stale_evidence_refs"] = stale
        rec["needs_re_review"] = bool(stale)
        enriched.append(rec)
    _check_relation_graph(enriched, errors)
    return enriched, errors


# Filter sources and assertions by export_classification, failing closed unless allowed.
def filter_by_classification(
    sources_by_id: dict[str, dict[str, Any]],
    assertions: list[dict[str, Any]],
    max_classification: str = "internal",
    omit_restricted: bool = False,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    """Enforce export_classification ceiling; transitively strip hidden sources and assertions."""
    ceiling = CLASSIFICATION_RANK[max_classification]
    blocked_sources = sorted(
        sid for sid, src in sources_by_id.items()
        if CLASSIFICATION_RANK.get(src.get("export_classification", "restricted"), 2) > ceiling
    )
    if blocked_sources and not omit_restricted:
        raise RestrictedExportError(blocked_sources, max_classification)
    blocked_src_set = set(blocked_sources)
    kept_sources = {sid: src for sid, src in sources_by_id.items() if sid not in blocked_src_set}
    dropped_asns: set[str] = set()
    kept = list(assertions)
    changed = True
    while changed:
        changed = False
        next_kept: list[dict[str, Any]] = []
        for asn in kept:
            if _references_dropped(asn, blocked_src_set, dropped_asns):
                dropped_asns.add(str(asn.get("id")))
                changed = True
            else:
                next_kept.append(asn)
        kept = next_kept
    return kept_sources, kept, {
        "omitted_sources": len(blocked_sources),
        "omitted_assertions": len(dropped_asns),
    }


# Return True if an assertion cites or links to any omitted source or assertion.
def _references_dropped(
    asn: dict[str, Any],
    dropped_sources: set[str],
    dropped_assertions: set[str],
) -> bool:
    """Check evidence_refs, subject and object for omitted source or assertion IDs."""
    for ref in asn.get("evidence_refs") or []:
        if isinstance(ref, dict) and ref.get("source_id") in dropped_sources:
            return True
    for field in ("subject", "object"):
        val = asn.get(field)
        if not isinstance(val, str):
            continue
        if val.startswith("source:") and val.removeprefix("source:") in dropped_sources:
            return True
        if val.startswith("assertion:") and val.removeprefix("assertion:") in dropped_assertions:
            return True
    return False


# Load and validate optional sources.yaml and assertions.json files.
def load_and_validate_assertions(
    sources_path: Path | None,
    assertions_path: Path | None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    """Load `sources.yaml` and `assertions.json` if present and return validated data."""
    if sources_path is None or not sources_path.exists():
        return {}, [], []
    src_doc = load_yaml_file(sources_path)
    sources_by_id, errors = validate_sources(src_doc)
    if assertions_path is None or not assertions_path.exists():
        return sources_by_id, [], errors
    asn_doc = json.loads(assertions_path.read_text(encoding="utf-8"))
    assertions, asn_errors = validate_assertions(asn_doc, sources_by_id)
    return sources_by_id, assertions, errors + asn_errors
