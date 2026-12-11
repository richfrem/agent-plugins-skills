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


# Technologies, web services and REST modules are not "application"; ORDS must not match "Records".
def test_technology_and_interface_names() -> None:
    assert propose("resource:ORDS") == "platform"
    assert propose("resource:JBoss") == "platform"
    assert propose("resource:SystinetWebServices") == "platform"
    assert propose("resource:ObjectRepository") == "platform"
    assert propose("resource:CEISWS") == "interface"
    assert propose("resource:CRRPSERVICE") == "interface"
    assert propose("resource:CCDORDSRestModule") == "interface"
    assert propose("resource:CourtRecordsViewer") == "application"
