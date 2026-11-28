#!/usr/bin/env python3
"""
Purpose:
    Validate an ontology YAML file for structure, traceability, action safety and
    human-review provenance. Checks 5-10 competency questions, that every element
    traces to one, that the schema holds no instance data, that state-changing
    actions have closed-world guards and approval, and that review outcomes are
    well formed.

Key Input Dependencies:
    - An ontology YAML file (see ../assets/ontology-template.yaml).
    - PyYAML (`pip install pyyaml`).
    - constants.py in this folder (allowed values, limits, exit codes).

Usage:
    python3 validate_ontology.py ontology.yaml [--json]
        [--strict-provenance] [--require-review]
    Exit codes: 0 no errors, 1 errors found, 2 unreadable file or PyYAML missing.

Index:
    Report.error, Report.warn          record a finding
    Context                            shared state for one validation run
    as_list, as_dict                   tolerant type coercion
    check_serves                       trace an element to competency questions
    check_review, check_provenance     evidence, status and human review fields
    check_top_level                    required sections and instance data
    check_competency_questions         5-10 questions, unique ids
    check_synonyms, check_attributes,
    check_lifecycle, check_entities    semantic entities
    check_relationships, check_metrics,
    check_axioms                       other semantic elements
    check_guard, check_guards          closed-world rules
    check_action_preconditions,
    check_action_transition,
    check_action_approval, check_action,
    check_actions                      kinetic actions
    check_coverage                     questions nothing serves
    validate                           run every check, return a Report
    build_parser, render_text,
    render_json, main                  command line interface
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from constants import (
    AXIOM_KINDS,
    CHECK_KEYS,
    EXIT_ERRORS,
    EXIT_OK,
    EXIT_UNREADABLE,
    GUARD_KINDS,
    INSTANCE_KEYS,
    MAX_COMPETENCY_QUESTIONS,
    MIN_COMPETENCY_QUESTIONS,
    OUTCOMES,
    OUTCOMES_NEEDING_NOTE,
    REQUIRED_SECTIONS,
    RISK_HIGH,
    RISKS,
    STATUSES,
)

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


@dataclass
class Report:
    """Collects errors, warnings and review counts for one run."""

    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    review_counts: dict[str, int] = field(default_factory=lambda: {
        "total": 0, "unreviewed": 0, "validated": 0, "corrected": 0, "rejected": 0})

    # Record an error at a location in the file.
    def error(self, where: str, message: str) -> None:
        """Add an error finding."""
        self.errors.append({"where": where, "message": message})

    # Record a warning at a location in the file.
    def warn(self, where: str, message: str) -> None:
        """Add a warning finding."""
        self.warnings.append({"where": where, "message": message})


@dataclass
class Context:
    """Shared state for one validation run."""

    report: Report
    strict: bool = False
    require_review: bool = False
    cq_ids: set = field(default_factory=set)
    served: set = field(default_factory=set)
    entities: dict[str, dict] = field(default_factory=dict)
    guards: dict[str, dict] = field(default_factory=dict)


# Coerce a value to a list, or an empty list.
def as_list(value: Any) -> list:
    """Return `value` if it is a list, else an empty list."""
    return value if isinstance(value, list) else []


# Coerce a value to a dict, or an empty dict.
def as_dict(value: Any) -> dict:
    """Return `value` if it is a dict, else an empty dict."""
    return value if isinstance(value, dict) else {}


# Require a non-empty `serves` list that names known competency questions.
def check_serves(ctx: Context, where: str, item: dict) -> None:
    """Check that `item` traces to known competency questions and remember which."""
    serves = item.get("serves")
    if not isinstance(serves, list) or not serves:
        ctx.report.error(where, "missing `serves`: every element must trace to a competency question")
        return
    for cq in serves:
        if cq in ctx.cq_ids:
            ctx.served.add(cq)
        else:
            ctx.report.error(where, f"serves unknown competency question '{cq}'")


# Check the human review record of one element and count the outcome.
def check_review(ctx: Context, where: str, item: dict) -> None:
    """Validate `review` ({outcome, by, on, note}) and update the review counts."""
    counts = ctx.report.review_counts
    review = as_dict(item.get("review"))
    if not review:
        counts["unreviewed"] += 1
        if ctx.require_review:
            ctx.report.error(where, "no human `review` outcome recorded")
        return
    outcome = review.get("outcome")
    if outcome not in OUTCOMES:
        ctx.report.error(where, f"`review.outcome` must be one of {sorted(OUTCOMES)}")
        return
    counts[outcome] += 1
    if not review.get("by") or not review.get("on"):
        ctx.report.error(where, "`review` needs `by` and `on` (who decided and when)")
    if outcome in OUTCOMES_NEEDING_NOTE and not review.get("note"):
        ctx.report.error(where, f"`review.note` is required for a {outcome} item")


# Check evidence, status and review on one element.
def check_provenance(ctx: Context, where: str, item: dict) -> None:
    """Check `evidence`, `status` and `review`; only a person sets `review`."""
    report = ctx.report
    flag = report.error if ctx.strict else report.warn
    if not isinstance(item.get("evidence"), list) or not item.get("evidence"):
        flag(where, "missing `evidence` (list of source citations)")
    status = item.get("status")
    if status is None:
        flag(where, "missing `status` (observed, reported or inferred)")
    elif status not in STATUSES:
        report.error(where, f"`status` must be one of {sorted(STATUSES)}")
    report.review_counts["total"] += 1
    check_review(ctx, where, item)


# Check required sections, instance data and the abox reference.
def check_top_level(ctx: Context, doc: dict) -> None:
    """Check sections, reject embedded instance data and warn on a missing abox source."""
    for key in INSTANCE_KEYS:
        if key in doc:
            ctx.report.error(key, "instance data (ABox) must not live in the ontology; use `abox.source`")
    for key in REQUIRED_SECTIONS:
        if key not in doc:
            ctx.report.error(key, "required section is missing")
    if not as_dict(doc.get("abox")).get("source"):
        ctx.report.warn("abox", "no `abox.source`; say where instance data lives (or `unknown`)")


# Check the 5-10 competency questions and collect their ids.
def check_competency_questions(ctx: Context, doc: dict) -> None:
    """Check question fields, unique ids and the allowed count."""
    cqs = as_list(doc.get("competency_questions"))
    for i, raw in enumerate(cqs):
        cq = as_dict(raw)
        where = f"competency_questions[{i}]"
        for name in ("id", "question", "decision"):
            if not cq.get(name):
                ctx.report.error(where, f"missing `{name}`")
        if cq.get("id") in ctx.cq_ids:
            ctx.report.error(where, f"duplicate id '{cq.get('id')}'")
        ctx.cq_ids.add(cq.get("id"))
    if not MIN_COMPETENCY_QUESTIONS <= len(cqs) <= MAX_COMPETENCY_QUESTIONS:
        ctx.report.error(
            "competency_questions",
            f"need {MIN_COMPETENCY_QUESTIONS}-{MAX_COMPETENCY_QUESTIONS} questions, found {len(cqs)}")


# Check one entity's synonyms; a term may resolve to one entity only.
def check_synonyms(ctx: Context, where: str, ent: dict, terms: dict[str, str]) -> None:
    """Check synonym fields and report a term that resolves to two entities."""
    for raw in as_list(ent.get("synonyms")):
        syn = as_dict(raw)
        if not syn.get("term") or not syn.get("system"):
            ctx.report.error(where, "synonym needs `term` and `system`")
            continue
        key = str(syn["term"]).lower()
        if key in terms and terms[key] != ent.get("id"):
            ctx.report.error(where, f"term '{syn['term']}' also resolves to '{terms[key]}': ambiguous synonym")
        terms[key] = ent.get("id")


# Check each attribute of an entity.
def check_attributes(ctx: Context, where: str, ent: dict) -> None:
    """Check attribute fields, source of truth, traceability and provenance."""
    for j, raw in enumerate(as_list(ent.get("attributes"))):
        attr = as_dict(raw)
        awhere = f"{where}.attributes[{j}] ({attr.get('name')})"
        for name in ("name", "type", "source_of_truth"):
            if not attr.get(name):
                ctx.report.error(awhere, f"missing `{name}`")
        check_serves(ctx, awhere, attr)
        check_provenance(ctx, awhere, attr)


# Check an entity's lifecycle states and transitions.
def check_lifecycle(ctx: Context, where: str, ent: dict) -> None:
    """Check that `initial` and every transition use declared states."""
    lifecycle = as_dict(ent.get("lifecycle"))
    if not lifecycle:
        return
    states = set(as_list(lifecycle.get("states")))
    if lifecycle.get("initial") not in states:
        ctx.report.error(where, "lifecycle `initial` is not one of `states`")
    for raw in as_list(lifecycle.get("transitions")):
        step = as_dict(raw)
        if step.get("from") not in states or step.get("to") not in states:
            ctx.report.error(where, f"transition {step.get('from')}->{step.get('to')} uses an unknown state")


# Check every entity and register it for later cross-references.
def check_entities(ctx: Context, sem: dict) -> None:
    """Check entities, their synonyms, attributes and lifecycles."""
    terms: dict[str, str] = {}
    for i, raw in enumerate(as_list(sem.get("entities"))):
        ent = as_dict(raw)
        eid = ent.get("id")
        where = f"semantic.entities[{i}] ({eid})"
        if not eid:
            ctx.report.error(where, "missing `id`")
            continue
        if eid in ctx.entities:
            ctx.report.error(where, "duplicate entity id")
        ctx.entities[eid] = ent
        if not ent.get("definition"):
            ctx.report.error(where, "missing `definition`")
        check_serves(ctx, where, ent)
        check_provenance(ctx, where, ent)
        check_synonyms(ctx, where, ent, terms)
        check_attributes(ctx, where, ent)
        check_lifecycle(ctx, where, ent)


# Check typed, directed relationships between known entities.
def check_relationships(ctx: Context, sem: dict) -> None:
    """Check relationship ids, endpoints, traceability and provenance."""
    seen: set = set()
    for i, raw in enumerate(as_list(sem.get("relationships"))):
        rel = as_dict(raw)
        where = f"semantic.relationships[{i}] ({rel.get('id')})"
        if not rel.get("id"):
            ctx.report.error(where, "missing `id`")
        elif rel["id"] in seen:
            ctx.report.error(where, "duplicate relationship id")
        seen.add(rel.get("id"))
        for end in ("from", "to"):
            if rel.get(end) not in ctx.entities:
                ctx.report.error(where, f"`{end}` '{rel.get(end)}' is not a known entity")
        check_serves(ctx, where, rel)
        check_provenance(ctx, where, rel)


# Check codified metric definitions.
def check_metrics(ctx: Context, sem: dict) -> None:
    """Check metric fields, traceability and provenance."""
    for i, raw in enumerate(as_list(sem.get("metrics"))):
        metric = as_dict(raw)
        where = f"semantic.metrics[{i}] ({metric.get('id')})"
        for name in ("id", "definition", "owner"):
            if not metric.get(name):
                ctx.report.error(where, f"missing `{name}`")
        check_serves(ctx, where, metric)
        check_provenance(ctx, where, metric)


# Check open-world axioms (meaning only; they are never gates).
def check_axioms(ctx: Context, sem: dict) -> None:
    """Check axiom kinds and that subject and object are known entities."""
    for i, raw in enumerate(as_list(sem.get("axioms"))):
        axiom = as_dict(raw)
        where = f"semantic.axioms[{i}] ({axiom.get('id')})"
        if axiom.get("kind") not in AXIOM_KINDS:
            ctx.report.error(where, f"kind must be one of {sorted(AXIOM_KINDS)}")
        for end in ("subject", "object"):
            if axiom.get(end) not in ctx.entities:
                ctx.report.error(where, f"`{end}` '{axiom.get(end)}' is not a known entity")


# Check one closed-world guard or invariant.
def check_guard(ctx: Context, where: str, guard: dict) -> None:
    """Check kind, entity, path, check keys and message of one guard."""
    if guard.get("kind") not in GUARD_KINDS:
        ctx.report.error(where, "kind must be `guard` or `invariant`")
    ent = ctx.entities.get(guard.get("entity"))
    if ent is None:
        ctx.report.error(where, f"entity '{guard.get('entity')}' is not known")
    elif guard.get("path") not in {as_dict(a).get("name") for a in as_list(ent.get("attributes"))}:
        ctx.report.error(where, f"path '{guard.get('path')}' is not an attribute of {guard.get('entity')}")
    check = as_dict(guard.get("check"))
    if not check or not set(check) <= CHECK_KEYS:
        ctx.report.error(where, f"`check` needs at least one key and only {sorted(CHECK_KEYS)}")
    if not guard.get("message"):
        ctx.report.error(where, "missing `message` shown when the check fails")
    check_provenance(ctx, where, guard)


# Check all guards and invariants and register them by id.
def check_guards(ctx: Context, kin: dict) -> None:
    """Check each guard and remember it for action preconditions."""
    for i, raw in enumerate(as_list(kin.get("guards"))):
        guard = as_dict(raw)
        gid = guard.get("id")
        where = f"kinetic.guards[{i}] ({gid})"
        if not gid:
            ctx.report.error(where, "missing `id`")
            continue
        if gid in ctx.guards:
            ctx.report.error(where, "duplicate guard id")
        ctx.guards[gid] = guard
        check_guard(ctx, where, guard)


# An action must list closed-world guards that exist.
def check_action_preconditions(ctx: Context, where: str, act: dict) -> None:
    """Check that the action has at least one precondition and each one is a defined guard."""
    pre = as_list(act.get("preconditions"))
    if not pre:
        ctx.report.error(where, "state-changing action needs at least one closed-world precondition")
    for gid in pre:
        if gid not in ctx.guards:
            ctx.report.error(where, f"precondition '{gid}' is not a defined guard")


# The post-condition must be a permitted lifecycle transition.
def check_action_transition(ctx: Context, where: str, act: dict, ent: dict) -> None:
    """Check the action's `transition` against the entity lifecycle."""
    lifecycle = as_dict(ent.get("lifecycle"))
    allowed = {(as_dict(t).get("from"), as_dict(t).get("to")) for t in as_list(lifecycle.get("transitions"))}
    step = as_dict(act.get("transition"))
    if not step:
        ctx.report.error(where, "missing post-condition `transition` {from, to}")
    elif (step.get("from"), step.get("to")) not in allowed:
        ctx.report.error(
            where,
            f"transition {step.get('from')}->{step.get('to')} is not in the entity lifecycle "
            f"(states: {sorted(set(as_list(lifecycle.get('states'))))})")


