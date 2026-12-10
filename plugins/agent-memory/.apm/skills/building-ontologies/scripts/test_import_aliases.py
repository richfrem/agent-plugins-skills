"""Tests for import_aliases.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_aliases import compact, entry_forms, main, match_aliases, merge_into

NODES = {"resource:CEIS", "resource:POR", "capability:FileSearch"}
ENTRIES = [
    {"canonicalName": "Civil Electronic Information System", "acronym": "CEIS",
     "matchNames": ["Courts Electronic Information System;", "CEIS (Civil Electronic Information System)"]},
    {"name": "Protection Order Registry", "acronym": "POR", "aliases": ["POR-Protection Order Registry"]},
]


def test_matches_by_acronym_and_drops_noise_and_self() -> None:
    result, report = match_aliases(ENTRIES, NODES)
    assert result["resource:CEIS"] == {
        "Civil Electronic Information System",
        "Courts Electronic Information System",
        "CEIS (Civil Electronic Information System)",
    }
    assert "resource:POR" in result and "capability:FileSearch" not in result
    assert report["nodes_with_aliases"] == 2 and report["ambiguous"] == {}


def test_ambiguous_acronym_is_reported_not_applied() -> None:
    entries = [{"name": "Court Services Online", "acronym": "CSO"}, {"name": "CSO Support", "acronym": "CSO"}]
    result, report = match_aliases(entries, {"resource:CSO"})
    assert result == {} and list(report["ambiguous"]) == ["resource:CSO"]


def test_variants_alone_never_select_a_node() -> None:
    entries = [{"name": "Other System", "acronym": "OTH", "aliases": ["CEIS"]}]
    assert match_aliases(entries, NODES)[0] == {}


def test_merge_keeps_existing_and_skips_duplicates() -> None:
    existing = {"resource:CEIS": [{"literal_form": "ceis system", "predicate": "related"}, "Civil Electronic Information System"]}
    merged = merge_into(existing, {"resource:CEIS": {"Civil Electronic Information System", "New Name"}})
    forms = [e if isinstance(e, str) else e["literal_form"] for e in merged["resource:CEIS"]]
    assert forms == ["ceis system", "Civil Electronic Information System", "New Name"]


def test_entry_forms_accepts_object_variants() -> None:
    forms = entry_forms({"name": "A System", "variants": [{"term": "ASys"}, "", "x" * 200]})
    assert forms == ["A System", "ASys"] and compact("A-B 1") == "ab1"


def test_cli_writes_aliases_and_dry_run_does_not(tmp_path: Path) -> None:
    (tmp_path / "assertions.json").write_text(json.dumps(
        [{"subject": "resource:CEIS", "object": "policy:Rule", "relationship": "governs"}]), encoding="utf-8")
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"applications": ENTRIES}), encoding="utf-8")
    assert main(["--area-dir", str(tmp_path), "--source", str(registry), "--dry-run"]) == 0
    assert not (tmp_path / "aliases.json").exists()
    assert main(["--area-dir", str(tmp_path), "--source", str(registry)]) == 0
    written = json.loads((tmp_path / "aliases.json").read_text(encoding="utf-8"))
    assert {"literal_form": "Courts Electronic Information System", "predicate": "exact"} in written["resource:CEIS"]
