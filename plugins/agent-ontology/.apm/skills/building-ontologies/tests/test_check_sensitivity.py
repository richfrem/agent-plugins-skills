"""Tests for check_sensitivity.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_sensitivity import luhn_ok, main, scan_area, scan_text


# Build a small area with one restricted and one internal source.
def make_area(tmp_path: Path, description: str, intro: str = "Welcome") -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "sources.yaml").write_text(
        "sources:\n"
        "  - {id: case-extract, title: Case extract, kind: spreadsheet, locator: data/cases.xlsx, export_classification: restricted}\n"
        "  - {id: user-guide, title: User guide, kind: manual, locator: docs/guide.md, export_classification: internal}\n",
        encoding="utf-8",
    )
    (tmp_path / "ontology-area.yaml").write_text(
        f"viewer:\n  intro:\n    lead: \"{intro}\"\nsensitivity:\n  forbidden_patterns: ['FILE-\\d{{6}}']\n",
        encoding="utf-8",
    )
    (tmp_path / "concept_descriptions.json").write_text(json.dumps({"entity:Case": description}), encoding="utf-8")
    return tmp_path


# Clean structural text passes.
def test_clean_area_passes(tmp_path: Path) -> None:
    area = make_area(tmp_path, "A case is opened from the user-guide intake form.")
    assert scan_area(area) == []
    assert main(["--area-dir", str(area)]) == 0


# Naming a restricted source is a side channel even without row values.
def test_restricted_source_reference_flagged(tmp_path: Path) -> None:
    area = make_area(tmp_path, "Counts come from case-extract (data/cases.xlsx).")
    kinds = {f["kind"] for f in scan_area(area)}
    assert kinds == {"restricted_source:case-extract"}
    assert scan_area(area, "restricted") == []


# Personal values and area patterns are flagged, and the value is never echoed.
def test_pii_and_area_patterns(tmp_path: Path, capsys) -> None:
    area = make_area(tmp_path, "Contact jo@example.org or 250-555-0199 about FILE-123456.", intro="SIN 046 454 286")
    kinds = {(f["file"], f["kind"]) for f in scan_area(area)}
    assert ("concept_descriptions.json", "email") in kinds
    assert ("concept_descriptions.json", "phone") in kinds
    assert ("concept_descriptions.json", "forbidden_pattern[0]") in kinds
    assert ("ontology-area.yaml#viewer.intro", "nine_digit_id") in kinds
    assert main(["--area-dir", str(area)]) == 1
    assert "jo@example.org" not in capsys.readouterr().out


# Card numbers need a valid checksum, so ordinary long numbers pass.
def test_card_numbers_use_luhn() -> None:
    assert luhn_ok("4111111111111111")
    assert "card_number" in scan_text("card 4111 1111 1111 1111", {}, {})
    assert "card_number" not in scan_text("order 4111 1111 1111 1112", {}, {})
    assert "nine_digit_id" not in scan_text(
        "assertion:ARCH-JUSTIN-09b268626612", {}, {}
    )


def test_external_export_directory_is_scanned(tmp_path: Path) -> None:
    """The exact staged export, including HTML and sidecars, is inspected."""
    area = make_area(tmp_path / "area", "A case comes from the internal guide.")
    export = tmp_path / "export"
    export.mkdir()
    (export / "ontology.graph.json").write_text(
        json.dumps({"locator": "data/cases.xlsx"}), encoding="utf-8"
    )
    (export / "ontology.html").write_text(
        "<html>Contact leak@example.org</html>", encoding="utf-8"
    )
    findings = scan_area(area, extra_scan_dir=export)
    assert {item["file"] for item in findings} == {
        "ontology.graph.json", "ontology.html",
    }
