"""Purpose: Check source navigation within classified query boundaries.
Key Input Dependencies: pytest, query_ontology, graph exporter.
Usage: python -m pytest scripts/test_source_navigation.py
Index: test_locations, test_omitted.
"""
import json
import sys
from pathlib import Path

_SELF = Path(__file__).resolve().parent.parent / "scripts"
_SKILLS = _SELF.parents[1]
for _p in (_SELF, _SKILLS / "querying-ontologies" / "scripts", _SKILLS / "publishing-ontologies" / "scripts"):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import query_ontology as query
from test_query_ontology import _write_sample_area
from export_ontology_graph import build_graph


# A standalone object should be discoverable without a fabricated graph edge.
def test_locations(tmp_path: Path) -> None:
    """Preserve source hash, representation, line range and stale status."""
    manifest = _write_sample_area(tmp_path)
    source = {"id": "SRC-1", "title": "Example", "kind": "code_symbol", "locator": "src/example.sql",
              "revision": "r2", "export_classification": "internal"}
    ref = {"source_id": "SRC-1", "revision": "r1", "line_start": 10, "line_end": 19,
           "source_role": "primary", "source_sha256": "a"*64, "representation": "SQL"}
    claim = {"id": "A1", "subject": "capability:Example", "relationship": "declares",
             "value": "source_location", "evidence_refs": [ref], "authority_role": "configuration",
             "established_by": "parser", "cq_ids": ["CQ1"]}
    graph = build_graph(json.loads((manifest.parent / "ontology.yaml").read_text()), {"SRC-1": source}, [claim],
                        max_classification="internal", omit_restricted=True)
    (manifest.parent / "outputs/ontology.graph.json").write_text(json.dumps(graph))
    (manifest.parent / "sources.yaml").write_text(json.dumps({"sources": [source]}))
    result = query.query_knowledge_area("Example", manifest=manifest, concept_id="capability:Example")
    row = result["source_locations"][0]
    assert row["source_sha256"] == "a"*64 and row["representation"] == "SQL"
    assert row["stale"] and row["line_end"] == 19
    assert "src/example.sql:10" in query._format_text_report(result)
    assert result["assertions"][0]["subject"] == "capability:Example"
    assert not result["relationships"]


# No metadata can cross the graph's source boundary.
def test_omitted() -> None:
    """Omitted evidence must not expose file paths, hashes or line numbers."""
    assert query._resolve_citation({"source_id": "hidden", "line_start": 4}, {}) == (None, None)
