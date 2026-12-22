"""Tests for filter_inventory_scope.py."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from filter_inventory_scope import classify, listed_by_allowed, owner_index, node_support, squash


def claim(subject: str, obj: str, source: str) -> dict:
    return {"subject": subject, "object": obj, "evidence_refs": [{"source_id": source}]}


# A out-of-scope owner's system is dropped unless an allowed record lists it or a manual supports it.
def test_scope_filter_rules() -> None:
    apps = [
        {"name": "OrderService", "acronym": "OrderService", "organization": {"ownerCode": "OPS"},
         "integrations": {"applicationDependencies": ["PAYROLL", "Order Viewer (OV)"]}},
        {"name": "HRSVC", "organization": {"ownerCode": "HR"}},
        {"name": "PAYROLL", "organization": {"ownerCode": "FIN"}},
        {"name": "Manual Tool", "organization": {"ownerCode": "LOG"}},
    ]
    inv = "SRC-INVENTORY-LINKS-ORDERSERVICE"
    claims = [claim("resource:HRSVC", "resource:OrderService", inv), claim("resource:PAYROLL", "resource:OrderService", inv),
              claim("resource:ManualTool", "resource:OrderService", inv), claim("resource:ManualTool", "resource:OrderService", "SRC-MANUAL")]
    drop, review = classify(node_support(claims), {}, {"OPS"}, owner_index(apps), listed_by_allowed(apps, {"OPS"}), "SRC-INVENTORY")
    assert list(drop) == ["resource:HRSVC"]
    assert list(review) == ["resource:ManualTool"]
    assert squash("AB-WEB") == "abweb"


# "CODE - Full name" inventory names match a node named after either half.
def test_index_splits_code_and_name() -> None:
    idx = owner_index([{"name": "ABCGTS2 - ABC GTS Services 2", "organization": {"ownerCode": "GEN"}}])
    assert idx[squash("ABCGTSServices2")] == {"GEN"}


# Inventories written with the older field name still resolve to an owner.
def test_older_owner_field_is_still_read() -> None:
    idx = owner_index([{"name": "Old Record", "organization": {"ministryCode": "HR"}}])
    assert idx[squash("Old Record")] == {"HR"}
