"""
Purpose:
    Tests for `area_design.py`: the area schema, starters, design rules, diagram
    and test questions, and the check inside `finalize`.

Key Input Dependencies:
    - area_design.py, workflow_gate.py and constants.py in `scripts/`; PyYAML; pytest.

Usage:
    python3 -m pytest tests/test_area_design.py -q

Index:
    _area                              write a small area with a valid design
    test_schema_kinds_match_the_scripts  schema lists match constants.py
    test_shipped_areas_fit_the_schema  examples and the template stay valid
    test_starters_only_lack_placeholders  every starter is complete apart from [Add ...]
    test_add_keeps_comments_and_refuses_a_second  add appends text and never overwrites
    test_schema_reports_wrong_fields   typos, wrong values and missing fields are named
    test_rules_across_fields           each cross-field rule is reported
    test_diagram_shows_every_part      knowledge, skills and approval appear
    test_run_tests_reports_missing_evidence  a missing expected ID fails
    test_finalize_stops_on_a_bad_design  finalize refuses before writing anything
"""

import copy
import json
import subprocess
from pathlib import Path

import area_design as ad
import pytest
import workflow_gate as wg
import yaml
from constants import EXPORT_CLASSIFICATIONS, SOURCE_KINDS

SKILLS = Path(__file__).resolve().parents[2]
SCHEMA = json.loads(ad.SCHEMA_FILE.read_text(encoding="utf-8"))
DESIGN = {
    "purpose": "Decide which orders ship", "audience": "Operations", "reviewer": "unknown",
    "knowledge": [{"name": "Manual", "kind": "manual", "location": "docs", "authority": "primary", "use": ["claims", "search"]}],
    "search": {"claims_and_questions": True, "source_files": True, "store": "numpy-npz"},
    "skills": [{"name": "querying-ontologies", "when_to_use": "A question"}],
    "tools": [{"name": "Close order", "type": "api", "when_to_use": "An order is done", "changes_data": True, "approver": "Shift lead"}],
    "guardrails": {"classification": "internal", "personal_information": "None"},
    "tests": [{"question": "What ships?", "expect": "answered", "finds": ["policy:Pay"]}, {"question": "Who won?", "expect": "not_known"}],
}


# Build an area in a throwaway folder.
def _area(tmp_path: Path, design: dict | None = None) -> Path:
    """Return the manifest of an area whose design is valid unless `design` says otherwise."""
    (tmp_path / "docs").mkdir(exist_ok=True)
    area = tmp_path / "area"
    area.mkdir(exist_ok=True)
    doc = {"schema_version": 1, "id": "orders", "title": "Orders", "design": copy.deepcopy(design or DESIGN),
           "paths": {"ontology": "ontology.yaml", "sources": "sources.yaml", "assertions": "assertions.json"}}
    (area / "sources.yaml").write_text("sources: []\n", encoding="utf-8")
    manifest = area / "ontology-area.yaml"
    manifest.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return manifest


def test_schema_kinds_match_the_scripts() -> None:
    """The schema and the merge script accept the same kinds and classifications."""
    design = SCHEMA["properties"]["design"]["properties"]
    row = design["knowledge"]["items"]["properties"]
    assert set(row["kind"]["enum"]) == SOURCE_KINDS
    assert set(row["classification"]["enum"]) == EXPORT_CLASSIFICATIONS
    assert set(design["guardrails"]["properties"]["classification"]["enum"]) == EXPORT_CLASSIFICATIONS


@pytest.mark.parametrize("path", [
    "building-ontologies/assets/workspace-manifest-template.yaml",
    "building-ontologies/assets/examples/forms-signature-trace/ontology-area.yaml",
    "querying-ontologies/assets/examples/closure/ontology-area.yaml",
])
def test_shipped_areas_fit_the_schema(path: str) -> None:
    """Areas written before the design block existed are still valid."""
    assert ad.check_manifest(SKILLS / path) == {"ok": True, "has_design": False, "problems": []}


@pytest.mark.parametrize("name", list(ad.starter_types()))
def test_starters_only_lack_placeholders(name: str) -> None:
    """A starter fits the schema, and its only problems are values to fill in."""
    design = yaml.safe_load(ad.starter_types()[name])["design"]
    assert design["type"] == name
    assert ad.schema_problems(design, SCHEMA["properties"]["design"]) == []
    problems = ad.design_problems(design)
    assert problems and all("[Add ...]" in p for p in problems)


