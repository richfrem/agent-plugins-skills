"""Tests for audit_graph.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_graph import question_coverage, group_mentions, satellite_evidence, source_group, system_island_links, weak_systems


# A detached system's evidence names the connected systems it belongs with, and procedure results are flagged.
def test_satellite_evidence_reads_sources() -> None:
    types = {"resource:CEIS": "resource", "resource:IKey": "resource", "resource:DailyListProcedureResult2": "resource"}
    labels = {"resource:CEIS": {"aliases": []}}
    claims = [
        {"subject": "capability:Sign", "object": "resource:IKey",
         "evidence_refs": [{"source_id": "S1", "excerpt": "Plug the iKey into your PC before signing in CEIS"}]},
        {"subject": "capability:List", "object": "resource:DailyListProcedureResult2", "evidence_refs": []},
    ]
    islands = [["capability:Sign", "resource:IKey"], ["capability:List", "resource:DailyListProcedureResult2"]]
    types.update({"capability:Sign": "capability", "capability:List": "capability"})
    found = {r["system"]: r for r in satellite_evidence(claims, islands, types, labels, ["resource:CEIS"])}
    assert found["resource:IKey"]["mentioned_systems"] == ["resource:CEIS (1)"]
    assert found["resource:DailyListProcedureResult2"]["procedure_result"] is True


# An island that holds a system is still cut off; its name points at the parent system.
def test_system_island_links_use_name_and_alias_prefix() -> None:
    types = {"resource:CSO": "resource", "resource:CSOFilingAssistant": "resource",
             "resource:AmazonWebServices": "resource", "resource:Other": "resource"}
    labels = {"resource:CSOFilingAssistant": {"aliases": []}, "resource:AmazonWebServices": {"aliases": []},
              "resource:Other": {"aliases": ["CSO-FA: Other"]}}
    islands = [["resource:CSOFilingAssistant", "resource:AmazonWebServices"], ["resource:Other"]]
    found = {r["system"]: r["likely_parents"] for r in system_island_links(islands, types, labels, ["resource:CSO"])}
    assert found == {"resource:CSOFilingAssistant": ["resource:CSO"], "resource:Other": ["resource:CSO"]}


# A manual's candidate anchors come from what its evidence says, not its file name.
def test_group_mentions_reads_excerpts() -> None:
    sources = [{"id": "S1", "locator": "inputs/manuals/HowToSign/out"}]
    claims = [{"subject": "capability:SignForm", "object": "resource:IKey",
               "evidence_refs": [{"source_id": "S1", "excerpt": "Open the form in CEIS and sign"}]}]
    text = group_mentions(claims, sources)["howtosign"]
    assert "ceis" in text and "ikey" in text


# Thin systems: a lone link, a screen with no parent, a description that repeats the name.
def test_weak_systems_flags_thin_nodes() -> None:
    types = {n: "resource" for n in ("resource:CEIS", "resource:WebCATS", "resource:InboxScreen", "resource:CSO")}
    claims = [
        {"subject": "resource:WebCATS", "relationship": "supplies_input", "object": "resource:CSO"},
        {"subject": "resource:InboxScreen", "relationship": "enables", "object": "resource:CEIS"},
        {"subject": "resource:CEIS", "relationship": "supplies_input", "object": "resource:CSO"},
    ]
    labels = {"resource:WebCATS": {"description": "WebCATS (Court of Appeal case management) (WebCATS)", "aliases": ["WebCATS (Court of Appeal case management)"]},
              "resource:CSO": {"description": "Provincial court services portal for the public and lawyers", "aliases": []}}
    out = weak_systems(claims, types, labels)
    assert out["ui_without_parent"] == ["resource:InboxScreen"]
    assert out["name_only_description"] == ["resource:WebCATS"]
    assert ["resource:WebCATS", "resource:CSO"] in out["single_link"]
    claims.append({"subject": "resource:InboxScreen", "relationship": "part_of", "object": "resource:CEIS"})
    assert weak_systems(claims, types, labels)["ui_without_parent"] == []

def test_source_group_shapes() -> None:
    assert source_group("inputs/manuals/CCD-UserGuide/out") == "ccd-userguide"
    assert source_group("CEIS/inputs/manuals/JASPER-training-document") == "jasper-training-document"
    assert source_group("ceis-manual.pdf") == "ceis-manual"
    assert source_group("app-capability-inventories/data/app-inventory.json#ceis") == "ceis"
    assert source_group("") == "unknown"


# Claims are counted per competency question; an unserved question simply does not appear.
def test_question_coverage_counts_claims() -> None:
    claims = [{"cq_ids": ["CQ1", "CQ2"]}, {"cq_ids": ["CQ2"]}, {"cq_ids": []}, {}]
    assert question_coverage(claims) == {"CQ1": 1, "CQ2": 2}
