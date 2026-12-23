"""
Purpose:
    Tests for `ingest_claims.py`: verbatim excerpt gating, schema checks, atomic
    merge into a knowledge area, duplicate refusal, and dry-run behavior.

Key Input Dependencies:
    - pytest, PyYAML (`requirements.txt`), git binary.
    - ingest_claims.py, assertions.py in the skills' `scripts/` folders.

Usage:
    pytest tests/test_ingest_claims.py -q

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
    test_render_review_prompt            review prompt needs an extraction and writes outside the wave
    test_render_prompt_fills_fields      render-prompt writes a prompt with no unresolved placeholders
    test_twins_found_across_extractions  parallel workers minting the same concept twice are grouped
    test_rename_applies_map_and_drops_self_edges  canonical rename rewrites files and removes self-edges
    test_twins_catch_inserted_word       CollectHubOutputs and CollectHubTerraformOutputs are grouped
    test_claims_added_to_registered_source  --source-id appends, keeps the registry, refuses a changed or wrong file
    test_check_quotes_reports_changed_text  exact, formatting-only and missing quotes are told apart
    test_rename_leaves_unrelated_duplicates_alone  existing duplicates keep their own IDs
    test_rename_in_assertions_keeps_format  area-level rename changes only the renamed lines
    test_relative_repo_root_keeps_repo_name  `..` as the repo root never ends up in a saved path
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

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
                  "assertions": "assertions.json", "graph": "report/g.json"},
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


def test_area_context_accepts_scoped_competency_question_ids(tmp_path: Path) -> None:
    """Project-specific CQ identifiers remain valid extraction context."""
    _repo, manifest = _make_fixture(tmp_path)
    ontology = manifest.parent / "ontology.yaml"
    ontology.write_text(
        yaml.safe_dump({"competency_questions": [{"id": "CQ-JUSTIN-003", "question": "q"}]}),
        encoding="utf-8",
    )
    _paths, cqs, _nodes, _sources = ic._area_context(manifest)
    assert cqs == {"CQ-JUSTIN-003"}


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
    graph = manifest.parent / "report" / "g.json"
    graph.parent.mkdir()
    graph.write_text(json.dumps({"nodes": [{"id": "resource:A"}, {"id": "source:S"}]}), encoding="utf-8")
    counts = ic.write_context(manifest, tmp_path / "ctx")
    assert counts == {"nodes": 1, "cqs": 1}
    assert (tmp_path / "ctx" / "node_ids.txt").read_text() == "resource:A\t0\n"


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


def _write_extraction(folder: Path, name: str, subject: str, obj: str) -> None:
    """Write a one-claim extraction JSON used by the twin and rename tests."""
    payload = _extraction(subject=subject, object=obj)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")


def test_render_review_prompt(tmp_path: Path) -> None:
    """`render-prompt --review` needs an extraction and keeps its output out of the wave's JSON files."""
    (repo, _), scratch = _make_fixture(tmp_path), tmp_path / "scratch"
    with pytest.raises(ValueError, match="no extraction to review"):
        ic.render_prompt(repo, "docs/appgw.md", scratch, review=True)
    extraction_prompt = ic.render_prompt(repo, "docs/appgw.md", scratch)
    slug = extraction_prompt.stem
    (scratch / f"{slug}.json").write_text("{}", encoding="utf-8")
    out = ic.render_prompt(repo, "docs/appgw.md", scratch, review=True)
    text = out.read_text(encoding="utf-8")
    assert out != extraction_prompt and "{{" not in text
    # The template joins with "/", so compare with one separator style.
    assert (scratch / "reviews" / f"{slug}.json").as_posix() in text.replace(chr(92), "/")
    assert "relationship-labels.md" in text and "read-only" in text
    assert (scratch / "reviews").is_dir()
    assert [p.name for p in scratch.glob("*.json")] == [f"{slug}.json"]
    args = ["render-prompt", "--review", "--repo-root", str(repo), "--path", "docs/other.md", "--scratch-dir", str(scratch)]
    assert ic.main(args) == 2


