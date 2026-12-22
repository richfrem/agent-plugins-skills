"""Tests for audit_graph.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_graph import question_coverage, group_mentions, satellite_evidence, source_group, system_island_links, weak_systems


# A detached system's evidence names the connected systems it belongs with, and procedure results are flagged.
def test_satellite_evidence_reads_sources() -> None:
    types = {"resource:SHOP": "resource", "resource:IKey": "resource", "resource:DailyListProcedureResult2": "resource"}
    labels = {"resource:SHOP": {"aliases": []}}
    claims = [
        {"subject": "capability:Sign", "object": "resource:IKey",
         "evidence_refs": [{"source_id": "S1", "excerpt": "Plug the iKey into your PC before signing in SHOP"}]},
        {"subject": "capability:List", "object": "resource:DailyListProcedureResult2", "evidence_refs": []},
    ]
    islands = [["capability:Sign", "resource:IKey"], ["capability:List", "resource:DailyListProcedureResult2"]]
    types.update({"capability:Sign": "capability", "capability:List": "capability"})
    found = {r["system"]: r for r in satellite_evidence(claims, islands, types, labels, ["resource:SHOP"])}
    assert found["resource:IKey"]["mentioned_systems"] == ["resource:SHOP (1)"]
    assert found["resource:DailyListProcedureResult2"]["procedure_result"] is True


# An island that holds a system is still cut off; its name points at the parent system.
def test_system_island_links_use_name_and_alias_prefix() -> None:
    types = {"resource:OSP": "resource", "resource:OSPFilingAssistant": "resource",
             "resource:AmazonWebServices": "resource", "resource:Other": "resource"}
    labels = {"resource:OSPFilingAssistant": {"aliases": []}, "resource:AmazonWebServices": {"aliases": []},
              "resource:Other": {"aliases": ["OSP-FA: Other"]}}
    islands = [["resource:OSPFilingAssistant", "resource:AmazonWebServices"], ["resource:Other"]]
    found = {r["system"]: r["likely_parents"] for r in system_island_links(islands, types, labels, ["resource:OSP"])}
    assert found == {"resource:OSPFilingAssistant": ["resource:OSP"], "resource:Other": ["resource:OSP"]}


# A manual's candidate anchors come from what its evidence says, not its file name.
def test_group_mentions_reads_excerpts() -> None:
    sources = [{"id": "S1", "locator": "inputs/manuals/HowToSign/out"}]
    claims = [{"subject": "capability:SignForm", "object": "resource:IKey",
               "evidence_refs": [{"source_id": "S1", "excerpt": "Open the form in SHOP and sign"}]}]
    text = group_mentions(claims, sources)["howtosign"]
    assert "shop" in text and "ikey" in text


# Thin systems: a lone link, a screen with no parent, a description that repeats the name.
def test_weak_systems_flags_thin_nodes() -> None:
    types = {n: "resource" for n in ("resource:SHOP", "resource:WebRMA", "resource:InboxScreen", "resource:OSP")}
    claims = [
        {"subject": "resource:WebRMA", "relationship": "supplies_input", "object": "resource:OSP"},
        {"subject": "resource:InboxScreen", "relationship": "enables", "object": "resource:SHOP"},
        {"subject": "resource:SHOP", "relationship": "supplies_input", "object": "resource:OSP"},
    ]
    labels = {"resource:WebRMA": {"description": "WebRMA (returns case management) (WebRMA)", "aliases": ["WebRMA (returns case management)"]},
              "resource:OSP": {"description": "Self-service portal for customers and staff", "aliases": []}}
    out = weak_systems(claims, types, labels)
    assert out["ui_without_parent"] == ["resource:InboxScreen"]
    assert out["name_only_description"] == ["resource:WebRMA"]
    assert ["resource:WebRMA", "resource:OSP"] in out["single_link"]
    claims.append({"subject": "resource:InboxScreen", "relationship": "part_of", "object": "resource:SHOP"})
    assert weak_systems(claims, types, labels)["ui_without_parent"] == []

def test_source_group_shapes() -> None:
    assert source_group("inputs/manuals/WMS-UserGuide/out") == "wms-userguide"
    assert source_group("SHOP/inputs/manuals/PICKER-training-document") == "picker-training-document"
    assert source_group("shop-manual.pdf") == "shop-manual"
    assert source_group("app-capability-inventories/data/app-inventory.json#shop") == "shop"
    assert source_group("") == "unknown"


# Claims are counted per competency question; an unserved question simply does not appear.
def test_question_coverage_counts_claims() -> None:
    claims = [{"cq_ids": ["CQ1", "CQ2"]}, {"cq_ids": ["CQ2"]}, {"cq_ids": []}, {}]
    assert question_coverage(claims) == {"CQ1": 1, "CQ2": 2}


def test_paths_come_from_the_manifest_or_the_standard_layout(tmp_path) -> None:
    from audit_graph import load_area
    from workspace import area_file

    manifest = tmp_path / "ontology-area.yaml"
    manifest.write_text("id: demo\n")
    assert load_area(manifest)["graph"] == (tmp_path / "report" / "ontology.graph.json").resolve()
    assert area_file(tmp_path, "aliases") == tmp_path / "aliases.json"
    manifest.write_text("id: demo\npaths: {graph: elsewhere/g.json, aliases: names/aliases.json}\n")
    assert load_area(manifest)["graph"] == (tmp_path / "elsewhere" / "g.json").resolve()
    assert area_file(tmp_path, "aliases") == tmp_path / "names" / "aliases.json"


def test_records_go_in_history_unless_an_older_one_exists(tmp_path) -> None:
    from workspace import history_file

    assert history_file(tmp_path, "retype-ledger.json") == tmp_path / "history" / "retype-ledger.json"
    (tmp_path / "retype-ledger.json").write_text("[]")
    assert history_file(tmp_path, "retype-ledger.json") == tmp_path / "retype-ledger.json"
