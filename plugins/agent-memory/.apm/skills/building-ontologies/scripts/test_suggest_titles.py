"""Tests for suggest_titles.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suggest_titles import build_titles, title_from_description, title_from_id


# The real topic name beats the squashed id, and rule-like topics are flagged for retyping.
def test_titles_and_rule_detection() -> None:
    kinds = {"capability:CCDOperationsTopic63DoNotUseGoogleChromeAsBrowserInCourtroom": "manual_topic",
             "capability:CCDOperationsTopic09BasicCcdWorkflow": "manual_topic",
             "capability:DailyCourtListProcedureStep6": "step"}
    desc = {"capability:CCDOperationsTopic63DoNotUseGoogleChromeAsBrowserInCourtroom":
            "Procedure described in the Do Not Use Google Chrome as Browser in Courtroom! topic.",
            "capability:CCDOperationsTopic09BasicCcdWorkflow": "Procedure described in the BASIC CCD WORKFLOW topic."}
    titles, retype = build_titles(kinds, desc)
    assert titles["capability:CCDOperationsTopic63DoNotUseGoogleChromeAsBrowserInCourtroom"] == "Do Not Use Google Chrome as Browser in Courtroom"
    assert titles["capability:CCDOperationsTopic09BasicCcdWorkflow"] == "Basic CCD Workflow"
    assert list(retype) == ["capability:CCDOperationsTopic63DoNotUseGoogleChromeAsBrowserInCourtroom"]
    assert title_from_id("capability:C78FrenchDivorceProceedingsProcedureStep3") == "C78 French Divorce Proceedings \u2013 step 3"
    assert title_from_description("Nothing useful here") is None
