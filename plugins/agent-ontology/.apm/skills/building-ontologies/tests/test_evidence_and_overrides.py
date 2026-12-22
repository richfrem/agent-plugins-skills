"""
Purpose:
    Regression tests for three defects found reviewing a real knowledge area:
    claims sharing an edge were dropped, the sample override could go live, and
    queries ignored a source's `category`.

Key Input Dependencies:
    - export_ontology_graph.py, overrides.py, query_ontology.py in the skills' `scripts/` folders.
    - ../assets/examples/forms-signature-trace/ and ../assets/override-template.*.
    - pytest and Python standard library only.

Usage:
    python3 -m pytest test_evidence_and_overrides.py -q

Index:
    _forms_inputs                      load the example area's ontology, sources and claims
    test_claims_sharing_an_edge_are_all_kept
    test_sample_overrides_are_not_active
    test_active_override_may_not_supersede_example_ids
    test_export_rejects_unknown_superseded_id
    test_source_category_field_wins
"""

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILLS_ROOT = SKILL_DIR.parent
PUB_SCRIPTS = SKILLS_ROOT / "publishing-ontologies" / "scripts"
QUERY_SCRIPTS = SKILLS_ROOT / "querying-ontologies" / "scripts"
for _p in (PUB_SCRIPTS, QUERY_SCRIPTS):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import export_ontology_graph as exporter
import overrides as ovr
import query_ontology as qo
from assertions import load_and_validate_assertions
from yaml_loader import load_yaml_file

SKILL_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = SKILL_DIR / "assets" / "examples" / "forms-signature-trace"


# Load the shipped example area so tests run on real, valid inputs.
def _forms_inputs():
    """Return `(ontology_doc, sources_by_id, assertions)` for the forms example."""
    doc = load_yaml_file(FORMS_DIR / "ontology.yaml")
    sources, claims, errors = load_and_validate_assertions(FORMS_DIR / "sources.yaml", FORMS_DIR / "assertions.json")
    assert not errors
    return doc, sources, claims


# Build one active override record superseding the given assertion id.
def _override(superseded: str) -> dict:
    """Return a complete active override."""
    return {
        "id": "OVR-T", "domain": "d", "target_id": "entity:X", "supersedes_assertion_ids": [superseded],
        "statement": "s", "rationale": "r", "authority_role": "human_override",
        "decided_by": "A Person", "decided_on": "2026-12-06", "status": "active",
    }


def test_claims_sharing_an_edge_are_all_kept() -> None:
    """Two claims with the same subject, relationship and object each keep their own edge."""
    doc, sources, claims = _forms_inputs()
    base = next(c for c in claims if str(c.get("object", "")).split(":")[0] != "assertion"
                and c.get("object") and c["relationship"] != "contradicts")
    twin = {**copy.deepcopy(base), "id": "ASN-TWIN"}
    before = exporter.build_graph(doc, sources, claims)
    graph = exporter.build_graph(doc, sources, claims + [twin])
    edge_claims = [e.get("assertion_id") for e in graph["edges"] if e.get("direct_concept_edge")]
    assert base["id"] in edge_claims and "ASN-TWIN" in edge_claims
    assert graph["summary"]["counts"]["links"] == before["summary"]["counts"]["links"]


def test_sample_overrides_are_not_active(tmp_path: Path) -> None:
    """Neither the generated Word sample nor the shipped templates can apply as a real decision."""
    made = ovr.create_docx_template(tmp_path / "o.docx", domain="real-domain")
    shipped = SKILL_DIR / "assets" / "override-template.docx"
    records = ovr.extract_docx_rows(made) + ovr.extract_docx_rows(shipped)
    records += json.loads((SKILL_DIR / "assets" / "override-template.json").read_text(encoding="utf-8"))["overrides"]
    assert records and all(r["status"] != "active" for r in records)


def test_active_override_may_not_supersede_example_ids() -> None:
    """A sample row switched to active is still rejected."""
    errors = ovr.validate_overrides_doc({"overrides": [_override("ASN-EXAMPLE-001")]})
    assert any("example" in e["message"] for e in errors)


def test_export_rejects_unknown_superseded_id(tmp_path: Path) -> None:
    """An active override naming a claim that does not exist stops the export."""
    area = tmp_path / "area"
    shutil.copytree(FORMS_DIR, area)
    (area / "overrides.json").write_text(json.dumps({"overrides": [_override("ASN-NO-SUCH")]}), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(PUB_SCRIPTS / "export_ontology_graph.py"),
         "--manifest", str(area / "ontology-area.yaml"), "--out-json", str(tmp_path / "g.json"),
         "--out-html", str(tmp_path / "g.html")],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "ASN-NO-SUCH" in proc.stderr


def test_source_category_field_wins() -> None:
    """An explicit `category` beats the manifest rules and the source kind."""
    src = {"kind": "test", "locator": "runs/1", "category": "field_tests"}
    rules = [{"id": "tests", "match": {"kind": ["test"]}}]
    assert qo._area_source_category(src, rules) == "field_tests"
    assert qo._area_source_category({"kind": "test", "locator": "runs/1"}, rules) == "tests"
    assert qo._area_source_category({"kind": "doc", "locator": "a.md"}, rules) == "doc"