def test_add_keeps_comments_and_refuses_a_second(tmp_path: Path) -> None:
    """Adding appends a starter, keeps existing text and never replaces a design."""
    manifest = _area(tmp_path)
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    del doc["design"]
    before = "# keep me\n" + yaml.safe_dump(doc)
    manifest.write_text(before, encoding="utf-8")
    assert not ad.add_design(manifest, "nope")["ok"]
    assert ad.add_design(manifest, "documents")["to_fill_in"]
    after = manifest.read_text(encoding="utf-8")
    assert after.startswith(before)
    assert not ad.add_design(manifest, "documents")["ok"]
    assert manifest.read_text(encoding="utf-8") == after


@pytest.mark.parametrize(("change", "expected"), [
    (lambda d: d.update(serach={}), "`serach` is not a known field"),
    (lambda d: d.pop("tests"), "`tests` is missing"),
    (lambda d: d.update(purpose=" "), "purpose: is empty"),
    (lambda d: d["knowledge"][0].update(kind="blog"), "'blog' is not one of"),
    (lambda d: d["knowledge"][0].update(use=[]), "needs at least 1"),
    (lambda d: d["search"].update(source_files="yes"), "must be boolean"),
])
def test_schema_reports_wrong_fields(tmp_path: Path, change, expected: str) -> None:
    """Each kind of mistake is named."""
    design = copy.deepcopy(DESIGN)
    change(design)
    result = ad.check_manifest(_area(tmp_path, design))
    assert not result["ok"] and any(expected in p for p in result["problems"])


@pytest.mark.parametrize(("change", "expected"), [
    (lambda d: d["knowledge"].append(d["knowledge"][0]), "listed twice"),
    (lambda d: d["knowledge"][0].update(classification="restricted"), "cannot be used for search"),
    (lambda d: d["guardrails"].update(classification="restricted"), "cannot be used for search"),
    (lambda d: d["knowledge"][0].update(use=["claims"]), "no knowledge is marked for search"),
    (lambda d: d["search"].update(source_files=False), "source_files is false"),
    (lambda d: d["tools"][0].pop("approver"), "needs an approver"),
    (lambda d: d["tests"].pop(), "expect: not_known"),
])
def test_rules_across_fields(change, expected: str) -> None:
    """Each rule that spans fields is reported; the unchanged design has no problem."""
    assert ad.design_problems(DESIGN) == []
    design = copy.deepcopy(DESIGN)
    change(design)
    assert any(expected in p for p in ad.design_problems(design))


def test_diagram_shows_every_part(tmp_path: Path) -> None:
    """The drawing includes knowledge, skills and the approval in front of a tool that changes data."""
    design = copy.deepcopy(DESIGN)
    design["audience"] = 'Ops "team" <all>'
    text = ad.to_mermaid(yaml.safe_load(_area(tmp_path, design).read_text(encoding="utf-8")))
    assert "k0 --> claims" in text and "k0 --> files" in text
    assert "Skill: querying-ontologies" in text
    assert "Approval: Shift lead" in text and "area --> a0 --> t0" in text
    assert "Ops #quot;team#quot; #lt;all#gt;" in text


def test_run_tests_reports_missing_evidence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Expected IDs must be returned; an error fails; other questions are left to a person."""
    manifest = _area(tmp_path)

    def answer(packet: str):
        """Return a stand-in for the search command."""
        return lambda *_a, **_k: subprocess.CompletedProcess([], 0, packet, "broken")

    monkeypatch.setattr(ad.subprocess, "run", answer(json.dumps({"ok": True, "results": [{"id": "A1", "subject": "policy:Pay"}]})))
    result = ad.run_tests(manifest)
    assert result["ok"] and result["passed"] == ["What ships?"]
    assert result["judge_by_hand"] == [{"question": "Who won?", "expect": "not_known"}]
    for packet in (json.dumps({"ok": True, "results": []}), json.dumps({"ok": False, "results": [{"id": "policy:Pay"}]}), ""):
        monkeypatch.setattr(ad.subprocess, "run", answer(packet))
        assert not ad.run_tests(manifest)["ok"]


def test_finalize_stops_on_a_bad_design(tmp_path: Path) -> None:
    """A design problem stops finalize before it writes any file."""
    design = copy.deepcopy(DESIGN)
    design["tests"].pop()
    manifest = _area(tmp_path, design)
    before = sorted(manifest.parent.rglob("*"))
    with pytest.raises(wg.FinalizeError) as caught:
        wg.finalize_area(manifest)
    assert caught.value.step == "design"
    assert sorted(manifest.parent.rglob("*")) == before
