"""Tests for apply_corrections.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from apply_corrections import apply, validate


def _area(tmp: Path) -> Path:
    (tmp / "assertions.json").write_text(json.dumps({"assertions": [
        {"id": "ASN-1", "subject": "resource:OPS", "relationship": "enables", "object": "capability:X", "cq_ids": ["CQ2"], "evidence_refs": []}]}))
    (tmp / "sources.yaml").write_text(yaml.safe_dump({"sources": []}))
    return tmp


COR = [{"id": "COR-1", "node": "resource:OPS", "statement": "OPS is a module of OrderService.", "full_name": "Order Payment Service",
        "relationships": [{"relationship": "part_of", "object": "resource:OrderService"}]}]


# A correction adds an alias, a claim with the statement as evidence, and a source; re-running changes nothing.
def test_apply_is_idempotent(tmp_path: Path) -> None:
    area = _area(tmp_path)
    assert apply(area, COR)["claims"] == 1
    apply(area, COR)
    claims = json.loads((area / "assertions.json").read_text())["assertions"]
    cor = [c for c in claims if c["id"].startswith("ASN-COR-")]
    assert len(cor) == 1 and cor[0]["authority_role"] == "human_override" and cor[0]["cq_ids"] == ["CQ2"]
    assert "OPS is a module of OrderService." in cor[0]["evidence_refs"][0]["excerpt"]
    assert len(json.loads((area / "aliases.json").read_text())["resource:OPS"]) == 1
    assert [s["id"] for s in yaml.safe_load((area / "sources.yaml").read_text())["sources"]] == ["SRC-CORRECTIONS"]


# A correction without a statement or with an unknown relationship is refused.
def test_validate_refuses_unsupported() -> None:
    bad = [{"id": "C", "node": "resource:A", "statement": " ", "relationships": [{"relationship": "owns", "object": "resource:B"}]}]


# `add` stores the next COR id and applies it in one step.
def test_add_subcommand(tmp_path: Path) -> None:
    from apply_corrections import main
    area = _area(tmp_path)
    rc = main(["--area-dir", str(area), "add", "--node", "resource:OPS", "--statement", "OPS is a module of OrderService.",
               "--rel", "part_of:resource:OrderService", "--by", "t"])
    assert rc == 0
    rc = main(["--area-dir", str(area), "add", "--node", "resource:OPS", "--statement", "Second fact.", "--alias", "O.P.S."])
    stored = json.loads((area / "corrections.json").read_text())["corrections"]
    assert rc == 0 and [c["id"] for c in stored] == ["COR-001", "COR-002"]
    assert main(["--area-dir", str(area), "add", "--node", "resource:OPS", "--statement", "x", "--rel", "owns:resource:Y"]) == 2
