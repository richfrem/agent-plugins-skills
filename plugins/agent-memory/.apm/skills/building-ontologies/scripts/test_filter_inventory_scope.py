"""Tests for filter_inventory_scope.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from filter_inventory_scope import classify, listed_by_allowed, ministry_index, node_support, squash


def claim(subject: str, obj: str, source: str) -> dict:
    return {"subject": subject, "object": obj, "evidence_refs": [{"source_id": source}]}


# A foreign-ministry system is dropped unless an allowed record lists it or a manual supports it.
def test_scope_filter_rules() -> None:
    apps = [
        {"name": "CEIS", "acronym": "CEIS", "organization": {"ministryCode": "AG"},
         "integrations": {"applicationDependencies": ["VSBC", "Supreme Court Viewer (SCV)"]}},
        {"name": "CFSWEB", "organization": {"ministryCode": "WLRS"}},
        {"name": "VSBC", "organization": {"ministryCode": "MOTT"}},
        {"name": "Manual Tool", "organization": {"ministryCode": "FOR"}},
    ]
    inv = "SRC-CEIS-APP-INPUTS-INVENTORY-LINKS-CEIS"
    claims = [claim("resource:CFSWEB", "resource:CEIS", inv), claim("resource:VSBC", "resource:CEIS", inv),
              claim("resource:ManualTool", "resource:CEIS", inv), claim("resource:ManualTool", "resource:CEIS", "SRC-MANUAL")]
    drop, review = classify(node_support(claims), {}, {"AG"}, ministry_index(apps), listed_by_allowed(apps, {"AG"}))
    assert list(drop) == ["resource:CFSWEB"]
    assert list(review) == ["resource:ManualTool"]
    assert squash("CF-SWEB") == "cfsweb"


# "CODE - Full name" inventory names match a node named after either half.
def test_index_splits_code_and_name() -> None:
    idx = ministry_index([{"name": "CSNRGTS2 - CSNR GTS Services 2", "organization": {"ministryCode": "NR"}}])
    assert idx[squash("CSNRGTSServices2")] == {"NR"}
