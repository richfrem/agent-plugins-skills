"""Tests for assign_kinds.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from assign_kinds import assign, propose


# Ids map to kinds by type and name.
def test_propose_by_name() -> None:
    assert propose("capability:HowToProcessPORProcedure") == "workflow"
    assert propose("capability:HowToProcessPORProcedureStep3") == "step"
    assert propose("capability:SupremeCourtDataEntryTopic25Initiating") == "manual_topic"
    assert propose("resource:CEIS") == "application"
    assert propose("resource:BCeID") == "platform"
    assert propose("resource:CCOFCASInterface") == "interface"
    assert propose("policy:CentralDivorceProcedureRule2") == "rule"
    assert propose("policy:DivorceAct") == "legal"
    assert propose("entity:EOrderReferral") is None


# A locked entry keeps its kind and is not overwritten.
def test_locked_kind_is_kept() -> None:
    claims = [{"subject": "resource:Oracle", "object": "resource:CEIS"}]
    doc, counts = assign(claims, {"kinds": {"resource:Oracle": "application"}, "locked": ["resource:Oracle"]})
    assert doc["kinds"]["resource:Oracle"] == "application" and doc["kinds"]["resource:CEIS"] == "application"
    assert counts["application"] == 2
