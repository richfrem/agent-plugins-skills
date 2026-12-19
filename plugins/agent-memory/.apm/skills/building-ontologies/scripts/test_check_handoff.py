"""Tests for check_handoff.py and the review-age warning."""
from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_handoff import check, main
from promotion import readiness_level
from validate_ontology import check_review_age, Context, Report


GOOD = {"source_path": "src/orders.py", "line": 42, "evidence_kind": "enforcement", "claim": "denies"}


# A well-formed handoff passes, in either accepted shape.
def test_good_handoff(tmp_path: Path) -> None:
    assert check([GOOD]) == []
    assert check({"items": [GOOD, {**GOOD, "evidence_kind": "visibility", "claim": "shows"}]}) == []
    path = tmp_path / "h.json"
    path.write_text(json.dumps([GOOD]), encoding="utf-8")
    assert main([str(path)]) == 0


# Missing location, bad line and absolute paths are caught.
def test_location_required() -> None:
    msgs = [f["message"] for f in check([{"evidence_kind": "enforcement"},
                                         {**GOOD, "line": 0},
                                         {**GOOD, "source_path": "/home/x/a.py"},
                                         {**GOOD, "line": True}])]
    assert "missing `source_path`" in msgs
    assert msgs.count("`line` must be an integer >= 1") == 3
    assert any("relative" in m for m in msgs)


# Regression: a hidden button is not access control.
def test_visibility_cannot_claim_enforcement() -> None:
    findings = check([{**GOOD, "evidence_kind": "visibility", "claim": "denies"}])
    assert len(findings) == 1 and "visibility evidence cannot claim" in findings[0]["message"]


# Unknown shapes and kinds are rejected.
def test_bad_shapes() -> None:
    assert check({"nodes": []})[0]["where"] == "$"
    assert "evidence_kind" in check([{**GOOD, "evidence_kind": "guess"}])[0]["message"]


# Old reviews warn but never error.
def test_review_age_warns_only() -> None:
    ctx = Context(report=Report(), review_max_age_days=30, today=datetime.date(2026, 6, 1))
    check_review_age(ctx, "x", "2026-01-01")
    check_review_age(ctx, "y", datetime.date(2026, 5, 20))
    assert not ctx.report.errors
    assert [w["where"] for w in ctx.report.warnings] == ["x"]


# Promotion gates leave the schema valid; any other error makes it invalid.
def test_readiness_levels() -> None:
    assert readiness_level([]) == "promotion_ready"
    assert readiness_level([{"where": "a", "message": "m", "code": "PROMOTION_UNRESOLVED_BINDING"}]) == "schema_valid"
    assert readiness_level([{"where": "a", "message": "bad type"}]) == "invalid"
