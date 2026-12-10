"""Folding a schema entity into the system of the same name."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from export_ontology_graph import _fold_system_twins  # noqa: E402


def test_entity_twin_folds_into_resource():
    nodes = {
        "entity:CEIS": {"id": "entity:CEIS", "type": "entity", "definition": "The civil case system."},
        "resource:CEIS": {"id": "resource:CEIS", "type": "resource"},
        "entity:Order": {"id": "entity:Order", "type": "entity"},
    }
    edges = [
        {"id": "1", "source": "entity:CEIS", "target": "entity:Order", "type": "supplies_input"},
        {"id": "2", "source": "entity:CEIS", "target": "resource:CEIS", "type": "defines"},
    ]
    folded = _fold_system_twins(nodes, edges)
    assert folded == ["entity:CEIS"]
    assert "entity:CEIS" not in nodes
    assert nodes["resource:CEIS"]["description"] == "The civil case system."
    assert [(e["source"], e["target"]) for e in edges] == [("resource:CEIS", "entity:Order")]
