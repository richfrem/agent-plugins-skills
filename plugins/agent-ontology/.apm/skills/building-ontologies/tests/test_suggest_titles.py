"""Tests for suggest_titles.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suggest_titles import build_titles, main, title_from_description, title_from_id


# The real topic name beats the squashed id, and rule-like topics are flagged for retyping.
def test_titles_and_rule_detection() -> None:
    kinds = {"capability:WMSOperationsTopic63DoNotUseGoogleChromeAsBrowserInWarehouse": "manual_topic",
             "capability:WMSOperationsTopic09BasicWmsWorkflow": "manual_topic",
             "capability:DailyCourtListProcedureStep6": "step"}
    desc = {"capability:WMSOperationsTopic63DoNotUseGoogleChromeAsBrowserInWarehouse":
            "Procedure described in the Do Not Use Google Chrome as Browser in Warehouse! topic.",
            "capability:WMSOperationsTopic09BasicWmsWorkflow": "Procedure described in the BASIC WMS WORKFLOW topic."}
    titles, retype = build_titles(kinds, desc)
    assert titles["capability:WMSOperationsTopic63DoNotUseGoogleChromeAsBrowserInWarehouse"] == "Do Not Use Google Chrome as Browser in Warehouse"
    assert titles["capability:WMSOperationsTopic09BasicWmsWorkflow"] == "Basic WMS Workflow"
    assert list(retype) == ["capability:WMSOperationsTopic63DoNotUseGoogleChromeAsBrowserInWarehouse"]
    assert title_from_id("capability:C78FrenchDivorceProceedingsProcedureStep3") == "C78 French Divorce Proceedings \u2013 step 3"
    assert title_from_description("Nothing useful here") is None


# Domain, role and system names come from a person or another script, so a re-run must not erase them.
def test_labels_it_does_not_generate_are_kept(tmp_path: Path) -> None:
    (tmp_path / "node-kinds.json").write_text(json.dumps({"kinds": {"capability:PackOrderProcedure": "workflow", "resource:OMS": "application"}}))
    (tmp_path / "titles.json").write_text(json.dumps({"domain:Billing": "Billing and payment", "resource:OMS": "Order system",
                                                      "capability:PackOrderProcedure": "old"}))
    assert main(["--area-dir", str(tmp_path)]) == 0  # concept_descriptions.json does not exist yet
    assert json.loads((tmp_path / "titles.json").read_text()) == {
        "domain:Billing": "Billing and payment", "resource:OMS": "Order system", "capability:PackOrderProcedure": "Pack Order"}


# Splitting on capitals must not take well-known names apart.
def test_known_names_stay_whole() -> None:
    for name, title in {"DenyVNetCreation": "Deny VNet Creation", "SharedVNets": "Shared VNets", "NoHardcodedIDs": "No Hardcoded IDs",
                        "PostgreSQLBackup": "PostgreSQL Backup", "RetryOn503": "Retry On 503", "IaCValidation": "IaC Validation",
                        "ProtectedBCompliance": "Protected B Compliance", "UseSha256": "Use Sha256"}.items():
        assert title_from_id(f"policy:{name}") == title
