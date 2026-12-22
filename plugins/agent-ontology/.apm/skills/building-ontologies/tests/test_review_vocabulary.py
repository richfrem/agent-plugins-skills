"""Purpose: Test read-only vocabulary reconciliation across a synthetic area.
Key Input Dependencies: pytest, review_vocabulary.
Usage: python -m pytest scripts/test_review_vocabulary.py
Index: test_inventory, test_synonyms, test_direction, test_manifest, test_proposal_conflict.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_vocabulary import review, read_area

NODES = [{"id": "entity:Order", "type": "entity", "display_label": "Purchase order"},
         {"id": "entity:Return", "type": "entity", "label": "RETURN_01", "aliases": ["Purchase_Order"]},
         {"id": "resource:Portal", "type": "resource", "weak_aliases": ["Purchase order"]}]


# Strong matches identify candidates only.
def test_inventory() -> None:
    """Keep weak hints, pending names and ambiguous exact aliases separate."""
    proposal = {"canonical_id": "entity:Order", "predicate": "exact", "literal_form": "Sale", "source": "manual:2"}
    report = review(NODES, [], {}, [proposal])
    assert report["collisions"]["purchaseorder"] == ["entity:Order", "entity:Return"]
    assert report["nouns"]["entity"]["entity:Order"]["proposals"] == [proposal]
    assert "entity:Return" in report["technical_labels"]
    assert report["nouns"]["resource"]["resource:Portal"]["weak_aliases"] == ["Purchase order"]
    assert "aliases" not in NODES[0]


# Homonyms across systems are distinct from ambiguous terms inside one system.
def test_synonyms() -> None:
    """Keep system scope and missing schema concepts visible."""
    entities = [{"id": name, "synonyms": [{"system": system, "term": "Record"}]}
                for name, system in [("Order", "sales"), ("Return", "returns"), ("Shipment", "sales")]]
    report = review(NODES, [], {"entities": entities}, [])
    assert report["scope_conflicts"] == [{"system": "sales", "key": "record", "ids": ["entity:Order", "entity:Shipment"]}]
    assert report["schema_only"] == ["entity:Shipment"]


# Wrong orientation cannot be repaired by replacing a predicate in isolation.
def test_direction() -> None:
    """Reuse the relationship classifier and show the actual endpoint names."""
    claims = [{"id": "A", "subject": "entity:Order", "relationship": "constrains", "object": "policy:Returns"}]
    schema = {"relationships": [{"id": "places", "from": "Customer", "to": "Order"}]}
    report = review(NODES, claims, schema, [])
    assert report["verbs"]["constrains"][0]["direction"] == "check_reverse"
    assert report["relationship_audit"]["off_contract"]
    assert report["schema_verbs"]["places"][0]["to"] == "Order"
    assert report["missing_endpoints"] == ["policy:Returns"]


# Verify actual manifest path resolution with a read-only snapshot.
def test_manifest(tmp_path: Path) -> None:
    """Discover pending aliases without applying or rewriting them."""
    manifest = tmp_path / "area.yaml"
    manifest.write_text("paths: {ontology: model.yaml, graph: map.json, assertions: facts.json}")
    (tmp_path / "model.yaml").write_text("semantic: {entities: []}")
    (tmp_path / "map.json").write_text(json.dumps({"nodes": NODES}))
    (tmp_path / "facts.json").write_text('{"assertions":[]}')
    (tmp_path / "handoff-aliases-test.proposed.json").write_text(
        '{"aliases":[{"canonical_id":"entity:Missing","literal_form":"Sale","predicate":"exact","source":"doc"}]}')
    snapshot = {p: p.read_bytes() for p in tmp_path.iterdir()}
    assert read_area(manifest)["unmatched_proposals"][0]["literal_form"] == "Sale"
    assert snapshot == {p: p.read_bytes() for p in tmp_path.iterdir()}


# Proposed exact aliases can conflict with existing names before import.
def test_proposal_conflict() -> None:
    """Report candidate conflicts separately from active titles."""
    item = {"canonical_id": "entity:Order", "predicate": "exact", "literal_form": "Portal", "source": "guide:2"}
    report = review(NODES, [], {}, [item])
    assert report["proposal_conflicts"]["portal"] == ["entity:Order", "resource:Portal"]
    assert "portal" not in report["collisions"]
