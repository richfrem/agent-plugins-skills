#!/usr/bin/env python3
"""Tests for structured producer handoffs into a standard ontology workspace."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from structured_handoff import import_handoff, validate_handoff  # noqa: E402


def _write_area(tmp_path: Path) -> Path:
    """Create a minimal initialized knowledge area."""
    area = tmp_path / "analysis" / "ontology" / "demo"
    area.mkdir(parents=True)
    manifest = area / "ontology-area.yaml"
    manifest.write_text(
        "schema_version: 1\n"
        "id: demo\n"
        "title: Demo\n"
        "paths:\n"
        "  ontology: ontology.yaml\n"
        "  sources: sources.yaml\n"
        "  assertions: assertions.json\n"
        "  overrides: overrides.json\n"
        "  graph: report/ontology.graph.json\n"
        "  report: report/index.html\n",
        encoding="utf-8",
    )
    (area / "ontology.yaml").write_text(
        "ontology:\n"
        "  id: demo\n"
        "  title: Demo\n"
        "competency_questions:\n"
        "  - id: CQ-DEMO-001\n"
        "    question: What does the analyzed system do?\n"
        "semantic: {}\n"
        "kinetic: []\n",
        encoding="utf-8",
    )
    (area / "sources.yaml").write_text("sources: []\n", encoding="utf-8")
    (area / "assertions.json").write_text('{"assertions": []}\n', encoding="utf-8")
    (area / "concept_descriptions.json").write_text("{}\n", encoding="utf-8")
    return manifest


def _bundle(assertion_id: str = "ASN-ORACLE-001", excerpt: str = "CALL target") -> dict:
    """Return one valid structured producer bundle."""
    return {
        "schema_version": "1.0.0",
        "handoff_id": "oracle-demo-v1",
        "producer": {
            "id": "composing-legacy-ontologies",
            "kind": "oracle-analysis",
            "version": "1.0.0",
        },
        "scope": {
            "system": "DEMO",
            "revision": "abc1234",
            "run_id": "run-1",
            "kind": "complete",
        },
        "sources": [
            {
                "id": "SRC-ORACLE-001",
                "title": "Demo package",
                "kind": "code_symbol",
                "locator": "inputs/code/package.sql",
                "revision": "abc1234",
                "export_classification": "internal",
            }
        ],
        "assertions": [
            {
                "id": assertion_id,
                "subject": "capability:DemoPackage",
                "relationship": "invokes",
                "object": "resource:DemoForm",
                "established_by": "parser",
                "authority_role": "runtime_behavior",
                "cq_ids": ["CQ-DEMO-001"],
                "evidence_refs": [
                    {
                        "source_id": "SRC-ORACLE-001",
                        "revision": "abc1234",
                        "excerpt": excerpt,
                        "line_start": 10,
                    }
                ],
                "record_kind": "assertion",
            }
        ],
        "concept_descriptions": {"capability:DemoPackage": "Calls the demo form."},
        "alias_proposals": [
            {
                "canonical_id": "capability:DemoPackage",
                "literal_form": "DEMO_PACKAGE",
                "predicate": "related",
                "source": "demo-analysis",
            }
        ],
        "gaps": [],
        "override_proposals": [],
    }


def test_imports_into_initialized_area_without_tbox_write(tmp_path: Path) -> None:
    """A standard workspace accepts a handoff and leaves ontology.yaml unchanged."""
    manifest = _write_area(tmp_path)
    ontology_before = (manifest.parent / "ontology.yaml").read_bytes()
    result = import_handoff(manifest, _bundle())
    assert result["ok"] is True
    assert (manifest.parent / "ontology.yaml").read_bytes() == ontology_before
    assert len(json.loads((manifest.parent / "assertions.json").read_text())["assertions"]) == 1
    assert yaml.safe_load((manifest.parent / "sources.yaml").read_text())["sources"][0]["producer_handoff_id"] == "oracle-demo-v1"
    aliases = json.loads(
        (manifest.parent / "history" / "handoff-aliases-oracle-demo-v1.proposed.json").read_text()
    )
    assert aliases["aliases"][0]["literal_form"] == "DEMO_PACKAGE"


def test_refresh_preserves_only_matching_review(tmp_path: Path) -> None:
    """Unchanged evidence retains review; changed excerpt stales the review."""
    manifest = _write_area(tmp_path)
    first = _bundle()
    assert import_handoff(manifest, first)["ok"] is True
    assertions_path = manifest.parent / "assertions.json"
    doc = json.loads(assertions_path.read_text())
    doc["assertions"][0]["review"] = {
        "outcome": "validated",
        "by": "reviewer",
        "on": "2026-12-19",
    }
    assertions_path.write_text(json.dumps(doc), encoding="utf-8")

    assert import_handoff(manifest, first, dry_run=False)["ok"] is True
    refreshed = json.loads(assertions_path.read_text())["assertions"][0]
    assert refreshed["review"]["outcome"] == "validated"

    changed = _bundle(excerpt="CALL a different target")
    assert import_handoff(manifest, changed, dry_run=False)["ok"] is True
    changed_record = json.loads(assertions_path.read_text())["assertions"][0]
    assert "review" not in changed_record
    assert changed_record["needs_re_review"] is True
    assert changed_record["superseded_review"] == refreshed["review"]


def test_scope_change_and_removal_retain_review_history(tmp_path: Path) -> None:
    """Security scope changes stale review; removed reviewed assertions become tombstones."""
    manifest = _write_area(tmp_path)
    first = _bundle()
    first["assertions"][0]["scope"] = {"verification": "VERIFIED"}
    assert import_handoff(manifest, first)["ok"] is True
    assertions_path = manifest.parent / "assertions.json"
    doc = json.loads(assertions_path.read_text())
    doc["assertions"][0]["review"] = {
        "outcome": "validated", "by": "security-reviewer", "on": "2026-12-19"
    }
    assertions_path.write_text(json.dumps(doc), encoding="utf-8")

    changed = _bundle()
    changed["assertions"][0]["scope"] = {"verification": "NOT_VERIFIED"}
    assert import_handoff(manifest, changed)["ok"] is True
    changed_record = json.loads(assertions_path.read_text())["assertions"][0]
    assert changed_record["needs_re_review"] is True
    assert changed_record["superseded_review"]["by"] == "security-reviewer"

    removed = _bundle()
    removed["assertions"] = []
    assert import_handoff(manifest, removed)["ok"] is True
    retirement_path = manifest.parent / (
        "history/handoff-retirements-oracle-demo-v1.json"
    )
    retirements = json.loads(retirement_path.read_text())
    assert retirements["retirements"][0]["review"]["outcome"] == "validated"


def test_refuses_unknown_cq_and_invalid_scope(tmp_path: Path) -> None:
    """CQ and scope checks fail closed without partial writes."""
    manifest = _write_area(tmp_path)
    bad = _bundle()
    bad["assertions"][0]["cq_ids"] = ["CQ-UNKNOWN"]
    result = validate_handoff(manifest, bad)
    assert result["ok"] is False
    assert any("unknown competency question" in problem for problem in result["problems"])

    bad = _bundle()
    bad["assertions"][0]["record_kind"] = "tbox_definition"
    result = validate_handoff(manifest, bad)
    assert result["ok"] is False
    assert any("record_kind" in problem for problem in result["problems"])


def test_refuses_cross_handoff_source_and_assertion_collisions(tmp_path: Path) -> None:
    """Different producers cannot silently reuse another handoff's IDs."""
    manifest = _write_area(tmp_path)
    assert import_handoff(manifest, _bundle())["ok"] is True
    second = _bundle()
    second["handoff_id"] = "other-producer-handoff"
    result = import_handoff(manifest, second)
    assert result["ok"] is False
    assert any("source ID collision" in problem for problem in result["problems"])
    assert any("assertion ID collision" in problem for problem in result["problems"])
