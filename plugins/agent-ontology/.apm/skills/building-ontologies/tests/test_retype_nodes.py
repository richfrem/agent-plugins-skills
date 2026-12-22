"""Tests for retype_nodes.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from retype_nodes import main, retype_aliases, retype_assertions, validate_map


def _claim(subject: str, obj: str) -> dict:
    return {"id": f"A-{subject}-{obj}", "subject": subject, "relationship": "enables", "object": obj}


def test_validate_rejects_bad_type_chain_and_id() -> None:
    problems = validate_map({"resource:A": "thing:A", "resource:B": "role:C", "role:C": "role:D", "x": "role:Y"})
    assert len(problems) >= 3


def test_retype_rewrites_claims_and_drops_self_edges() -> None:
    claims = [_claim("resource:Approver", "capability:Rule"), _claim("resource:Approver", "role:Approver")]
    out, stats = retype_assertions(claims, {"resource:Approver": "role:Approver"})
    assert [c["subject"] for c in out] == ["role:Approver"] and stats == {"changed": 1, "dropped_self_edge": 1}
    assert out[0]["retyped_from"]["subject"] == "resource:Approver"


def test_aliases_keep_old_name_and_merge_on_existing_target() -> None:
    aliases = {"resource:Registry": [{"literal_form": "Returns Registry", "predicate": "exact"}], "organization:Registry": ["Reg"]}
    out = retype_aliases(aliases, {"resource:Registry": "organization:Registry"})
    forms = [e if isinstance(e, str) else e["literal_form"] for e in out["organization:Registry"]]
    assert forms == ["Returns Registry", "Reg"] or set(forms) == {"Returns Registry", "Reg"}
    assert "resource:Registry" not in out


def test_cli_applies_map_and_dry_run_leaves_files(tmp_path: Path) -> None:
    area = tmp_path / "area"
    area.mkdir()
    doc = {"schema_version": 1, "assertions": [_claim("resource:SHOP", "resource:Approvers")]}
    (area / "assertions.json").write_text(json.dumps(doc), encoding="utf-8")
    (area / "concept_descriptions.json").write_text(json.dumps({"resource:Approvers": "The approvers"}), encoding="utf-8")
    mapping = tmp_path / "map.json"
    mapping.write_text(json.dumps({"resource:Approvers": "organization:Approvers"}), encoding="utf-8")
    assert main(["--area-dir", str(area), "--map", str(mapping), "--dry-run"]) == 0
    assert json.loads((area / "assertions.json").read_text(encoding="utf-8")) == doc
    assert main(["--area-dir", str(area), "--map", str(mapping)]) == 0
    after = json.loads((area / "assertions.json").read_text(encoding="utf-8"))
    assert after["assertions"][0]["object"] == "organization:Approvers"
    assert json.loads((area / "concept_descriptions.json").read_text(encoding="utf-8")) == {"organization:Approvers": "The approvers"}
    assert (area / "history" / "retype-ledger.json").exists()


def test_merge_into_existing_node_needs_approval(tmp_path: Path) -> None:
    area = tmp_path / "area"
    area.mkdir()
    claims = [_claim("resource:A", "resource:X"), _claim("resource:B", "resource:X2")]
    (area / "assertions.json").write_text(json.dumps({"assertions": claims}), encoding="utf-8")
    mapping = tmp_path / "map.json"
    mapping.write_text(json.dumps({"resource:X": "resource:X2"}), encoding="utf-8")
    assert main(["--area-dir", str(area), "--map", str(mapping)]) == 1
    assert json.loads((area / "assertions.json").read_text(encoding="utf-8"))["assertions"] == claims
    assert main(["--area-dir", str(area), "--map", str(mapping), "--allow-merge", "resource:X"]) == 0
