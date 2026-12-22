"""Saved answers must not carry hidden evidence into the HTML report."""

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "querying-ontologies" / "tests"))

from export_ontology_graph import main, split_releasable_answers

SOURCES = [
    {"id": sid, "title": sid, "kind": "manual", "locator": f"{sid}.md", "revision": "1", "export_classification": cls}
    for sid, cls in (("OPEN", "internal"), ("CLOSED", "restricted"))
]


def _claim(aid: str, sid: str) -> dict:
    return {"id": aid, "subject": "capability:Demo", "relationship": "requires", "object": f"rule:{aid}",
            "evidence_refs": [{"source_id": sid, "revision": "1", "excerpt": f"text {aid}"}],
            "authority_role": "policy", "established_by": "agent_proposed", "cq_ids": []}


def _answer(name: str, claims: list[str]) -> dict:
    return {"id": name, "question": f"{name}?", "summary": f"summary-of-{name}", "status": "llm_generated", "claim_ids": claims}


@pytest.fixture
def area(tmp_path: Path) -> Path:
    from test_query_ontology import _write_sample_area

    manifest = _write_sample_area(tmp_path)
    root = manifest.parent
    (root / "sources.yaml").write_text(yaml.safe_dump({"schema_version": 1, "sources": SOURCES}))
    (root / "assertions.json").write_text(json.dumps({"schema_version": 1, "assertions": [_claim("A-OPEN", "OPEN"), _claim("A-CLOSED", "CLOSED")]}))
    (root / "answers.json").write_text(json.dumps({"schema_version": "1.0.0", "answers": [
        _answer("Q-OPEN", ["A-OPEN"]), _answer("Q-CLOSED", ["A-CLOSED"]), _answer("Q-MIXED", ["A-OPEN", "A-CLOSED"]), _answer("Q-NONE", [])]}))
    return manifest


def _export(manifest: Path, tmp_path: Path, capsys, *extra: str) -> tuple[dict, str]:
    html = tmp_path / "out.html"
    assert main(["--manifest", str(manifest), "--out-html", str(html), *extra]) == 0
    return json.loads(capsys.readouterr().out), html.read_text(encoding="utf-8")


def test_reduced_export_withholds_answers_on_hidden_claims(area: Path, tmp_path: Path, capsys) -> None:
    result, html = _export(area, tmp_path, capsys, "--omit-restricted")
    assert result["answers_withheld"] == ["Q-CLOSED", "Q-MIXED", "Q-NONE"]
    assert "summary-of-Q-OPEN" in html
    for name in ("Q-CLOSED", "Q-MIXED", "Q-NONE"):
        assert f"summary-of-{name}" not in html


def test_full_export_keeps_every_answer(area: Path, tmp_path: Path, capsys) -> None:
    result, html = _export(area, tmp_path, capsys, "--max-classification", "restricted")
    assert "answers_withheld" not in result
    assert all(f"summary-of-{n}" in html for n in ("Q-OPEN", "Q-CLOSED", "Q-MIXED", "Q-NONE"))


def test_unknown_claim_is_withheld() -> None:
    graph = {"nodes": [{"id": "assertion:A1", "type": "assertion"}], "summary": {}}
    kept, withheld = split_releasable_answers([_answer("Q1", ["A1"]), _answer("Q2", ["GONE"]), "junk"], graph)
    assert [a["id"] for a in kept] == ["Q1"] and withheld == ["Q2"]