# Risk and the human-in-the-loop approval gate.
def check_action_approval(ctx: Context, where: str, act: dict) -> None:
    """Check `risk`, `approval.required` and that high risk requires approval by a named role."""
    risk = act.get("risk")
    if risk not in RISKS:
        ctx.report.error(where, f"`risk` must be one of {sorted(RISKS)}")
    approval = as_dict(act.get("approval"))
    if "required" not in approval:
        ctx.report.error(where, "missing `approval.required` (true or false)")
    elif approval["required"] and not approval.get("approver_role"):
        ctx.report.error(where, "approval required but no `approver_role`")
    elif risk == RISK_HIGH and not approval["required"]:
        ctx.report.error(where, "high-risk action must require human approval")


# Check one state-changing action.
def check_action(ctx: Context, where: str, act: dict) -> None:
    """Check tool, entity, traceability, provenance, guards, transition and approval."""
    for name in ("id", "tool"):
        if not act.get(name):
            ctx.report.error(where, f"missing `{name}`")
    ent = ctx.entities.get(act.get("entity"))
    if ent is None:
        ctx.report.error(where, f"entity '{act.get('entity')}' is not known")
    check_serves(ctx, where, act)
    check_provenance(ctx, where, act)
    check_action_preconditions(ctx, where, act)
    if ent is not None:
        check_action_transition(ctx, where, act, ent)
    check_action_approval(ctx, where, act)


