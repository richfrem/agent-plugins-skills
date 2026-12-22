"""Claim search ranks claims from any concept and keeps the visibility rules."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from claim_search import search_claims
from query_ontology import main
from test_stale_visibility import CLAIMS, _area, _claim, _write_registry


def _many(tmp_path: Path) -> Path:
    claims = [
        *CLAIMS,
        _claim("A3", "resource:Scheduler", "resource:Network", "s2", "Delegated subnets cannot be resized while used"),
    ]
    claims.append(_claim("A4", "resource:Cache", "resource:Store", "s2", "retry limit"))
    manifest = _area(tmp_path, claims=claims)
    # Turn A4 into a literal-value claim, as the exporter writes one.
    graph_path = tmp_path / "report" / "ontology.graph.json"
    graph = json.loads(graph_path.read_text())
    graph["edges"] = [e for e in graph["edges"] if e["assertion_id"] != "A4"]
    for record in [*graph["nodes"], *claims]:
        if record["id"] in ("A4", "assertion:A4"):
            record.pop("object")
            record["value"] = 0
    graph_path.write_text(json.dumps(graph))
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": claims}))
    return manifest


def test_finds_claim_by_excerpt_and_plural(tmp_path: Path) -> None:
    packet = search_claims("can we resize a delegated subnet?", manifest=_many(tmp_path))
    assert packet["ok"] and packet["results"][0]["id"] == "A3"
    assert packet["results"][0]["evidence"][0]["source_id"] == "s2"


def test_limit_truncation_and_no_match(tmp_path: Path) -> None:
    manifest = _many(tmp_path)
    packet = search_claims("depends on", manifest=manifest, max_assertions=1)
    assert len(packet["results"]) == 1 and packet["truncated"]
    assert search_claims("kangaroo", manifest=manifest)["status"] == "no_match"


def test_zero_value_is_kept(tmp_path: Path) -> None:
    packet = search_claims("retry limit", manifest=_many(tmp_path))
    assert packet["results"][0]["value"] == 0


def test_invalid_requests(tmp_path: Path) -> None:
    manifest = _many(tmp_path)
    assert search_claims("  ", manifest=manifest)["status"] == "invalid_request"
    assert search_claims("store", manifest=manifest, max_assertions=0)["status"] == "invalid_request"


def test_hidden_source_blocks_search(tmp_path: Path, capsys) -> None:
    manifest = _many(tmp_path)
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    assert main(["--manifest", str(manifest), "--op", "search", "--query", "widget", "--json"]) != 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "stale_visibility" and "results" not in out


def test_stale_warning_names_what_changed() -> None:
    """The warning lists the newer inputs, so a reader knows what to check."""
    import query_ontology

    assert query_ontology.stale_text({"stale_graph": False, "newer_inputs": []}) == "False"
    assert "sources" in query_ontology.stale_text({"stale_graph": True, "newer_inputs": ["sources"]})
