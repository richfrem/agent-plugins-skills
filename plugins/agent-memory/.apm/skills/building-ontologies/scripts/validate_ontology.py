#!/usr/bin/env python3
"""
Purpose:
    Validate an ontology YAML file for structure, types, identifier safety,
    traceability, action safety, human-review completeness and promotion
    eligibility. Enforces 5-10 competency questions, TBox/ABox separation,
    fail-closed guard operands, same-entity guard preconditions, and transitive
    promotion dependency closure.

Key Input Dependencies:
    - An ontology YAML file (see ../assets/ontology-template.yaml).
    - PyYAML (`pip install -r requirements.txt`).
    - constants.py, yaml_loader.py, promotion.py in this folder.

Usage:
    python3 validate_ontology.py ontology.yaml [--json]
        [--strict-provenance] [--require-review] [--check-promotion]
    Exit codes: 0 no errors, 1 validation/promotion errors, 2 load/YAML/dep error.

Index:
    Report, Report.error, Report.warn  finding and review-count container
    Context                            shared state for one validation run
    is_non_empty_str, is_valid_id,
    is_valid_date, is_non_neg_int,
    is_number                          scalar, date and identifier validators
    expect_list, expect_dict           strict container type checks
    record_element                     register an element for promotion closure
    check_serves                       trace an element to competency questions
    check_review, check_provenance     evidence, status and human review fields
    check_top_level                    required sections, types and instance data
    check_competency_questions         5-10 questions, string ids, uniqueness
    check_synonyms, check_attributes,
    check_lifecycle, check_entities    semantic entities
    check_relationships, check_metrics,
    check_axioms                       other semantic elements
    check_guard_counts,
    check_guard_list_and_pattern,
    check_guard_range,
    _value_matches_attr_type,
    check_guard_type_compatibility,
    check_guard_operands,
    check_guard, check_guards          closed-world rules and operand checks
    check_action_preconditions,
    check_action_transition,
    check_action_approval,
    check_action, check_actions        kinetic actions
    check_coverage                     questions nothing serves
    validate                           run every check, return a Report
    build_parser, render_text,
    render_json, _load_error_report,
    main                               command line interface
"""

import argparse
import datetime
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from constants import (
    AXIOM_KINDS,
    BOOL_TYPES,
    CHECK_KEYS,
    CODE_DEPENDENCY_MISSING,
    CODE_DUPLICATE_YAML_KEY,
    CODE_FILE_READ_ERROR,
    CODE_YAML_SYNTAX_ERROR,
    EXIT_ERRORS,
    EXIT_OK,
    EXIT_UNREADABLE,
    FLOAT_TYPES,
    GUARD_KINDS,
    IDENTIFIER_PATTERN,
    INSTANCE_KEYS,
    INT_TYPES,
    ISO_DATE_PATTERN,
    KIND_GUARD,
    MAX_COMPETENCY_QUESTIONS,
    MIN_COMPETENCY_QUESTIONS,
    NUMERIC_TYPES,
    OPTIONAL_SECTION_TYPES,
    OUTCOMES,
    OUTCOMES_NEEDING_NOTE,
    REQUIRED_SECTION_TYPES,
    RISK_HIGH,
    RISKS,
    STATUSES,
    STRING_TYPES,
    VALUE_CHECK_KEYS,
)
from promotion import (
    ElementRecord,
    evaluate_promotion,
    has_placeholder_evidence,
    is_unresolved_binding,
)
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

_ID_REGEX = re.compile(IDENTIFIER_PATTERN)
_ISO_DATE_REGEX = re.compile(ISO_DATE_PATTERN)


# Holds errors, warnings, review counts and optional promotion summary.
@dataclass
class Report:
    """Collects errors, warnings, review counts and promotion state for one run."""

    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    review_counts: dict[str, int] = field(default_factory=lambda: {
        "total": 0, "unreviewed": 0, "validated": 0, "corrected": 0, "rejected": 0})
    promotion: dict[str, Any] | None = None

    # Record an error at a location in the file.
    def error(self, where: str, message: str, code: str | None = None) -> None:
        """Add an error finding, with an optional machine-readable code."""
        entry: dict[str, str] = {"where": where, "message": message}
        if code is not None:
            entry["code"] = code
        self.errors.append(entry)

    # Record a warning at a location in the file.
    def warn(self, where: str, message: str) -> None:
        """Add a warning finding."""
        self.warnings.append({"where": where, "message": message})


# Mutable cross-reference state shared across validation passes.
@dataclass
class Context:
    """Shared state for one validation run."""

    report: Report
    strict: bool = False
    require_review: bool = False
    check_promotion: bool = False
    review_max_age_days: int | None = None
    today: datetime.date | None = None
    cq_ids: set[str] = field(default_factory=set)
    served: set[str] = field(default_factory=set)
    entities: dict[str, dict[str, Any]] = field(default_factory=dict)
    entity_attrs: dict[str, set[str]] = field(default_factory=dict)
    entity_attr_types: dict[str, dict[str, str]] = field(default_factory=dict)
    guards: dict[str, dict[str, Any]] = field(default_factory=dict)
    elements: dict[str, ElementRecord] = field(default_factory=dict)