# Check every action in the kinetic layer.
def check_actions(ctx: Context, kin: dict) -> None:
    """Check each kinetic action."""
    for i, raw in enumerate(as_list(kin.get("actions"))):
        act = as_dict(raw)
        check_action(ctx, f"kinetic.actions[{i}] ({act.get('id')})", act)


# Warn about questions that nothing serves.
def check_coverage(ctx: Context) -> None:
    """Warn for each competency question that no element serves."""
    for cq in sorted(ctx.cq_ids - ctx.served - {None}):
        ctx.report.warn(f"competency_questions ({cq})", "no element serves this question: the model may be incomplete")


# Run every check on a parsed document.
def validate(doc: Any, strict: bool = False, require_review: bool = False) -> Report:
    """Return a Report for a parsed ontology document."""
    report = Report()
    if not isinstance(doc, dict):
        report.error("file", "top level must be a mapping")
        return report
    ctx = Context(report=report, strict=strict, require_review=require_review)
    sem, kin = as_dict(doc.get("semantic")), as_dict(doc.get("kinetic"))
    check_top_level(ctx, doc)
    check_competency_questions(ctx, doc)
    check_entities(ctx, sem)
    check_relationships(ctx, sem)
    check_metrics(ctx, sem)
    check_axioms(ctx, sem)
    check_guards(ctx, kin)
    check_actions(ctx, kin)
    check_coverage(ctx)
    return report


