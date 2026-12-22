"""Tests for apply_domains.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from apply_domains import PREFIX, assign, build, main, words_of

DOMAINS = [
    {"id": "domain:Shipping", "label": "Shipping", "definition": "Moving goods.", "words": ["carrier", "shipment"], "exclude_ids": ["policy:CarrierAudit"]},
    {"id": "domain:Billing", "label": "Billing", "definition": "Charging customers.", "words": ["invoice"], "ids": ["resource:LedgerExport"]},
]


def claim(cid: str, sub: str, obj: str) -> dict:
    return {"id": cid, "cq_ids": ["CQ2"], "subject": sub, "relationship": "requires", "object": obj,
            "evidence_refs": [{"source_id": "SRC-X", "revision": "1", "excerpt": f"{sub} text"}],
            "established_by": "parser", "authority_role": "configuration"}


# Names split into lower-case words, keeping acronyms whole.
def test_words_of() -> None:
    assert words_of("resource:CarrierAPIGateway") == {"carrier", "api", "gateway"}


# The first matching domain wins, listed ids match, excluded ids and non-matches stay out.
def test_assign_order_ids_and_exclusions() -> None:
    assert assign("resource:CarrierInvoice", DOMAINS) == "domain:Shipping"
    assert assign("resource:LedgerExport", DOMAINS) == "domain:Billing"
    assert assign("policy:CarrierAudit", DOMAINS) is None
    assert assign("capability:Unrelated", DOMAINS) is None


# Claims reuse the member's own evidence, are inferred, and unmatched concepts are reported.
def test_build_reuses_evidence_and_reports_gaps() -> None:
    claims = [claim("A1", "resource:CarrierInvoice", "capability:Unrelated"), claim("A2", "resource:Other", "resource:LedgerExport")]
    new, report = build(claims, DOMAINS, ("resource", "capability", "policy"))
    by_sub = {c["subject"]: c for c in new}
    assert by_sub["resource:CarrierInvoice"]["object"] == "domain:Shipping"
    assert by_sub["resource:LedgerExport"]["object"] == "domain:Billing"
    assert by_sub["resource:LedgerExport"]["confidence"] == "INFERRED" and by_sub["resource:LedgerExport"]["established_by"] == "agent_proposed"
    assert by_sub["resource:LedgerExport"]["evidence_refs"][0]["excerpt"] == "resource:Other text"
    assert report["unassigned"] == 2


# Rerunning replaces the earlier generated claims instead of stacking duplicates, and writes definitions and titles.
def test_rerun_is_idempotent(tmp_path: Path) -> None:
    (tmp_path / "assertions.json").write_text(json.dumps({"schema_version": "1.0.0", "assertions": [claim("A1", "resource:CarrierInvoice", "resource:Other")]}))
    spec = tmp_path / "domains.json"
    spec.write_text(json.dumps({"domains": DOMAINS}))
    assert main(["--area-dir", str(tmp_path), "--domains", str(spec)]) == 0
    assert main(["--area-dir", str(tmp_path), "--domains", str(spec)]) == 0
    claims = json.loads((tmp_path / "assertions.json").read_text())["assertions"]
    assert sum(1 for c in claims if c["id"].startswith(PREFIX)) == 1
    assert json.loads((tmp_path / "titles.json").read_text())["domain:Billing"] == "Billing"
    assert "Moving goods." == json.loads((tmp_path / "concept_descriptions.json").read_text())["domain:Shipping"]


# A domain without a definition or `domain:` id is refused.
def test_bad_domain_refused(tmp_path: Path) -> None:
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": []}))
    spec = tmp_path / "d.json"
    spec.write_text(json.dumps({"domains": [{"id": "Shipping", "words": ["x"]}]}))
    assert main(["--area-dir", str(tmp_path), "--domains", str(spec)]) == 2
