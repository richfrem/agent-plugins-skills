"""Tests for assign_kinds.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from assign_kinds import assign, load_rules, propose


# Ids map to kinds by type and name.
def test_propose_by_name() -> None:
    assert propose("capability:HowToProcessRefundProcedure") == "workflow"
    assert propose("capability:HowToProcessRefundProcedureStep3") == "step"
    assert propose("capability:DataEntryTopic25Initiating") == "manual_topic"
    assert propose("resource:SHOP") == "application"
    assert propose("resource:IdentityGateway") == "platform"
    assert propose("resource:BillingInterface") == "interface"
    assert propose("policy:RefundProcedureRule2") == "rule"
    assert propose("policy:ConsumerProtectionAct") == "legal"
    assert propose("entity:OrderReferral") is None


# A locked entry keeps its kind and is not overwritten.
def test_locked_kind_is_kept() -> None:
    claims = [{"subject": "resource:Oracle", "object": "resource:SHOP"}]
    doc, counts = assign(claims, {"kinds": {"resource:Oracle": "application"}, "locked": ["resource:Oracle"]})
    assert doc["kinds"]["resource:Oracle"] == "application" and doc["kinds"]["resource:SHOP"] == "application"
    assert counts["application"] == 2


# With the opt-in it-systems preset, products are platforms; ORDS must not match "Records".
def test_it_preset_technology_and_interface_names() -> None:
    rules = load_rules({"preset": "it-systems"})
    assert propose("resource:ORDS", rules) == "platform"
    assert propose("resource:JBoss", rules) == "platform"
    assert propose("resource:SystinetWebServices", rules) == "platform"
    assert propose("resource:ObjectRepository", rules) == "platform"
    assert propose("resource:SHOPWS", rules) == "interface"
    assert propose("resource:WMSORDSRestModule", rules) == "interface"
    assert propose("resource:OrderRecordsViewer", rules) == "application"
    assert propose("resource:JBoss") == "application"  # no vendor names in the baseline


# Area rules let a non-IT domain set kinds without locking ids one by one.
def test_area_rules_run_first() -> None:
    rules = load_rules({"rules": [{"type": "policy", "kind": "legal", "pattern": "Charter$"},
                                  {"type": "resource", "kind": "platform", "pattern": "Ward$"}]})
    assert propose("policy:PatientCharter", rules) == "legal"
    assert propose("resource:IntensiveCareWard", rules) == "platform"
    assert propose("policy:PatientCharter") == "rule"


# An unknown preset is a clear error, not a silent fallback.
def test_unknown_preset_raises() -> None:
    import pytest
    with pytest.raises(ValueError, match="unknown kind preset"):
        load_rules({"preset": "nope"})