def test_render_prompt_fills_fields(tmp_path: Path) -> None:
    """`render-prompt` resolves every placeholder and names the file and output path."""
    repo, _ = _make_fixture(tmp_path)
    out = ic.render_prompt(repo, "docs/appgw.md", tmp_path / "scratch")
    text = out.read_text(encoding="utf-8")
    assert "{{" not in text
    # The template joins with "/", so compare with one separator style.
    normalised = text.replace(chr(92), "/")
    assert (repo / "docs/appgw.md").as_posix() in normalised and (tmp_path / "scratch").as_posix() in normalised
    assert out.parent.name == "prompts" and out.suffix == ".txt"
    assert "NOT a closed set" in text


def test_twins_found_across_extractions(tmp_path: Path) -> None:
    """Spelling and type variants minted by parallel workers fall into one group."""
    _, manifest = _make_fixture(tmp_path)
    folder = tmp_path / "wave"
    _write_extraction(folder, "a", "resource:PIIRedactionService", "resource:AzureAPIM")
    _write_extraction(folder, "b", "capability:PiiRedactionService", "resource:AzureAPIM")
    _write_extraction(folder, "c", "resource:Unrelated", "resource:AzureAPIM")
    groups = ic.find_twins(manifest, folder)
    assert ["capability:PiiRedactionService", "resource:PIIRedactionService"] in groups
    assert all("resource:Unrelated" not in g for g in groups)


def test_rename_applies_map_and_drops_self_edges(tmp_path: Path) -> None:
    """Renaming twins to one ID rewrites files and removes claims that become self-edges."""
    folder = tmp_path / "wave"
    _write_extraction(folder, "a", "resource:Old", "resource:Canon")
    _write_extraction(folder, "b", "resource:Other", "resource:AzureAPIM")
    result = ic.rename_nodes(folder, {"resource:Old": "resource:Canon"})
    assert result == {"files_changed": 1, "claims_dropped": 1}
    assert json.loads((folder / "a.json").read_text())["claims"] == []
    assert json.loads((folder / "b.json").read_text())["claims"][0]["subject"] == "resource:Other"


def test_twins_catch_inserted_word(tmp_path: Path) -> None:
    """A name with one extra word is grouped with its shorter twin."""
    _, manifest = _make_fixture(tmp_path)
    folder = tmp_path / "wave"
    _write_extraction(folder, "a", "capability:CollectHubOutputs", "resource:AzureAPIM")
    _write_extraction(folder, "b", "capability:CollectHubTerraformOutputs", "resource:AzureAPIM")
    assert ["capability:CollectHubOutputs", "capability:CollectHubTerraformOutputs"] in ic.find_twins(manifest, folder)


def test_rename_in_assertions_keeps_format(tmp_path: Path) -> None:
    """Area-level rename rewrites IDs, drops self-edges, and keeps the file's JSON format."""
    repo, manifest = _make_fixture(tmp_path)
    ic.merge_extraction(manifest, repo, _extraction(subject="policy:Old"), "T", "public", dry_run=False)
    path = manifest.parent / "assertions.json"
    before = path.read_text(encoding="utf-8")
    result = ic.rename_in_assertions(path, {"policy:Old": "policy:Canon"})
    after = path.read_text(encoding="utf-8")
    assert result == {"ids_renamed": 1, "assertions_dropped": 0}
    assert after == before.replace("policy:Old", "policy:Canon")
    selfie = ic.rename_in_assertions(path, {"policy:Canon": "resource:AzureApplicationGateway"})
    assert selfie["assertions_dropped"] == 1


