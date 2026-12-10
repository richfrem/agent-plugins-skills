"""Tests for suggest_descriptions.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suggest_descriptions import DEFAULT_TEMPLATED, main, suggest


def _area(tmp_path: Path, descriptions: dict) -> Path:
    claims = [
        {"subject": "resource:CEImail", "relationship": "enables", "object": "capability:SendProtectionOrder"},
        {"subject": "capability:FileOrder", "relationship": "requires", "object": "resource:CEImail"},
    ]
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": claims}), encoding="utf-8")
    (tmp_path / "concept_descriptions.json").write_text(json.dumps(descriptions), encoding="utf-8")
    return tmp_path


def test_missing_and_templated_described_real_kept(tmp_path: Path) -> None:
    area = _area(tmp_path, {
        "resource:CEImail": "Concept participating in the Using Common Terms procedure.",
        "capability:FileOrder": "Files an order.",
    })
    found = suggest(area, DEFAULT_TEMPLATED)
    assert found["resource:CEImail"] == "System or component that enables Send Protection Order; is linked from File Order."
    assert "capability:FileOrder" not in found
    assert "capability:SendProtectionOrder" in found


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    area = _area(tmp_path, {})
    assert main(["--area-dir", str(area), "--dry-run"]) == 0
    assert json.loads((area / "concept_descriptions.json").read_text(encoding="utf-8")) == {}
