"""
Purpose:
    Tests for `ingest_claims.py`: verbatim excerpt gating, schema checks, atomic
    merge into a knowledge area, duplicate refusal, and dry-run behavior.

Key Input Dependencies:
    - pytest, PyYAML (`requirements.txt`), git binary.
    - ingest_claims.py, assertions.py in this folder.

Usage:
    pytest scripts/test_ingest_claims.py -q

Index:
    _make_fixture                      reference repo plus minimal knowledge area in tmp_path
    _extraction                        build a valid one-claim extraction
    test_verbatim_excerpt_passes       wrapped-line quote verifies
    test_paraphrase_rejected           non-verbatim, long, and bad-schema claims are rejected
    test_merge_appends_and_validates   merge writes records that pass the real validators
    test_merge_is_all_or_nothing       a bad claim leaves area files untouched
    test_duplicate_source_refused      re-ingesting the same file is refused
    test_dry_run_writes_nothing        dry-run reports but does not write
    test_context_files_written         context subcommand writes worker context files
    test_summary_required_and_bounded  missing, short and long summaries are rejected
    test_summary_stored_on_source      merge stores summary; validators accept it
    test_set_summary_backfills_existing_source  backfill adds a summary once
    test_blank_summary_flagged_by_validator  validator checks optional summary
    test_non_git_source_needs_revision  converted PDF text works with --revision, kind and locator
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import assertions as asn
import ingest_claims as ic

DOC = "# App Gateway\n\nApplication Gateway must use\nWAF_v2 in Prevention mode.\n"
QUOTE = "Application Gateway must use WAF_v2 in Prevention mode."
SUMMARY = "Page defining the Application Gateway rule: WAF_v2 SKU in Prevention mode is mandatory for every gateway."


# Create a one-file reference repo and a minimal knowledge area.
def _make_fixture(tmp_path: Path) -> tuple[Path, Path]:
    """Return (repo_root, manifest_path)."""
    repo = tmp_path / "ref-repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "appgw.md").write_text(DOC, encoding="utf-8")
    for cmd in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(repo), *cmd], check=True, capture_output=True)
    area = tmp_path / "area"
    area.mkdir()
    (area / "ontology-area.yaml").write_text(yaml.safe_dump({
        "schema_version": 1, "id": "t", "title": "T",
        "paths": {"ontology": "ontology.yaml", "sources": "sources.yaml",
                  "assertions": "assertions.json", "graph": "outputs/g.json"},
    }), encoding="utf-8")
    (area / "ontology.yaml").write_text(yaml.safe_dump({
        "competency_questions": [{"id": "CQ1", "question": "q"}],
    }), encoding="utf-8")
    (area / "sources.yaml").write_text("sources:\n", encoding="utf-8")
    (area / "assertions.json").write_text('{"assertions": []}\n', encoding="utf-8")
    return repo, area / "ontology-area.yaml"


# Build a valid extraction with one claim.
def _extraction(**overrides: object) -> dict:
    """Return a valid extraction; keyword overrides patch the first claim."""
    claim = {
        "heading": "App Gateway", "subject": "policy:AppGwWafPrevention",
        "relationship": "constrains", "object": "resource:AzureApplicationGateway",
        "authority_role": "policy", "cq_ids": ["CQ1"], "excerpt": QUOTE,
    }
    claim.update(overrides)
    return {"path": "docs/appgw.md", "title": "App Gateway", "summary": SUMMARY, "claims": [claim]}


def test_verbatim_excerpt_passes(tmp_path: Path) -> None:
    """A quote spanning a wrapped line verifies after whitespace normalisation."""
    repo, _ = _make_fixture(tmp_path)
    assert ic.verify_extraction(_extraction(), repo, {"CQ1"}) == []


def test_paraphrase_rejected(tmp_path: Path) -> None:
    """Paraphrase, over-long quote, bad relationship and bad node ID all fail."""
    repo, _ = _make_fixture(tmp_path)
    assert any("verbatim" in p for p in ic.verify_extraction(_extraction(excerpt="AppGW needs WAF"), repo, {"CQ1"}))
    assert any("max" in p for p in ic.verify_extraction(_extraction(excerpt="x" * 181), repo, {"CQ1"}))
    assert any("relationship" in p for p in ic.verify_extraction(_extraction(relationship="likes"), repo, {"CQ1"}))
    assert any("type:Name" in p for p in ic.verify_extraction(_extraction(subject="AppGw"), repo, {"CQ1"}))
    assert any("cq_ids" in p for p in ic.verify_extraction(_extraction(cq_ids=["CQ9"]), repo, {"CQ1"}))
    same = _extraction(object="policy:AppGwWafPrevention")
    assert any("same node" in p for p in ic.verify_extraction(same, repo, {"CQ1"}))


def test_merge_appends_and_validates(tmp_path: Path) -> None:
    """Merged files pass the real source and assertion validators."""
    repo, manifest = _make_fixture(tmp_path)
    result = ic.merge_extraction(manifest, repo, _extraction(), "T", "public", dry_run=False)
    assert result["ok"] and result["assertions"] == 1
    area = manifest.parent
    sources, assertions, errors = asn.load_and_validate_assertions(area / "sources.yaml", area / "assertions.json")
    assert errors == [] and "SRC-T-APPGW" in sources and assertions[0]["id"] == "ASN-T-APPGW-01"
    assert assertions[0]["evidence_refs"][0]["revision"] == sources["SRC-T-APPGW"]["revision"]


def test_merge_is_all_or_nothing(tmp_path: Path) -> None:
    """A single bad claim means no source and no assertion is written."""
    repo, manifest = _make_fixture(tmp_path)
    bad = _extraction()
    bad["claims"].append({**bad["claims"][0], "excerpt": "invented sentence"})
    result = ic.merge_extraction(manifest, repo, bad, "T", "public", dry_run=False)
    assert not result["ok"]
    assert json.loads((manifest.parent / "assertions.json").read_text())["assertions"] == []
    assert yaml.safe_load((manifest.parent / "sources.yaml").read_text())["sources"] is None


def test_duplicate_source_refused(tmp_path: Path) -> None:
    """Ingesting the same file twice is refused instead of duplicating IDs."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    again = ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)
    assert not again["ok"] and "already exists" in again["problems"][0]


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    """Dry-run reports new nodes but leaves the files empty."""
    repo, manifest = _make_fixture(tmp_path)
    result = ic.merge_extraction(manifest, repo, _extraction(), "T", "public", dry_run=True)
    assert result["ok"] and "resource:AzureApplicationGateway" in result["new_nodes"]
    assert json.loads((manifest.parent / "assertions.json").read_text())["assertions"] == []