# Build the command line parser.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    parser = argparse.ArgumentParser(description="Validate an ontology YAML file.")
    parser.add_argument("path", help="ontology YAML file")
    parser.add_argument("--json", action="store_true", help="print a JSON report")
    parser.add_argument("--strict-provenance", action="store_true",
                        help="missing `evidence` or `status` is an error, not a warning")
    parser.add_argument("--require-review", action="store_true",
                        help="every element must have a human `review` outcome (gate before promoting)")
    return parser


# Print the human-readable report.
def render_text(report: Report) -> None:
    """Print findings and the review summary."""
    for item in report.errors:
        print(f"ERROR   {item['where']}: {item['message']}")
    for item in report.warnings:
        print(f"WARNING {item['where']}: {item['message']}")
    counts = report.review_counts
    print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    print(f"review: {counts['unreviewed']} of {counts['total']} elements unreviewed; "
          f"{counts['validated']} validated, {counts['corrected']} corrected, {counts['rejected']} rejected")


# Print the machine-readable report.
def render_json(report: Report) -> None:
    """Print the report as JSON."""
    print(json.dumps({"ok": not report.errors, "review": report.review_counts,
                      "errors": report.errors, "warnings": report.warnings}, indent=2))


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Read the file, validate it, print the report and return the exit code."""
    args = build_parser().parse_args(argv)
    if yaml is None:
        print("PyYAML is required: pip install pyyaml", file=sys.stderr)
        return EXIT_UNREADABLE
    try:
        doc = yaml.safe_load(Path(args.path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"cannot read {args.path}: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    report = validate(doc, strict=args.strict_provenance, require_review=args.require_review)
    (render_json if args.json else render_text)(report)
    return EXIT_ERRORS if report.errors else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
