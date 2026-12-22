"""Tests for lookup_term.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lookup_term import from_documents, from_ontology, has_tokens, plain, word_pattern


# Snippets read as plain text and the ontology side finds nodes and excerpts for the same term.
def test_lookup_reads_documents_and_ontology(tmp_path: Path) -> None:
    area = tmp_path / "area"
    area.mkdir()
    claims = [{"subject": "capability:ProduceDeskOrder", "relationship": "requires", "object": "resource:DOR",
               "evidence_refs": [{"excerpt": "DOH - Desk Order for Head Office"}]}]
    (area / "assertions.json").write_text(json.dumps({"assertions": claims}), encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.html").write_text("<p>DOR = <b>Desk   Orders</b> for Branch Staff</p>", encoding="utf-8")
    onto = from_ontology(area, "desk order", 5)
    assert onto["nodes"] == ["capability:ProduceDeskOrder (1 claims)"]
    assert onto["claim_excerpts"]
    assert "Desk Orders for Branch Staff" in from_documents([docs], "desk order", 5)[0]
    assert plain("<p>a  <i>b</i></p>") == "a b"
    assert not word_pattern("DOR").search("Endorsement tab")
    assert has_tokens("resource:DOR", ["dor"]) and not has_tokens("policy:RejectedOrderStatus", ["dor"])