# Return True if value is a non-empty string.
def is_non_empty_str(value: Any) -> bool:
    """Check that `value` is a string containing non-whitespace characters."""
    return isinstance(value, str) and bool(value.strip())


# Return True if value is a valid identifier free of compound-ID separators.
def is_valid_id(value: Any) -> bool:
    """Check that `value` is a string matching IDENTIFIER_PATTERN."""
    return isinstance(value, str) and bool(_ID_REGEX.match(value))


# Return True if value is a valid YYYY-MM-DD date (str or datetime.date).
def is_valid_date(value: Any) -> bool:
    """Check that `value` is a valid calendar date, rejecting lists/dicts/bools."""
    if isinstance(value, datetime.datetime) or isinstance(value, bool):
        return False
    if isinstance(value, datetime.date):
        return True
    if not isinstance(value, str) or not _ISO_DATE_REGEX.match(value.strip()):
        return False
    try:
        datetime.date.fromisoformat(value.strip())
    except ValueError:
        return False
    return True


# Return True if value is a non-negative integer (excluding booleans).
def is_non_neg_int(value: Any) -> bool:
    """Check that `value` is an int >= 0 and not a bool."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


# Return True if value is an int or float (excluding booleans).
def is_number(value: Any) -> bool:
    """Check that `value` is a numeric int/float and not a bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# Validate that an optional container field is a list when present.
def expect_list(ctx: Context, where: str, container: dict[str, Any], key: str) -> list[Any]:
    """Return `container[key]` if it is a list; record a type error if wrong."""
    if key not in container or container[key] is None:
        return []
    val = container[key]
    if not isinstance(val, list):
        ctx.report.error(f"{where}.{key}", f"expected a list, got {type(val).__name__}")
        return []
    return val


# Validate that a list item is a mapping before inspecting its fields.
def expect_dict(ctx: Context, where: str, raw: Any) -> dict[str, Any] | None:
    """Return `raw` if it is a dict, otherwise record an error and return None."""
    if not isinstance(raw, dict):
        ctx.report.error(where, f"expected a mapping, got {type(raw).__name__}")
        return None
    return raw


# Register a reviewable element and its scoped dependencies for promotion checks.
def record_element(
    ctx: Context,
    scoped_id: str,
    where: str,
    item: dict[str, Any],
    deps: list[str],
    unresolved_bindings: list[str] | None = None,
) -> None:
    """Store an ElementRecord if `scoped_id` has not already been registered."""
    if scoped_id in ctx.elements:
        return
    review = item.get("review")
    outcome = review.get("outcome") if isinstance(review, dict) else None
    status = item.get("status")
    evidence = item.get("evidence") if isinstance(item.get("evidence"), list) else []
    ctx.elements[scoped_id] = ElementRecord(
        scoped_id=scoped_id,
        where=where,
        review_outcome=outcome if isinstance(outcome, str) else None,
        status=status if isinstance(status, str) else None,
        evidence=evidence,
        deps=deps,
        unresolved_bindings=unresolved_bindings or [],
    )


# Require a non-empty `serves` list of strings naming known competency questions.
def check_serves(ctx: Context, where: str, item: dict[str, Any]) -> None:
    """Check that `item` traces to known competency questions and remember which."""
    serves = item.get("serves")
    if not isinstance(serves, list) or not serves:
        ctx.report.error(where, "missing `serves`: every element must trace to a competency question")
        return
    for cq in serves:
        if not isinstance(cq, str):
            ctx.report.error(where, f"`serves` entry must be a string, got {type(cq).__name__}")
        elif cq in ctx.cq_ids:
            ctx.served.add(cq)
        else:
            ctx.report.error(where, f"serves unknown competency question '{cq}'")


# Check the human review record of one element and count the outcome.
def check_review(ctx: Context, where: str, item: dict[str, Any]) -> None:
    """Validate `review` ({outcome, by, on, note}) and update review counts."""
    counts = ctx.report.review_counts
    raw_review = item.get("review")
    if raw_review is None:
        counts["unreviewed"] += 1
        if ctx.require_review:
            ctx.report.error(where, "no human `review` outcome recorded")
        return
    if not isinstance(raw_review, dict) or not raw_review:
        counts["unreviewed"] += 1
        ctx.report.error(where, "`review` must be a non-empty mapping")
        return
    outcome = raw_review.get("outcome")
    if not isinstance(outcome, str) or outcome not in OUTCOMES:
        ctx.report.error(where, f"`review.outcome` must be one of {sorted(OUTCOMES)}")
        return
    counts[outcome] += 1
    if not is_non_empty_str(raw_review.get("by")) or not is_valid_date(raw_review.get("on")):
        ctx.report.error(where, "`review` needs string `by` and YYYY-MM-DD date `on`")
    if outcome in OUTCOMES_NEEDING_NOTE and not is_non_empty_str(raw_review.get("note")):
        ctx.report.error(where, f"`review.note` is required for a {outcome} item")
    check_review_age(ctx, where, raw_review.get("on"))


