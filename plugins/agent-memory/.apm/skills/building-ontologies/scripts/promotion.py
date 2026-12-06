"""
Purpose:
    Evaluate promotion eligibility across validated ontology elements using
    transitive dependency closure. Isolated rejected items are omitted; any
    retained item depending on an excluded, blocked, or unreviewed item blocks
    promotion.

Key Input Dependencies:
    - constants.py in this folder (outcomes, promotion statuses, placeholder rules).

Usage:
    from promotion import ElementRecord, evaluate_promotion, has_placeholder_evidence
    summary = evaluate_promotion(elements, report)

Index:
    ElementRecord                      dependency and provenance metadata for one item
    is_placeholder_evidence            detect placeholder citation strings
    has_placeholder_evidence           check whether an evidence list has placeholders
    _classify_initial                  assign base status before transitive closure
    _check_retained_evidence           verify non-placeholder evidence on retained items
    _propagate_blocks                  propagate dependency blocks to a fixed point
    evaluate_promotion                 compute promotion summary and record errors
"""

import re
from dataclasses import dataclass, field
from typing import Any

from constants import (
    CODE_PLACEHOLDER_EVIDENCE,
    CODE_PROMOTION_BLOCKED_DEPENDENCY,
    CODE_PROMOTION_MISSING_EVIDENCE,
    CODE_PROMOTION_UNREVIEWED,
    OUTCOME_REJECTED,
    PLACEHOLDER_EVIDENCE_PATTERNS,
    PROMOTION_BLOCKED,
    PROMOTION_ELIGIBLE,
    PROMOTION_EXCLUDED,
    PROMOTION_UNREVIEWED,
    RETAINED_OUTCOMES,
)

_PLACEHOLDER_REGEXES = tuple(
    re.compile(pat, re.IGNORECASE) for pat in PLACEHOLDER_EVIDENCE_PATTERNS
)


# Metadata tracked for each reviewable ontology element during promotion checks.
@dataclass
class ElementRecord:
    """Represents one reviewable ontology element and its dependencies."""

    scoped_id: str
    where: str
    review_outcome: str | None
    evidence: list[Any] = field(default_factory=list)
    deps: list[str] = field(default_factory=list)


# Check whether a single evidence entry is a placeholder citation.
def is_placeholder_evidence(entry: Any) -> bool:
    """Return True if `entry` is non-string, blank, or matches a placeholder."""
    if not isinstance(entry, str) or not entry.strip():
        return True
    text = entry.strip()
    return any(regex.search(text) for regex in _PLACEHOLDER_REGEXES)


# Check whether any citation in an evidence list is a placeholder.
def has_placeholder_evidence(evidence: list[Any]) -> bool:
    """Return True if `evidence` is non-empty and contains a placeholder entry."""
    return any(is_placeholder_evidence(item) for item in evidence)


# Assign each element's initial promotion status before dependency propagation.
def _classify_initial(
    elements: dict[str, ElementRecord],
    report: Any,
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Classify elements into excluded, unreviewed, blocked, or eligible."""
    status: dict[str, str] = {}
    reasons: dict[str, list[str]] = {}
    for sid, rec in elements.items():
        if rec.review_outcome == OUTCOME_REJECTED:
            status[sid] = PROMOTION_EXCLUDED
            continue
        if rec.review_outcome not in RETAINED_OUTCOMES:
            status[sid] = PROMOTION_UNREVIEWED
            report.error(
                rec.where,
                f"cannot promote '{sid}': no human `review` outcome recorded",
                code=CODE_PROMOTION_UNREVIEWED,
            )
            continue
        item_reasons = _check_retained_evidence(rec, report)
        if item_reasons:
            status[sid] = PROMOTION_BLOCKED
            reasons[sid] = item_reasons
        else:
            status[sid] = PROMOTION_ELIGIBLE
    return status, reasons


# Check evidence readiness for a retained (validated or corrected) element.
def _check_retained_evidence(rec: ElementRecord, report: Any) -> list[str]:
    """Validate non-empty, non-placeholder evidence on a retained element."""
    if not rec.evidence:
        report.error(
            rec.where,
            f"cannot promote '{rec.scoped_id}': missing `evidence`",
            code=CODE_PROMOTION_MISSING_EVIDENCE,
        )
        return ["missing evidence"]
    if has_placeholder_evidence(rec.evidence):
        report.error(
            rec.where,
            f"cannot promote '{rec.scoped_id}': `evidence` contains placeholder citation",
            code=CODE_PLACEHOLDER_EVIDENCE,
        )
        return ["placeholder evidence"]
    return []


# Propagate ineligible dependency blocks transitively until convergence.
def _propagate_blocks(
    elements: dict[str, ElementRecord],
    status: dict[str, str],
    reasons: dict[str, list[str]],
) -> None:
    """Mark retained elements blocked if any dependency is not eligible."""
    changed = True
    while changed:
        changed = False
        for sid, rec in elements.items():
            if status[sid] in (PROMOTION_EXCLUDED, PROMOTION_UNREVIEWED):
                continue
            for dep in rec.deps:
                dep_state = status.get(dep)
                if dep_state is None or dep_state == PROMOTION_ELIGIBLE:
                    continue
                msg = f"depends on {dep_state} {dep}"
                if msg not in reasons.setdefault(sid, []):
                    reasons[sid].append(msg)
                    changed = True
                if status[sid] != PROMOTION_BLOCKED:
                    status[sid] = PROMOTION_BLOCKED
                    changed = True


# Compute promotion eligibility summary and append blocking diagnostics.
def evaluate_promotion(
    elements: dict[str, ElementRecord],
    report: Any,
) -> dict[str, Any]:
    """Evaluate promotion eligibility and record dependency-blocking errors."""
    status, reasons = _classify_initial(elements, report)
    _propagate_blocks(elements, status, reasons)
    for sid in sorted(reasons):
        rec = elements[sid]
        for reason in reasons[sid]:
            if reason.startswith("depends on "):
                report.error(
                    rec.where,
                    f"cannot promote '{sid}': {reason}",
                    code=CODE_PROMOTION_BLOCKED_DEPENDENCY,
                )
    eligible = sorted(s for s, st in status.items() if st == PROMOTION_ELIGIBLE)
    excluded = sorted(s for s, st in status.items() if st == PROMOTION_EXCLUDED)
    blocked = [
        {"id": sid, "reasons": reasons[sid]}
        for sid in sorted(reasons)
        if status[sid] == PROMOTION_BLOCKED
    ]
    return {
        "ready": not report.errors,
        "eligible_ids": eligible,
        "excluded_ids": excluded,
        "blocked": blocked,
    }