def test_context_files_written(tmp_path: Path) -> None:
    """`context` writes CQ and node-ID files that workers read before extracting."""
    repo, manifest = _make_fixture(tmp_path)
    ic.merge_extraction(manifest, repo, _extraction(), "T", "public", dry_run=False)
    graph = manifest.parent / "outputs" / "g.json"
    graph.parent.mkdir()
    graph.write_text(json.dumps({"nodes": [{"id": "resource:A"}, {"id": "source:S"}]}), encoding="utf-8")
    counts = ic.write_context(manifest, tmp_path / "ctx")
    assert counts == {"nodes": 1, "cqs": 1}
    assert (tmp_path / "ctx" / "node_ids.txt").read_text().split() == ["resource:A"]


def test_summary_required_and_bounded(tmp_path: Path) -> None:
    """A worker output without a usable summary is rejected."""
    repo, _ = _make_fixture(tmp_path)
    for bad in (None, "", "too short", "x" * 1300):
        ext = _extraction()
        ext["summary"] = bad
        assert any("summary" in p for p in ic.verify_extraction(ext, repo, {"CQ1"}))


def test_summary_stored_on_source(tmp_path: Path) -> None:
    """Merge stores the summary on the source record and validators accept it."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    area = manifest.parent
    sources, _asn, errors = asn.load_and_validate_assertions(area / "sources.yaml", area / "assertions.json")
    assert errors == [] and sources["SRC-T-APPGW"]["summary"] == SUMMARY


def test_set_summary_backfills_existing_source(tmp_path: Path) -> None:
    """`set_summary` adds a summary to a merged source once, leaving other fields intact."""
    repo, manifest = _make_fixture(tmp_path)
    ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)
    text = re.sub(r"^  summary:.*\n", "", (manifest.parent / "sources.yaml").read_text(), flags=re.M)
    (manifest.parent / "sources.yaml").write_text(text, encoding="utf-8")
    payload = {"path": "docs/appgw.md", "summary": SUMMARY}
    assert ic.set_summary(manifest, repo, payload, "T")["ok"]
    assert not ic.set_summary(manifest, repo, payload, "T")["ok"]
    sources, _asn, errors = asn.load_and_validate_assertions(
        manifest.parent / "sources.yaml", manifest.parent / "assertions.json")
    assert errors == [] and sources["SRC-T-APPGW"]["summary"] == SUMMARY and sources["SRC-T-APPGW"]["revision"]


def test_blank_summary_flagged_by_validator() -> None:
    """The source validator flags a present-but-blank summary and accepts absence."""
    doc = {"sources": [
        {"id": "S1", "kind": "doc", "locator": "a", "revision": "r", "export_classification": "public", "summary": "  "},
        {"id": "S2", "kind": "doc", "locator": "a", "revision": "r", "export_classification": "public"},
    ]}
    _by_id, errors = asn.validate_sources(doc)
    assert [e["where"] for e in errors] == ["sources[0] (S1)"]


def test_non_git_source_needs_revision(tmp_path: Path) -> None:
    """A converted PDF (not a Git repo) merges with an explicit revision, kind and original locator."""
    _repo, manifest = _make_fixture(tmp_path)
    folder = tmp_path / "converted"
    (folder / "docs").mkdir(parents=True)
    (folder / "docs" / "appgw.md").write_text(DOC, encoding="utf-8")
    ext = _extraction()
    ext["locator"] = "AppGw-Standard-v3.pdf"
    refused = ic.merge_extraction(manifest, folder, ext, "T", "internal", False)
    assert not refused["ok"] and "--revision" in refused["problems"][0]
    assert not ic.merge_extraction(manifest, folder, ext, "T", "internal", False, "2026-12-06", "nonsense")["ok"]
    assert ic.merge_extraction(manifest, folder, ext, "T", "internal", False, "2026-12-06", "pdf")["ok"]
    area = manifest.parent
    sources, _asn, errors = asn.load_and_validate_assertions(area / "sources.yaml", area / "assertions.json")
    src = sources["SRC-T-APPGW"]
    assert errors == [] and src["kind"] == "pdf" and src["locator"] == "AppGw-Standard-v3.pdf"
    assert src["revision"] == "2026-12-06"