def test_short_id_clash_uses_full_path_id(tmp_path: Path) -> None:
    """`docs/appgw.md` and `appgw.md` share a short ID; the second gets a full-path ID and both validate."""
    repo, manifest = _make_fixture(tmp_path)
    (repo / "appgw.md").write_text((repo / "docs" / "appgw.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    other = {**_extraction(), "path": "appgw.md"}
    result = ic.merge_extraction(manifest, repo, other, "T", "public", False)
    assert result["ok"] and result["source_id"] == "SRC-T-APPGW-MD"
    area = manifest.parent
    _s, assertions, errors = asn.load_and_validate_assertions(area / "sources.yaml", area / "assertions.json")
    assert errors == [] and len({a["id"] for a in assertions}) == 2
    # Re-ingesting either file is still refused, and set-summary finds the right record for each.
    assert not ic.merge_extraction(manifest, repo, other, "T", "public", False)["ok"]
    summary = ic.set_summary(manifest, repo, {"path": "appgw.md", "summary": SUMMARY}, "T")
    assert "SRC-T-APPGW-MD" in summary["problems"][0]  # resolved to the full-path source, which already has a summary


def test_pre_extract_terraform_and_verify(tmp_path: Path) -> None:
    """Deterministic IaC pre-extraction emits verbatim excerpts that pass verify_extraction."""
    import extract_iac

    repo = tmp_path / "repo"
    (repo / "infra").mkdir(parents=True)
    tf = repo / "infra" / "main.tf"
    tf.write_text(
        'resource "azurerm_application_gateway" "appgw" {\n'
        '  name = "demo-appgw"\n'
        '}\n',
        encoding="utf-8",
    )
    payload = extract_iac.pre_extract_structured(repo, "infra/main.tf", cq_ids=["CQ1"])
    assert payload["claims"]
    assert payload["claims"][0]["established_by"] == "parser"
    assert payload["claims"][0]["confidence"] == "EXTRACTED"
    assert ic.verify_extraction(payload, repo, {"CQ1"}) == []


def test_alias_replacement_and_twin_gate_on_merge(tmp_path: Path) -> None:
    """aliases.json rewrites exact aliases on merge, and exact-key twins block unless --allow-twins."""
    repo, manifest = _make_fixture(tmp_path)
    (manifest.parent / "aliases.json").write_text(
        json.dumps({"resource:AzureApplicationGateway": [{"predicate": "exact", "literal_form": "resource:AppGw"}]}),
        encoding="utf-8",
    )
    first = _extraction(subject="resource:AppGw", object="policy:AppGwWafPrevention", excerpt="Application Gateway must use")
    first["claims"][0]["established_by"] = "parser"
    first["claims"][0]["confidence"] = "EXTRACTED"
    res1 = ic.merge_extraction(manifest, repo, first, "T", "public", dry_run=False)
    assert res1["ok"]
    assertions = json.loads((manifest.parent / "assertions.json").read_text(encoding="utf-8"))["assertions"]
    assert assertions[0]["subject"] == "resource:AzureApplicationGateway"
    assert assertions[0]["established_by"] == "parser"
    assert assertions[0]["confidence"] == "EXTRACTED"
    assert assertions[0]["evidence_refs"][0]["line_start"] == 3

    # Add a second file whose node key collides with existing resource:AzureApplicationGateway.
    (repo / "docs" / "appgw2.md").write_text((repo / "docs" / "appgw.md").read_text(encoding="utf-8"), encoding="utf-8")
    twin_ext = {**_extraction(subject="resource:Azure_Application_Gateway", object="policy:AppGwWafPrevention"), "path": "docs/appgw2.md"}
    blocked = ic.merge_extraction(manifest, repo, twin_ext, "T", "public", dry_run=False)
    assert not blocked["ok"]
    assert any("twin" in p.lower() for p in blocked["problems"])
    allowed = ic.merge_extraction(manifest, repo, twin_ext, "T", "public", dry_run=False, allow_twins=True)
    assert allowed["ok"]


# Agents may propose claims, never human decisions.
@pytest.mark.parametrize("field, value", [("authority_role", "human_override"), ("established_by", "human_authored")])
def test_extraction_cannot_claim_a_human_decision(tmp_path: Path, field: str, value: str) -> None:
    """verify rejects an extraction that marks a claim as decided by a person."""
    (tmp_path / "a.md").write_text("Orders need payment.", encoding="utf-8")
    claim = {"subject": "policy:Pay", "relationship": "constrains", "object": "entity:Order",
             "authority_role": "policy", "cq_ids": ["CQ1"], "excerpt": "Orders need payment."}
    extraction = {"path": "a.md", "summary": "A short invented file that says orders need payment before they are shipped.", "claims": [claim]}
    assert ic.verify_extraction(extraction, tmp_path, {"CQ1"}) == []
    claim[field] = value
    assert any("human decision" in p for p in ic.verify_extraction(extraction, tmp_path, {"CQ1"}))


def test_claims_added_to_registered_source(tmp_path: Path) -> None:
    """A later claim joins the same source under its revision; a wrong or changed file is refused."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    sources = manifest.parent / "sources.yaml"
    before = sources.read_text(encoding="utf-8")
    row = yaml.safe_load(before)["sources"][0]
    extraction = _extraction()
    extraction["claims"][0] |= {"label": "A label", "description": "A description."}

    def add(source_id: str) -> dict:
        return ic.merge_extraction(manifest, repo, extraction, "T", "public", False, attach_to=source_id)

    assert add(row["id"])["ok"]
    assert sources.read_text(encoding="utf-8") == before
    claims = json.loads((manifest.parent / "assertions.json").read_text(encoding="utf-8"))["assertions"]
    assert len({c["id"] for c in claims}) == len(claims) == 2
    assert claims[1]["label"] == "A label"
    assert (claims[1]["evidence_refs"][0]["source_id"], claims[1]["evidence_refs"][0]["revision"]) == (row["id"], row["revision"])
    assert "not registered" in add("SRC-NONE")["problems"][0]
    sources.write_text(before.replace(row["locator"], "docs/other.md"), encoding="utf-8")
    assert "not docs/appgw.md" in add(row["id"])["problems"][0]
    sources.write_text(before, encoding="utf-8")
    (repo / "docs" / "appgw.md").write_text(DOC + "\nMore.\n", encoding="utf-8")
    assert "changed after revision" in add(row["id"])["problems"][0]


def test_check_quotes_reports_changed_text(tmp_path: Path) -> None:
    """Exact, formatting-only and missing quotes are told apart, and nothing is written."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    doc = repo / "docs" / "appgw.md"
    assert ic.check_quotes(manifest, repo) == {
        "ok": True, "exact": 1, "formatting_only": [], "not_found": [], "source_not_readable": [], "source_elsewhere": []}
    doc.write_text(DOC.replace("WAF_v2", "`WAF_v2`"), encoding="utf-8")
    assert len(ic.check_quotes(manifest, repo)["formatting_only"]) == 1
    doc.write_text("# Gone\n", encoding="utf-8")
    assert len(ic.check_quotes(manifest, repo)["not_found"]) == 1
    doc.unlink()
    assert len(ic.check_quotes(manifest, repo)["source_not_readable"]) == 1


def test_rename_leaves_unrelated_duplicates_alone(tmp_path: Path) -> None:
    """Claims that already shared a link keep their IDs; only claims the rename touched are merged."""
    def claim(aid: str, subject: str) -> dict:
        return {"id": aid, "subject": subject, "relationship": "requires", "object": "resource:B", "authority_role": "policy"}

    path = tmp_path / "assertions.json"
    path.write_text(json.dumps({"assertions": [
        claim("A1", "resource:A"), claim("A2", "resource:A"), claim("A3", "resource:C"), claim("A4", "resource:Old"),
    ]}), encoding="utf-8")
    ic.rename_in_assertions(path, {"resource:Old": "resource:C"})
    assert [c["id"] for c in json.loads(path.read_text(encoding="utf-8"))["assertions"]] == ["A1", "A2", "A3"]


def test_relative_repo_root_keeps_repo_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A repo root given as `..` saves the folder's real name, so the file can be opened again."""
    repo, manifest = _make_fixture(tmp_path)
    monkeypatch.chdir(repo / "docs")
    assert ic.merge_extraction(manifest, Path(".."), _extraction(), "T", "public", False)["ok"]
    row = yaml.safe_load((manifest.parent / "sources.yaml").read_text(encoding="utf-8"))["sources"][0]
    assert row["locator"] == f"{repo.name}/docs/appgw.md"
    assert ic.check_quotes(manifest, Path(".."))["ok"]


def test_worktree_uses_the_repository_name(tmp_path: Path) -> None:
    """Claims merged in the main checkout keep their quotes in a worktree whose folder has another name."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    tree = tmp_path / "other-name"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(tree)], check=True, capture_output=True)
    assert ic.repository_name(tree) == ic.repository_name(repo) == "ref-repo"
    assert ic.repository_name(tree / "docs") == "docs"
    assert ic.check_quotes(manifest, tree)["exact"] == 1


def test_other_repositories_are_not_missing_files(tmp_path: Path) -> None:
    """A source in another repository or on the web is reported apart from a file that has gone."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    sources = manifest.parent / "sources.yaml"
    mine = sources.read_text(encoding="utf-8")
    for locator, key in (("ref-repo/docs/appgw.md#L1-L5", None), ("ref-repo/docs/gone.md", "source_not_readable"),
                         ("https://example.org/a", "source_elsewhere"), ("other/docs/a.md", "source_elsewhere")):
        sources.write_text(mine.replace("ref-repo/docs/appgw.md", locator), encoding="utf-8")
        found = ic.check_quotes(manifest, repo)
        assert (found["exact"] == 1) == (key is None)
        assert key is None or len(found[key]) == 1
        assert found["ok"] == (key != "source_not_readable")


def _write_graph(manifest: Path, *names: str) -> None:
    """Write an exported graph that holds these names."""
    graph = manifest.parent / "report" / "g.json"
    graph.parent.mkdir(exist_ok=True)
    graph.write_text(json.dumps({"nodes": [{"id": name} for name in names], "edges": []}), encoding="utf-8")


def test_twins_show_only_groups_with_a_new_name(tmp_path: Path) -> None:
    """Old look-alikes in the area are left out unless all groups are asked for."""
    repo, manifest = _make_fixture(tmp_path)
    old = _extraction(subject="resource:ReturnsRegister", object="resource:ReturnsRegisters")
    assert ic.merge_extraction(manifest, repo, old, "T", "public", False, allow_twins=True)["ok"]
    _write_graph(manifest, old["claims"][0]["subject"], old["claims"][0]["object"])
    folder = tmp_path / "wave"
    _write_extraction(folder, "a", "resource:Unrelated", "resource:AzureAPIM")
    pair = ["resource:ReturnsRegister", "resource:ReturnsRegisters"]
    assert ic.find_twins(manifest, folder) == []
    assert ic.find_twins(manifest, folder, everything=True) == [pair]


def test_rename_moves_descriptions_and_stops_on_a_broken_file(tmp_path: Path) -> None:
    """Descriptions follow the new name, and one broken file means nothing is changed."""
    folder = tmp_path / "wave"
    _write_extraction(folder, "a", "resource:Old", "resource:AzureAPIM")
    first = folder / "a.json"
    data = json.loads(first.read_text(encoding="utf-8")) | {"concept_summaries": {"resource:Old": "A thing."}}
    first.write_text(json.dumps(data), encoding="utf-8")
    (folder / "b.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="b.json is not valid JSON"):
        ic.rename_nodes(folder, {"resource:Old": "resource:New"})
    assert json.loads(first.read_text(encoding="utf-8")) == data
    (folder / "b.json").unlink()
    ic.rename_nodes(folder, {"resource:Old": "resource:New"})
    assert json.loads(first.read_text(encoding="utf-8"))["concept_summaries"] == {"resource:New": "A thing."}


def test_name_list_shows_use_and_new_sources_are_internal(tmp_path: Path) -> None:
    """Workers can see which name is used most, and nothing is registered as public by accident."""
    repo, manifest = _make_fixture(tmp_path)
    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "public", False)["ok"]
    _write_graph(manifest, "resource:AzureApplicationGateway")
    ic.write_context(manifest, tmp_path / "ctx")
    assert "resource:AzureApplicationGateway\t1\n" in (tmp_path / "ctx" / "node_ids.txt").read_text(encoding="utf-8")
    args = ["merge", "--repo-root", "r", "--extraction", "e", "--manifest", "m", "--id-prefix", "T"]
    assert ic._parser().parse_args(args).classification == "internal"


def test_merge_records_when_a_file_was_read_and_checked(tmp_path: Path) -> None:
    """Dates and reader are kept, on new sources and on later additions; unchecked stays blank."""
    repo, manifest = _make_fixture(tmp_path)
    sources = manifest.parent / "sources.yaml"
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    first = ic.merge_extraction(manifest, repo, {**_extraction(), "read_by": "small model"}, "T", "internal", False)
    assert first["ok"], first
    row = yaml.safe_load(sources.read_text(encoding="utf-8"))["sources"][-1]
    assert row["read_on"] and row["read_by"] == "small model" and "checked_on" not in row
    before = sources.read_text(encoding="utf-8")
    stamped = ic._stamp_source(before, row["id"], {"checked_on": "2026-01-31"})
    after = yaml.safe_load(stamped)["sources"]
    assert after[-1]["checked_on"] == "2026-01-31" and after[-1]["read_by"] == "small model"
    assert after[:-1] == yaml.safe_load(before)["sources"][:-1]


def test_a_file_with_no_claims_is_recorded_as_read(tmp_path: Path) -> None:
    """It gets a source entry, so it is not read again."""
    repo, manifest = _make_fixture(tmp_path)
    empty = {**_extraction(), "claims": []}
    assert ic.merge_extraction(manifest, repo, empty, "T", "internal", False)["ok"]
    assert yaml.safe_load((manifest.parent / "sources.yaml").read_text(encoding="utf-8"))["sources"][-1]["read_on"]


def test_confirm_moves_a_source_only_while_its_quotes_hold(tmp_path: Path) -> None:
    """A harmless edit is recorded without rereading; a removed quote is named; a diff prompt holds new lines."""
    repo, manifest = _make_fixture(tmp_path)

    def commit() -> None:
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "c"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True)

    assert ic.merge_extraction(manifest, repo, _extraction(), "T", "internal", False)["ok"]
    source = yaml.safe_load((manifest.parent / "sources.yaml").read_text(encoding="utf-8"))["sources"][-1]["id"]
    doc = repo / "docs" / "appgw.md"
    doc.write_text(doc.read_text(encoding="utf-8") + "\nA new line.\n", encoding="utf-8")
    assert "uncommitted" in ic.confirm_source(manifest, repo, source)["problems"][0]
    commit()
    assert "+A new line." in ic.changes_note(manifest, repo, source, "docs/appgw.md")
    done = ic.confirm_source(manifest, repo, source, checked=True)
    assert done["ok"] and done["checked_on"], done
    with pytest.raises(ValueError, match="no changes"):
        ic.changes_note(manifest, repo, source, "docs/appgw.md")
    doc.write_text("Nothing left.\n", encoding="utf-8")
    commit()
    assert "quotes no longer" in ic.confirm_source(manifest, repo, source)["problems"][0]