# Warn (never fail) when a review is older than the optional `review_max_age_days`.
def check_review_age(ctx: Context, where: str, on: Any) -> None:
    """Add a staleness warning if `on` is older than the configured limit."""
    limit = ctx.review_max_age_days
    if not limit or not is_valid_date(on):
        return
    today = ctx.today or datetime.date.today()
    when = on if isinstance(on, datetime.date) else datetime.date.fromisoformat(on)
    age = (today - when).days
    if age > limit:
        ctx.report.warn(where, f"review is {age} days old (limit {limit}): ask the reviewer to confirm it still holds")


# Check evidence, status and review on one element.
def check_provenance(ctx: Context, where: str, item: dict[str, Any]) -> None:
    """Check `evidence`, `status` and `review`; warn on placeholder citations."""
    report = ctx.report
    flag = report.error if ctx.strict else report.warn
    evidence = item.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        flag(where, "missing `evidence` (list of source citations)")
    elif has_placeholder_evidence(evidence):
        report.warn(where, "`evidence` contains placeholder citation (allowed in draft, blocked at promotion)")
    status = item.get("status")
    if status is None:
        flag(where, "missing `status` (observed, reported or inferred)")
    elif not isinstance(status, str) or status not in STATUSES:
        report.error(where, f"`status` must be one of {sorted(STATUSES)}")
    report.review_counts["total"] += 1
    check_review(ctx, where, item)


# Check required sections, exact section types, instance keys and abox reference.
def check_top_level(ctx: Context, doc: dict[str, Any]) -> None:
    """Validate top-level section presence, types and TBox/ABox separation."""
    for key in INSTANCE_KEYS:
        if key in doc:
            ctx.report.error(key, "instance data (ABox) must not live in the ontology; use `abox.source`")
    for key, expected in REQUIRED_SECTION_TYPES.items():
        if key not in doc:
            ctx.report.error(key, "required section is missing")
        elif not isinstance(doc[key], expected):
            ctx.report.error(key, f"expected {expected.__name__}, got {type(doc[key]).__name__}")
    for key, expected in OPTIONAL_SECTION_TYPES.items():
        if key in doc and doc[key] is not None and not isinstance(doc[key], expected):
            ctx.report.error(key, f"expected {expected.__name__}, got {type(doc[key]).__name__}")
    abox = doc.get("abox")
    if not isinstance(abox, dict) or not is_non_empty_str(abox.get("source")):
        ctx.report.warn("abox", "no `abox.source`; say where instance data lives (or `unknown`)")


# Check the 5-10 competency questions and collect their validated string ids.
def check_competency_questions(ctx: Context, doc: dict[str, Any]) -> None:
    """Check question fields, valid string ids, uniqueness and count limits."""
    raw_cqs = doc.get("competency_questions")
    if not isinstance(raw_cqs, list):
        return
    for i, raw in enumerate(raw_cqs):
        where = f"competency_questions[{i}]"
        cq = expect_dict(ctx, where, raw)
        if cq is None:
            continue
        cq_id = cq.get("id")
        if not is_valid_id(cq_id):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
        elif cq_id in ctx.cq_ids:
            ctx.report.error(where, f"duplicate id '{cq_id}'")
        else:
            ctx.cq_ids.add(cq_id)
        for name in ("question", "decision"):
            if not is_non_empty_str(cq.get(name)):
                ctx.report.error(where, f"missing `{name}`")
    if not MIN_COMPETENCY_QUESTIONS <= len(raw_cqs) <= MAX_COMPETENCY_QUESTIONS:
        ctx.report.error(
            "competency_questions",
            f"need {MIN_COMPETENCY_QUESTIONS}-{MAX_COMPETENCY_QUESTIONS} questions, found {len(raw_cqs)}",
        )


# Check one entity's synonyms; `(system, term)` may resolve to one entity only.
def check_synonyms(ctx: Context, where: str, ent: dict[str, Any], terms: dict[tuple[str, str], str]) -> None:
    """Check synonym fields and report a `(system, term)` resolving to two entities."""
    eid = ent.get("id")
    for idx, raw in enumerate(expect_list(ctx, where, ent, "synonyms")):
        swhere = f"{where}.synonyms[{idx}]"
        syn = expect_dict(ctx, swhere, raw)
        if syn is None:
            continue
        if not is_non_empty_str(syn.get("term")) or not is_non_empty_str(syn.get("system")):
            ctx.report.error(swhere, "synonym needs non-empty string `term` and `system`")
            continue
        key = (syn["system"].strip().lower(), syn["term"].strip().lower())
        if key in terms and terms[key] != eid:
            ctx.report.error(
                swhere,
                f"term '{syn['term']}' in system '{syn['system']}' also resolves to '{terms[key]}': ambiguous synonym",
            )
        elif isinstance(eid, str):
            terms[key] = eid


