"""Tests for relabel_claims.py and purge_nodes.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_relationships import off_contract, smell
from purge_nodes import find_drops, main as purge_main
from relabel_claims import relabel


def _c(s: str, r: str, o: str) -> dict:
    return {"subject": s, "relationship": r, "object": o}


# Steps become part_of their procedure; rules constrain; topic claims follow the type of the topic.
def test_relabel_steps_rules_topics() -> None:
    claims = [
        _c("capability:XProcedure", "requires", "capability:XProcedureStep1"),
        _c("capability:Other", "requires", "capability:RealPrerequisite"),
        _c("policy:XProcedureRule2", "applies_to", "capability:XProcedure"),
        _c("policy:SomeTopic5Advice", "applies_to", "resource:WMS"),
        _c("capability:SomeTopic6", "applies_to", "resource:WMS"),
        _c("capability:SomeTopic7", "applies_to", "organization:Warehouse"),
    ]
    n = relabel(claims)
    assert n == {"steps": 1, "rules": 1, "topics": 2, "duplicates": 0}
    assert claims[0] == _c("capability:XProcedureStep1", "part_of", "capability:XProcedure")
    assert claims[1]["relationship"] == "requires"
    assert claims[2]["relationship"] == "constrains"
    assert claims[3]["relationship"] == "constrains"
    assert claims[4] == {**_c("capability:SomeTopic6", "documents", "resource:WMS"), "confidence": "INFERRED"}
    assert claims[5]["relationship"] == "applies_to"


# A confidence someone already recorded is not downgraded by the relabel.
def test_relabel_topic_keeps_recorded_confidence() -> None:
    claims = [{**_c("capability:SomeTopic6", "applies_to", "resource:WMS"), "confidence": "EXTRACTED"}]
    relabel(claims)
    assert claims[0]["relationship"] == "documents" and claims[0]["confidence"] == "EXTRACTED"


# The repaired claims must not trip the audit that asked for the repair.
def test_relabelled_topics_pass_the_audit() -> None:
    claims = [_c("capability:SomeTopic6", "applies_to", "resource:WMS"), _c("policy:SomeTopic5", "applies_to", "resource:WMS")]
    assert all(smell(c) for c in claims)
    relabel(claims)
    assert not any(smell(c) or off_contract(c) for c in claims)


# Only scope-only nodes are dropped; human corrections and nodes with content stay.
def test_find_drops_keeps_content_and_corrections() -> None:
    claims = [
        _c("capability:T1Topic1", "applies_to", "organization:Warehouse"),
        _c("capability:T1Topic2", "applies_to", "organization:Warehouse"),
        _c("capability:T1Topic2", "applies_to", "resource:SHOP"),
        _c("capability:T1Topic3", "applies_to", "organization:Warehouse"),
    ]
    cand, drop, gone = find_drops(claims, "capability:T1Topic3")
    assert cand == {"capability:T1Topic1", "capability:T1Topic2", "capability:T1Topic3"}
    assert drop == {"capability:T1Topic1"} and len(gone) == 1


# --apply rewrites the area files and writes a ledger that holds the removed claims.
def test_purge_apply_writes_ledger(tmp_path: Path) -> None:
    claim = _c("capability:T1Topic1", "applies_to", "organization:Warehouse")
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": [claim, _c("resource:A", "depends_on", "resource:B")]}))
    (tmp_path / "corrections.json").write_text("{}")
    (tmp_path / "titles.json").write_text(json.dumps({"capability:T1Topic1": "x", "resource:A": "A"}))
    (tmp_path / "concept_descriptions.json").write_text(json.dumps({"capability:T1Topic1": "x"}))
    (tmp_path / "node-kinds.json").write_text(json.dumps({"kinds": {"capability:T1Topic1": "manual_topic"}, "locked": []}))
    assert purge_main(["--area-dir", str(tmp_path), "--apply"]) == 0
    assert len(json.loads((tmp_path / "assertions.json").read_text())["assertions"]) == 1
    assert json.loads((tmp_path / "titles.json").read_text()) == {"resource:A": "A"}
    ledger = json.loads((tmp_path / "history" / "purge-ledger.json").read_text())
    assert ledger[0]["nodes"] == ["capability:T1Topic1"] and ledger[0]["claims"] == [claim]
