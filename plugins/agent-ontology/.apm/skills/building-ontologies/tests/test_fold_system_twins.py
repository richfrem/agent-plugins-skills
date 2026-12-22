"""Folding a schema entity into the system of the same name."""

import sys
from pathlib import Path

_PUB_SCRIPTS = Path(__file__).resolve().parents[2] / "publishing-ontologies" / "scripts"
for _p in (Path(__file__).parent, _PUB_SCRIPTS):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from export_ontology_graph import _fold_system_twins  # noqa: E402


def test_entity_twin_folds_into_resource():
    nodes = {
        "entity:SHOP": {"id": "entity:SHOP", "type": "entity", "definition": "The shop order system."},
        "resource:SHOP": {"id": "resource:SHOP", "type": "resource"},
        "entity:Order": {"id": "entity:Order", "type": "entity"},
    }
    edges = [
        {"id": "1", "source": "entity:SHOP", "target": "entity:Order", "type": "supplies_input"},
        {"id": "2", "source": "entity:SHOP", "target": "resource:SHOP", "type": "defines"},
    ]
    folded = _fold_system_twins(nodes, edges)
    assert folded == ["entity:SHOP"]
    assert "entity:SHOP" not in nodes
    assert nodes["resource:SHOP"]["description"] == "The shop order system."
    assert [(e["source"], e["target"]) for e in edges] == [("resource:SHOP", "entity:Order")]