# Check each attribute of an entity and register it for cross-references.
def check_attributes(ctx: Context, where: str, eid: str, ent: dict[str, Any]) -> None:
    """Check attribute fields, uniqueness, traceability, provenance and deps."""
    seen: set[str] = set()
    for j, raw in enumerate(expect_list(ctx, where, ent, "attributes")):
        awhere = f"{where}.attributes[{j}]"
        attr = expect_dict(ctx, awhere, raw)
        if attr is None:
            continue
        aname = attr.get("name")
        label = f"{awhere} ({aname})"
        if not is_valid_id(aname):
            ctx.report.error(label, "missing or invalid `name` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
        elif aname in seen:
            ctx.report.error(label, f"duplicate attribute name '{aname}' on entity '{eid}'")
        else:
            seen.add(aname)
            ctx.entity_attrs.setdefault(eid, set()).add(aname)
            if is_non_empty_str(attr.get("type")):
                ctx.entity_attr_types.setdefault(eid, {})[aname] = attr["type"].strip().lower()
            record_element(ctx, f"attr:{eid}.{aname}", label, attr, [f"entity:{eid}"])
        for field_name in ("type", "source_of_truth"):
            if not is_non_empty_str(attr.get(field_name)):
                ctx.report.error(label, f"missing `{field_name}`")
        check_serves(ctx, label, attr)
        check_provenance(ctx, label, attr)


# Check an entity's lifecycle states and transitions.
def check_lifecycle(ctx: Context, where: str, ent: dict[str, Any]) -> None:
    """Check that `initial` and every transition use declared string states."""
    if "lifecycle" not in ent or ent["lifecycle"] is None:
        return
    lifecycle = expect_dict(ctx, f"{where}.lifecycle", ent["lifecycle"])
    if lifecycle is None:
        return
    raw_states = expect_list(ctx, f"{where}.lifecycle", lifecycle, "states")
    states = {s for s in raw_states if is_non_empty_str(s)}
    if len(states) != len(raw_states):
        ctx.report.error(f"{where}.lifecycle", "lifecycle `states` must be unique non-empty strings")
    initial = lifecycle.get("initial")
    if not isinstance(initial, str) or initial not in states:
        ctx.report.error(where, "lifecycle `initial` is not one of `states`")
    for idx, raw in enumerate(expect_list(ctx, f"{where}.lifecycle", lifecycle, "transitions")):
        step = expect_dict(ctx, f"{where}.lifecycle.transitions[{idx}]", raw)
        if step is None:
            continue
        src, dst = step.get("from"), step.get("to")
        if not isinstance(src, str) or not isinstance(dst, str) or src not in states or dst not in states:
            ctx.report.error(where, f"transition {src}->{dst} uses an unknown state")


# Check every entity and register it for later cross-references.
def check_entities(ctx: Context, sem: dict[str, Any]) -> None:
    """Check entities, their synonyms, attributes and lifecycles."""
    terms: dict[tuple[str, str], str] = {}
    for i, raw in enumerate(expect_list(ctx, "semantic", sem, "entities")):
        base = f"semantic.entities[{i}]"
        ent = expect_dict(ctx, base, raw)
        if ent is None:
            continue
        eid = ent.get("id")
        where = f"{base} ({eid})"
        if not is_valid_id(eid):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
            continue
        if eid in ctx.entities:
            ctx.report.error(where, "duplicate entity id")
            continue
        ctx.entities[eid] = ent
        ctx.entity_attrs.setdefault(eid, set())
        if not is_non_empty_str(ent.get("definition")):
            ctx.report.error(where, "missing `definition`")
        check_serves(ctx, where, ent)
        check_provenance(ctx, where, ent)
        record_element(ctx, f"entity:{eid}", where, ent, [])
        check_synonyms(ctx, where, ent, terms)
        check_attributes(ctx, where, eid, ent)
        check_lifecycle(ctx, where, ent)


# Check typed, directed relationships between known entities.
def check_relationships(ctx: Context, sem: dict[str, Any]) -> None:
    """Check relationship ids, endpoints, traceability, provenance and deps."""
    seen: set[str] = set()
    for i, raw in enumerate(expect_list(ctx, "semantic", sem, "relationships")):
        base = f"semantic.relationships[{i}]"
        rel = expect_dict(ctx, base, raw)
        if rel is None:
            continue
        rid = rel.get("id")
        where = f"{base} ({rid})"
        if not is_valid_id(rid):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
        elif rid in seen:
            ctx.report.error(where, "duplicate relationship id")
        else:
            seen.add(rid)
        deps: list[str] = []
        for end in ("from", "to"):
            target = rel.get(end)
            if not isinstance(target, str) or target not in ctx.entities:
                ctx.report.error(where, f"`{end}` '{target}' is not a known entity")
            else:
                deps.append(f"entity:{target}")
        check_serves(ctx, where, rel)
        check_provenance(ctx, where, rel)
        if is_valid_id(rid):
            record_element(ctx, f"rel:{rid}", where, rel, deps)


# Check codified metric definitions and id uniqueness.
def check_metrics(ctx: Context, sem: dict[str, Any]) -> None:
    """Check metric fields, unique ids, traceability and provenance."""
    seen: set[str] = set()
    for i, raw in enumerate(expect_list(ctx, "semantic", sem, "metrics")):
        base = f"semantic.metrics[{i}]"
        metric = expect_dict(ctx, base, raw)
        if metric is None:
            continue
        mid = metric.get("id")
        where = f"{base} ({mid})"
        if not is_valid_id(mid):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
        elif mid in seen:
            ctx.report.error(where, "duplicate metric id")
        else:
            seen.add(mid)
        for name in ("definition", "owner"):
            if not is_non_empty_str(metric.get(name)):
                ctx.report.error(where, f"missing `{name}`")
        check_serves(ctx, where, metric)
        check_provenance(ctx, where, metric)
        if is_valid_id(mid):
            record_element(ctx, f"metric:{mid}", where, metric, [])


# Check open-world axioms (meaning only; never gates) including provenance.
def check_axioms(ctx: Context, sem: dict[str, Any]) -> None:
    """Check axiom ids, kinds, endpoints, provenance and promotion deps."""
    seen: set[str] = set()
    for i, raw in enumerate(expect_list(ctx, "semantic", sem, "axioms")):
        base = f"semantic.axioms[{i}]"
        axiom = expect_dict(ctx, base, raw)
        if axiom is None:
            continue
        axid = axiom.get("id")
        where = f"{base} ({axid})"
        if not is_valid_id(axid):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
        elif axid in seen:
            ctx.report.error(where, "duplicate axiom id")
        else:
            seen.add(axid)
        kind = axiom.get("kind")
        if not isinstance(kind, str) or kind not in AXIOM_KINDS:
            ctx.report.error(where, f"kind must be one of {sorted(AXIOM_KINDS)}")
        deps: list[str] = []
        for end in ("subject", "object"):
            target = axiom.get(end)
            if not isinstance(target, str) or target not in ctx.entities:
                ctx.report.error(where, f"`{end}` '{target}' is not a known entity")
            else:
                deps.append(f"entity:{target}")
        check_provenance(ctx, where, axiom)
        if is_valid_id(axid):
            record_element(ctx, f"axiom:{axid}", where, axiom, deps)


# Validate count bounds (min_count, max_count) on a guard check mapping.
def check_guard_counts(ctx: Context, where: str, check: dict[str, Any]) -> tuple[int | None, int | None]:
    """Validate `min_count` and `max_count` as non-negative ints with min <= max."""
    min_c = check.get("min_count")
    max_c = check.get("max_count")
    if "min_count" in check and not is_non_neg_int(min_c):
        ctx.report.error(where, "`check.min_count` must be a non-negative integer")
        min_c = None
    if "max_count" in check and not is_non_neg_int(max_c):
        ctx.report.error(where, "`check.max_count` must be a non-negative integer")
        max_c = None
    if min_c is not None and max_c is not None and min_c > max_c:
        ctx.report.error(where, "`check.min_count` must be <= `check.max_count`")
    return min_c, max_c


# Validate list (`in`, `not_in`) and regex (`pattern`) operands on a guard.
def check_guard_list_and_pattern(ctx: Context, where: str, check: dict[str, Any]) -> None:
    """Validate list and regex operands on a guard check."""
    for key in ("in", "not_in"):
        if key in check and (not isinstance(check[key], list) or not check[key]):
            ctx.report.error(where, f"`check.{key}` must be a non-empty list")
    if "pattern" not in check:
        return
    pat = check["pattern"]
    if not is_non_empty_str(pat):
        ctx.report.error(where, "`check.pattern` must be a non-empty string")
        return
    try:
        re.compile(pat)
    except re.error as exc:
        ctx.report.error(where, f"`check.pattern` is not a valid regex: {exc}")


# Validate numeric range (`min`, `max`) operands on a guard.
def check_guard_range(ctx: Context, where: str, check: dict[str, Any]) -> None:
    """Validate numeric `min` and `max` operands with min <= max."""
    lo, hi = check.get("min"), check.get("max")
    if "min" in check and not is_number(lo):
        ctx.report.error(where, "`check.min` must be a number")
    if "max" in check and not is_number(hi):
        ctx.report.error(where, "`check.max` must be a number")
    if is_number(lo) and is_number(hi) and lo > hi:
        ctx.report.error(where, "`check.min` must be <= `check.max`")


# Check whether one scalar value is compatible with a declared attribute type.
def _value_matches_attr_type(val: Any, attr_type: str) -> bool:
    """Return True if `val` matches the declared attribute type family."""
    if attr_type in STRING_TYPES:
        return isinstance(val, str)
    if attr_type in INT_TYPES:
        return isinstance(val, int) and not isinstance(val, bool)
    if attr_type in FLOAT_TYPES:
        return is_number(val)
    if attr_type in BOOL_TYPES:
        return isinstance(val, bool)
    return True


# Check guard value operands against the target attribute's declared type.
def check_guard_type_compatibility(
    ctx: Context,
    where: str,
    check: dict[str, Any],
    attr_type: str | None,
) -> None:
    """Reject guard operators or list values incompatible with `attr_type`."""
    if not attr_type:
        return
    if attr_type in STRING_TYPES and ({"min", "max"} & set(check)):
        ctx.report.error(where, f"`min`/`max` cannot be used on string attribute type '{attr_type}'")
    if attr_type in NUMERIC_TYPES and "pattern" in check:
        ctx.report.error(where, f"`pattern` cannot be used on numeric attribute type '{attr_type}'")
    if attr_type in BOOL_TYPES and ({"pattern", "min", "max"} & set(check)):
        ctx.report.error(where, f"`pattern`/`min`/`max` cannot be used on boolean attribute type '{attr_type}'")
    for key in ("in", "not_in"):
        vals = check.get(key)
        if isinstance(vals, list) and any(not _value_matches_attr_type(v, attr_type) for v in vals):
            ctx.report.error(where, f"`check.{key}` contains value(s) incompatible with attribute type '{attr_type}'")


# Validate guard `check` keys, operand types and fail-closed missing-value rule.
def check_guard_operands(ctx: Context, where: str, raw_check: Any, attr_type: str | None = None) -> None:
    """Validate guard `check` mapping and enforce fail-closed presence rules."""
    if not isinstance(raw_check, dict) or not raw_check or not set(raw_check) <= CHECK_KEYS:
        ctx.report.error(where, f"`check` needs a non-empty mapping with keys in {sorted(CHECK_KEYS)}")
        return
    min_c, max_c = check_guard_counts(ctx, where, raw_check)
    check_guard_list_and_pattern(ctx, where, raw_check)
    check_guard_range(ctx, where, raw_check)
    check_guard_type_compatibility(ctx, where, raw_check, attr_type)
    has_value_ops = bool(set(raw_check) & VALUE_CHECK_KEYS)
    if has_value_ops and (min_c is None or min_c < 1):
        ctx.report.error(
            where,
            "value checks require `min_count >= 1` so missing data fails closed; "
            "use `max_count: 0` alone to require absence",
        )
    if max_c == 0 and has_value_ops:
        ctx.report.error(where, "`max_count: 0` cannot be combined with value operators")


# Check one closed-world guard or invariant.
def check_guard(ctx: Context, where: str, gid: str, guard: dict[str, Any]) -> None:
    """Check kind, entity, path, operands, message, provenance and deps."""
    kind = guard.get("kind")
    if not isinstance(kind, str) or kind not in GUARD_KINDS:
        ctx.report.error(where, "kind must be `guard` or `invariant`")
    entity_id = guard.get("entity")
    path = guard.get("path")
    deps: list[str] = []
    attr_type: str | None = None
    if not isinstance(entity_id, str) or entity_id not in ctx.entities:
        ctx.report.error(where, f"entity '{entity_id}' is not known")
    else:
        deps.append(f"entity:{entity_id}")
        if not isinstance(path, str) or path not in ctx.entity_attrs.get(entity_id, set()):
            ctx.report.error(where, f"path '{path}' is not an attribute of {entity_id}")
        else:
            deps.append(f"attr:{entity_id}.{path}")
            attr_type = ctx.entity_attr_types.get(entity_id, {}).get(path)
    check_guard_operands(ctx, where, guard.get("check"), attr_type)
    if not is_non_empty_str(guard.get("message")):
        ctx.report.error(where, "missing `message` shown when the check fails")
    check_provenance(ctx, where, guard)
    record_element(ctx, f"guard:{gid}", where, guard, deps)


# Check all guards and invariants and register them by validated string id.
def check_guards(ctx: Context, kin: dict[str, Any]) -> None:
    """Check each guard and remember it for action preconditions."""
    for i, raw in enumerate(expect_list(ctx, "kinetic", kin, "guards")):
        base = f"kinetic.guards[{i}]"
        guard = expect_dict(ctx, base, raw)
        if guard is None:
            continue
        gid = guard.get("id")
        where = f"{base} ({gid})"
        if not is_valid_id(gid):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
            continue
        if gid in ctx.guards:
            ctx.report.error(where, "duplicate guard id")
            continue
        ctx.guards[gid] = guard
        check_guard(ctx, where, gid, guard)


# An action must list same-entity `kind: guard` preconditions that exist.
def check_action_preconditions(ctx: Context, where: str, act: dict[str, Any]) -> list[str]:
    """Check preconditions exist, are `kind: guard`, and target the action entity."""
    pre = act.get("preconditions")
    if not isinstance(pre, list) or not pre:
        ctx.report.error(where, "state-changing action needs at least one closed-world precondition")
        return []
    guard_deps: list[str] = []
    act_entity = act.get("entity")
    for gid in pre:
        if not isinstance(gid, str) or gid not in ctx.guards:
            ctx.report.error(where, f"precondition '{gid}' is not a defined guard")
            continue
        guard = ctx.guards[gid]
        if guard.get("kind") != KIND_GUARD:
            ctx.report.error(where, f"precondition '{gid}' must have kind `guard`, not `{guard.get('kind')}`")
        elif isinstance(act_entity, str) and guard.get("entity") != act_entity:
            ctx.report.error(
                where,
                f"precondition '{gid}' targets entity '{guard.get('entity')}', not action entity '{act_entity}'",
            )
        guard_deps.append(f"guard:{gid}")
    return guard_deps


# The post-condition must be a permitted lifecycle transition.
def check_action_transition(ctx: Context, where: str, act: dict[str, Any], ent: dict[str, Any]) -> None:
    """Check the action's `transition` against the entity lifecycle."""
    lifecycle = ent.get("lifecycle") if isinstance(ent.get("lifecycle"), dict) else {}
    raw_transitions = lifecycle.get("transitions") if isinstance(lifecycle.get("transitions"), list) else []
    allowed = {
        (t.get("from"), t.get("to"))
        for t in raw_transitions
        if isinstance(t, dict) and isinstance(t.get("from"), str) and isinstance(t.get("to"), str)
    }
    step = act.get("transition")
    if not isinstance(step, dict) or not step:
        ctx.report.error(where, "missing post-condition `transition` {from, to}")
    else:
        src, dst = step.get("from"), step.get("to")
        if not isinstance(src, str) or not isinstance(dst, str) or (src, dst) not in allowed:
            states = sorted({s for s in (lifecycle.get("states") or []) if isinstance(s, str)})
            ctx.report.error(
                where,
                f"transition {src}->{dst} is not in the entity lifecycle (states: {states})",
            )


# Risk and the human-in-the-loop approval gate.
def check_action_approval(ctx: Context, where: str, act: dict[str, Any]) -> None:
    """Check `risk`, boolean `approval.required` and approver_role requirements."""
    risk = act.get("risk")
    if not isinstance(risk, str) or risk not in RISKS:
        ctx.report.error(where, f"`risk` must be one of {sorted(RISKS)}")
    approval = act.get("approval")
    if not isinstance(approval, dict) or "required" not in approval:
        ctx.report.error(where, "missing `approval.required` (true or false)")
        return
    req = approval["required"]
    if not isinstance(req, bool):
        ctx.report.error(where, f"`approval.required` must be a boolean, got {type(req).__name__}")
        return
    if req and not is_non_empty_str(approval.get("approver_role")):
        ctx.report.error(where, "approval required but no `approver_role`")
    elif risk == RISK_HIGH and not req:
        ctx.report.error(where, "high-risk action must require human approval")


# Check one state-changing action.
def check_action(ctx: Context, where: str, aid: str, act: dict[str, Any]) -> None:
    """Check tool, entity, traceability, provenance, guards, transition, approval."""
    if not is_non_empty_str(act.get("tool")):
        ctx.report.error(where, "missing `tool`")
    entity_id = act.get("entity")
    ent = ctx.entities.get(entity_id) if isinstance(entity_id, str) else None
    deps: list[str] = []
    if ent is None:
        ctx.report.error(where, f"entity '{entity_id}' is not known")
    else:
        deps.append(f"entity:{entity_id}")
    check_serves(ctx, where, act)
    check_provenance(ctx, where, act)
    deps.extend(check_action_preconditions(ctx, where, act))
    if ent is not None:
        check_action_transition(ctx, where, act, ent)
    check_action_approval(ctx, where, act)
    unresolved: list[str] = []
    if is_unresolved_binding(act.get("tool")):
        unresolved.append("tool")
    approval = act.get("approval")
    if isinstance(approval, dict) and approval.get("required") is True:
        if is_unresolved_binding(approval.get("approver_role")):
            unresolved.append("approver_role")
    record_element(ctx, f"action:{aid}", where, act, deps, unresolved)


# Check every action in the kinetic layer and enforce id uniqueness.
def check_actions(ctx: Context, kin: dict[str, Any]) -> None:
    """Check each kinetic action and reject duplicate action ids."""
    seen: set[str] = set()
    for i, raw in enumerate(expect_list(ctx, "kinetic", kin, "actions")):
        base = f"kinetic.actions[{i}]"
        act = expect_dict(ctx, base, raw)
        if act is None:
            continue
        aid = act.get("id")
        where = f"{base} ({aid})"
        if not is_valid_id(aid):
            ctx.report.error(where, "missing or invalid `id` (must match ^[A-Za-z][A-Za-z0-9_-]*$)")
            continue
        if aid in seen:
            ctx.report.error(where, "duplicate action id")
            continue
        seen.add(aid)
        check_action(ctx, where, aid, act)


# Warn about questions that nothing serves.
def check_coverage(ctx: Context) -> None:
    """Warn for each competency question that no element serves."""
    for cq in sorted(ctx.cq_ids - ctx.served):
        ctx.report.warn(f"competency_questions ({cq})", "no element serves this question: the model may be incomplete")


# Run every check on a parsed document.
def validate(
    doc: Any,
    strict: bool = False,
    require_review: bool = False,
    check_promotion: bool = False,
    review_max_age_days: int | None = None,
    today: datetime.date | None = None,
) -> Report:
    """Return a Report for a parsed ontology document."""
    report = Report()
    if not isinstance(doc, dict):
        report.error("file", "top level must be a mapping")
        return report
    ctx = Context(
        report=report,
        strict=strict,
        require_review=require_review,
        check_promotion=check_promotion,
        review_max_age_days=review_max_age_days if review_max_age_days is not None else (
            doc.get("review_max_age_days") if isinstance(doc.get("review_max_age_days"), int) else None),
        today=today,
    )
    check_top_level(ctx, doc)
    check_competency_questions(ctx, doc)
    sem = doc.get("semantic") if isinstance(doc.get("semantic"), dict) else {}
    kin = doc.get("kinetic") if isinstance(doc.get("kinetic"), dict) else {}
    check_entities(ctx, sem)
    check_relationships(ctx, sem)
    check_metrics(ctx, sem)
    check_axioms(ctx, sem)
    check_guards(ctx, kin)
    check_actions(ctx, kin)
    check_coverage(ctx)
    if check_promotion:
        report.promotion = evaluate_promotion(ctx.elements, report)
    return report


# Build the command line parser.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    parser = argparse.ArgumentParser(description="Validate an ontology YAML file.")
    parser.add_argument("path", help="ontology YAML file")
    parser.add_argument("--json", action="store_true", help="print a JSON report")
    parser.add_argument(
        "--strict-provenance",
        action="store_true",
        help="missing `evidence` or `status` is an error, not a warning",
    )
    parser.add_argument(
        "--require-review",
        action="store_true",
        help="every element must have a recorded human `review` outcome (including rejected)",
    )
    parser.add_argument(
        "--check-promotion",
        action="store_true",
        help="check promotion eligibility (omit isolated rejections, block dependent items, reject placeholders)",
    )
    parser.add_argument(
        "--review-max-age-days",
        type=int,
        default=None,
        help="warn (never fail) on reviews older than N days; overrides `review_max_age_days` in the file",
    )
    return parser


# Print the human-readable report.
def render_text(report: Report) -> None:
    """Print findings, review summary and optional promotion status."""
    for item in report.errors:
        print(f"ERROR   {item['where']}: {item['message']}")
    for item in report.warnings:
        print(f"WARNING {item['where']}: {item['message']}")
    counts = report.review_counts
    print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    print(
        f"review: {counts['unreviewed']} of {counts['total']} elements unreviewed; "
        f"{counts['validated']} validated, {counts['corrected']} corrected, {counts['rejected']} rejected"
    )
    if report.promotion is not None:
        prom = report.promotion
        print(
            f"promotion: ready={prom['ready']} readiness={prom.get('readiness')} "
            f"({len(prom['eligible_ids'])} eligible, {len(prom['excluded_ids'])} excluded, "
            f"{len(prom['blocked'])} blocked)"
        )


# Print the machine-readable report.
def render_json(report: Report) -> None:
    """Print the report as JSON, including `promotion` only when requested."""
    payload: dict[str, Any] = {
        "ok": not report.errors,
        "review": report.review_counts,
        "errors": report.errors,
        "warnings": report.warnings,
    }
    if report.promotion is not None:
        payload["promotion"] = report.promotion
    print(json.dumps(payload, indent=2))


# Emit a load failure in either JSON or plain stderr form and return exit code 2.
def _load_error_report(as_json: bool, code: str, message: str) -> int:
    """Report a file/YAML/dependency load error and return EXIT_UNREADABLE."""
    if as_json:
        report = Report()
        report.error("file", message, code=code)
        render_json(report)
    else:
        print(message, file=sys.stderr)
    return EXIT_UNREADABLE


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Read the file, validate it, print the report and return the exit code."""
    args = build_parser().parse_args(argv)
    if yaml is None:
        return _load_error_report(
            args.json, CODE_DEPENDENCY_MISSING, "PyYAML is required: pip install -r requirements.txt"
        )
    try:
        doc = load_yaml_file(Path(args.path))
    except DuplicateKeyError as exc:
        return _load_error_report(args.json, CODE_DUPLICATE_YAML_KEY, f"cannot load {args.path}: {exc}")
    except yaml.YAMLError as exc:
        return _load_error_report(args.json, CODE_YAML_SYNTAX_ERROR, f"cannot parse {args.path}: {exc}")
    except (OSError, UnicodeDecodeError) as exc:
        return _load_error_report(args.json, CODE_FILE_READ_ERROR, f"cannot read {args.path}: {exc}")
    report = validate(
        doc,
        strict=args.strict_provenance,
        require_review=args.require_review,
        check_promotion=args.check_promotion,
        review_max_age_days=args.review_max_age_days,
    )
    (render_json if args.json else render_text)(report)
    return EXIT_ERRORS if report.errors else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
