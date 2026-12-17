"""Tests for suggest_titles.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suggest_titles import build_titles, title_from_description, title_from_id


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
