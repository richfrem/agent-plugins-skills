"""Tests for audit_relationships.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_relationships import audit, off_contract, smell


def claim(subject: str, label: str, obj: str, **extra: object) -> dict[str, object]:
    return {"id": f"{subject}>{label}>{obj}", "subject": subject, "relationship": label, "object": obj, **extra}


# A step linked to its own procedure with `requires` is decomposition, not a prerequisite.
def test_step_as_requires_is_a_smell_but_a_real_prerequisite_is_not() -> None:
    assert smell(claim("capability:FileProcedure", "requires", "capability:FileProcedureStep3"))[0] == "step_as_requires"
    assert smell(claim("capability:FileProcedure", "requires", "capability:LoginProcedure")) is None


# A procedure rule limits its procedure; a manual topic only names the system it is about.
def test_rule_and_topic_smells() -> None:
    assert smell(claim("policy:FileProcedureRule2", "applies_to", "capability:FileProcedure"))[0] == "rule_as_applies_to"
    assert smell(claim("capability:WMSOperationsTopic4X", "applies_to", "resource:WMS"))[0] == "topic_scope_as_applies_to"
    assert smell(claim("role:Approver", "applies_to", "domain:CustomerReturns")) is None


# part_of joins like with like; a policy constrains, so a capability cannot.
def test_off_contract_pairs() -> None:
    assert not off_contract(claim("capability:A", "part_of", "capability:B"))
    assert not off_contract(claim("role:Clerk", "part_of", "organization:Registry"))
    assert off_contract(claim("capability:A", "part_of", "resource:B"))
    assert off_contract(claim("capability:A", "constrains", "capability:B"))
    assert off_contract(claim("capability:A", "requires", "organization:Warehouse"))
    assert not off_contract(claim("capability:A", "applies_to", "organization:Warehouse"))


# A label used over many type pairs is reported as a catch-all; the report counts edge sentences and weak evidence.
def test_audit_report() -> None:
    types = ["capability", "resource", "organization", "role", "domain", "entity", "policy", "initiative"]
    claims = [claim(f"{t}:A", "applies_to", f"{u}:B", confidence="INFERRED") for t in types[:4] for u in types[4:6]]
    claims += [claim(f"{t}:C", "applies_to", f"{t}:D", description="scope") for t in types[2:]]
    claims += [claim("capability:X", "requires", "capability:Y"), claim("capability:Y", "requires", "capability:X")]
    report = audit(claims)
    assert [r["label"] for r in report["overloaded_labels"]] == ["applies_to"]
    assert report["with_edge_sentence"] == len(types) - 2
    assert report["weak_evidence"]["applies_to"] == {"claims": 14, "unmarked": 6, "not_extracted": 8, "share": 1.0}
    assert report["weak_evidence"]["requires"] == {"claims": 2, "unmarked": 2, "not_extracted": 0, "share": 0.0}
    assert report["reciprocal"] == [["capability:X", "capability:Y", "requires"]]
    assert audit(claims, overload=99)["overloaded_labels"] == []
