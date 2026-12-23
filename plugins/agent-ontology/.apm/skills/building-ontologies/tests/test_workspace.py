"""
Purpose:
    Tests for named knowledge-area workspace setup, Git-ignored discovery,
    out-of-root pointer lookup, status reporting, and source revision impact
    detection in `scripts/workspace.py`.

Key Input Dependencies:
    - workspace.py in the skills' `scripts/` folders.
    - PyYAML (`requirements.txt`), pytest, and git.

Usage:
    python3 -m pytest tests/test_workspace.py -q

Index:
    _init_git_repo                     create a temp git repo with .gitignore
    _run_ws                            invoke workspace.py via subprocess
    test_init_expect_ignored_enforced  verify git check-ignore gate on init
    test_locate_inside_git_ignored_dir locate area by title/id inside temp/
    test_locate_via_out_of_root_pointer locate out-of-root area via local pointer
    test_init_preserves_existing_manifest init preserves custom paths and rejects conflicts
    test_locate_prefers_id_and_flags_ambiguity exact ID beats title; duplicate IDs return ambiguous
    test_init_seeds_empty_companions   init creates mergeable files and keeps existing ones
    test_compare_sources               changed, unchanged, unknown and never-read files
    test_status_and_check_revision     detect affected assertions preserving prior review
"""

import json
import subprocess
import sys
from pathlib import Path
import yaml

WORKSPACE_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "workspace.py"


# Initialize a temporary git repository ignoring `temp/`.
def _init_git_repo(repo: Path) -> None:
    """Create a minimal git repo with `temp/` and `.agent/` in .gitignore."""
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".gitignore").write_text("temp/\n.agent/\n", encoding="utf-8")


# Run workspace.py in a subprocess and return (exit_code, parsed_json).
def _run_ws(*args: str) -> tuple[int, dict]:
    """Invoke workspace.py CLI and decode its JSON stdout."""
    proc = subprocess.run(
        [sys.executable, str(WORKSPACE_SCRIPT), *args],
        capture_output=True,
        text=True,
    )
    return proc.returncode, json.loads(proc.stdout)


# Verify `--expect-ignored` succeeds for ignored paths and fails for tracked paths.
def test_init_expect_ignored_enforced(tmp_path: Path) -> None:
    """Reject non-ignored root when --expect-ignored is requested; accept temp/."""
    _init_git_repo(tmp_path)
    rc_bad, data_bad = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "doc-val", "--title", "Document validation",
        "--root", "docs/doc-val", "--expect-ignored",
    )
    assert rc_bad == 1
    assert "not Git-ignored" in data_bad["error"]

    rc_ok, data_ok = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "doc-val", "--title", "Document validation",
        "--root", "temp/knowledge-area-doc-val", "--expect-ignored",
    )
    assert rc_ok == 0
    assert data_ok["git_ignored"] is True
    assert data_ok["pointer_registered"] is False


# Locate a knowledge area by title or id even when its entire folder is Git-ignored.
def test_locate_inside_git_ignored_dir(tmp_path: Path) -> None:
    """Find manifest inside ignored temp/ by both title and id."""
    _init_git_repo(tmp_path)
    rc, _ = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "document-validation", "--title", "Document validation",
        "--root", "temp/knowledge-area-document-validation", "--expect-ignored",
    )
    assert rc == 0

    rc_title, found_title = _run_ws("locate", "--repo", str(tmp_path), "--name", "Document validation")
    assert rc_title == 0
    assert found_title["id"] == "document-validation"
    assert found_title["paths"]["report"] == "report/index.html"

    rc_id, found_id = _run_ws("locate", "--repo", str(tmp_path), "--name", "document-validation")
    assert rc_id == 0
    assert found_id["manifest"] == found_title["manifest"]


# Locate an out-of-root knowledge area in a fresh session via the local pointer.
def test_locate_via_out_of_root_pointer(tmp_path: Path) -> None:
    """Register and resolve a local pointer when the area lives outside default roots."""
    repo = tmp_path / "repo"
    external = tmp_path / "external-area"
    repo.mkdir()
    _init_git_repo(repo)
    rc, data = _run_ws(
        "init", "--repo", str(repo),
        "--id", "forms-intake", "--title", "Forms intake",
        "--root", str(external),
    )
    assert rc == 0
    assert data["pointer_registered"] is True

    rc_loc, found = _run_ws("locate", "--repo", str(repo), "--name", "Forms intake")
    assert rc_loc == 0
    assert Path(found["manifest"]) == external / "ontology-area.yaml"


# The committed folder the guide recommends is found in a fresh clone, where no local pointer exists.
def test_locate_committed_ontology_folder_without_pointer(tmp_path: Path) -> None:
    """Locate an area under `ontology/` with no pointer, and once only when an older pointer exists."""
    _init_git_repo(tmp_path)
    rc, data = _run_ws("init", "--repo", str(tmp_path), "--id", "returns", "--title", "Returns", "--root", "ontology")
    assert rc == 0 and data["pointer_registered"] is False
    pointer = tmp_path / ".agent" / "ontology-areas.json"
    assert not pointer.exists()
    rc_loc, found = _run_ws("locate", "--repo", str(tmp_path), "--name", "Returns")
    assert rc_loc == 0 and Path(found["manifest"]) == Path(data["manifest"])

    pointer.parent.mkdir(exist_ok=True)
    manifest = tmp_path / "ontology" / ".." / "ontology" / "ontology-area.yaml"
    pointer.write_text(json.dumps({"returns": {"title": "Returns", "manifest": str(manifest)}}), encoding="utf-8")
    rc_both, _ = _run_ws("locate", "--repo", str(tmp_path), "--name", "Returns")
    assert rc_both == 0


# Re-running init preserves custom paths when matching and errors on conflict.
def test_init_preserves_existing_manifest(tmp_path: Path) -> None:
    """Ensure init does not overwrite custom paths and refuses conflicting id/title."""
    _init_git_repo(tmp_path)
    rc, init_data = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "doc-val", "--title", "Document validation",
        "--root", "temp/knowledge-area-doc-val", "--expect-ignored",
    )
    assert rc == 0
    manifest = Path(init_data["manifest"])
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    doc["paths"]["report"] = "custom/review.html"
    manifest.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")

    rc_same, same_data = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "doc-val", "--title", "Document validation",
        "--root", "temp/knowledge-area-doc-val", "--expect-ignored",
    )
    assert rc_same == 0
    assert same_data["preserved"] is True
    assert same_data["paths"]["report"] == "custom/review.html"

    rc_diff, diff_data = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "other-area", "--title", "Other area",
        "--root", "temp/knowledge-area-doc-val", "--expect-ignored",
    )
    assert rc_diff == 1
    assert "refusing to overwrite" in diff_data["error"]


# Exact ID match wins over title match; duplicate IDs return explicit ambiguity error.
def test_locate_prefers_id_and_flags_ambiguity(tmp_path: Path) -> None:
    """Prefer exact ID over title; report all candidates when two areas share an ID."""
    _init_git_repo(tmp_path)
    _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "alpha", "--title", "Beta",
        "--root", "temp/area-1", "--expect-ignored",
    )
    _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "beta", "--title", "Something else",
        "--root", "temp/area-2", "--expect-ignored",
    )
    rc_exact, hit = _run_ws("locate", "--repo", str(tmp_path), "--name", "beta")
    assert rc_exact == 0
    assert hit["id"] == "beta"

    _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "beta", "--title", "Duplicate beta",
        "--root", "temp/area-3", "--expect-ignored",
    )
    rc_amb, amb = _run_ws("locate", "--repo", str(tmp_path), "--name", "beta")
    assert rc_amb == 1
    assert amb["ambiguous"] is True
    assert len(amb["candidates"]) == 2


# Summarize workspace and detect assertions affected by a revised procedure source.
def test_status_and_check_revision(tmp_path: Path) -> None:
    """Flag assertions referencing a revised source while preserving prior review."""
    _init_git_repo(tmp_path)
    rc, init_data = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "document-validation", "--title", "Document validation",
        "--root", "temp/knowledge-area-document-validation", "--expect-ignored",
    )
    assert rc == 0
    manifest = Path(init_data["manifest"])
    area_dir = manifest.parent

    (area_dir / "sources.yaml").write_text(
        yaml.safe_dump({"sources": [{"id": "SRC-PROC-1", "kind": "procedure", "revision": "v1"}]}),
        encoding="utf-8",
    )
    (area_dir / "assertions.json").write_text(
        json.dumps({
            "assertions": [
                {
                    "id": "ASN-001",
                    "subject": "guard:G-SIGNATURE-REQUIRED",
                    "relationship": "defines",
                    "evidence_refs": [{"source_id": "SRC-PROC-1"}],
                    "review": {"outcome": "validated", "by": "ops-lead", "on": "2026-12-06"},
                },
                {
                    "id": "ASN-002",
                    "subject": "action:submit_form",
                    "relationship": "invokes",
                    "evidence_refs": [{"source_id": "SRC-SKILL-1"}],
                    "review": {"outcome": "validated", "by": "ops-lead", "on": "2026-12-06"},
                },
            ]
        }),
        encoding="utf-8",
    )

    rc_st, st = _run_ws("status", "--manifest", str(manifest))
    assert rc_st == 0
    assert st["sources_count"] == 1
    assert st["assertions_count"] == 2

    rc_rev, rev = _run_ws(
        "check-revision", "--manifest", str(manifest),
        "--source-id", "SRC-PROC-1", "--new-revision", "v2",
    )
    assert rc_rev == 0
    assert rev["changed"] is True
    assert len(rev["affected_assertions"]) == 1
    hit = rev["affected_assertions"][0]
    assert hit["id"] == "ASN-001"
    assert hit["needs_re_review"] is True
    assert hit["prior_review"]["outcome"] == "validated"


def test_check_repo_freshness(tmp_path: Path) -> None:
    """check-freshness classifies added, unchanged, modified, and removed repo files."""
    _init_git_repo(tmp_path)
    rc, init_data = _run_ws(
        "init", "--repo", str(tmp_path),
        "--id", "freshness-test", "--title", "Freshness Test",
        "--root", "temp/knowledge-area-freshness-test", "--expect-ignored",
    )
    assert rc == 0
    manifest = Path(init_data["manifest"])
    src_repo = tmp_path / "src_repo"
    src_repo.mkdir()
    f_keep = src_repo / "keep.tf"
    f_del = src_repo / "old.tf"
    f_keep.write_text('resource "azurerm_virtual_network" "v" {}\n', encoding="utf-8")
    f_del.write_text('resource "azurerm_subnet" "s" {}\n', encoding="utf-8")

    rc1, first = _run_ws("check-freshness", "--manifest", str(manifest), "--repo-root", str(src_repo), "--update-state")
    assert rc1 == 0
    assert sorted(first["added"]) == ["keep.tf", "old.tf"]
    assert first["changed"] is True

    rc2, second = _run_ws("check-freshness", "--manifest", str(manifest), "--repo-root", str(src_repo))
    assert rc2 == 0
    assert second["changed"] is False
    assert sorted(second["unchanged"]) == ["keep.tf", "old.tf"]

    f_keep.write_text('resource "azurerm_virtual_network" "v2" {}\n', encoding="utf-8")
    f_del.unlink()
    (src_repo / "new.tf").write_text('resource "azurerm_storage_account" "sa" {}\n', encoding="utf-8")

    rc3, third = _run_ws("check-freshness", "--manifest", str(manifest), "--repo-root", str(src_repo))
    assert rc3 == 0
    assert third["changed"] is True
    assert third["added"] == ["new.tf"]
    assert third["modified"] == ["keep.tf"]
    assert third["removed"] == ["old.tf"]


def _fresh_area(tmp_path: Path, manifest_extra: str = "") -> Path:
    """Write a minimal manifest and return its path."""
    manifest = tmp_path / "area" / "ontology-area.yaml"
    manifest.parent.mkdir()
    manifest.write_text("id: demo\ntitle: Demo\npaths:\n  sources: sources.yaml\n" + manifest_extra, encoding="utf-8")
    return manifest


def _freshness(manifest: Path, repo: Path, *extra: str) -> dict:
    """Run check-freshness and return its JSON."""
    rc, data = _run_ws("check-freshness", "--manifest", str(manifest), "--repo-root", str(repo), *extra)
    assert rc == 0, data
    return data


def test_freshness_without_file_state_entry(tmp_path: Path) -> None:
    """Older manifests without `paths.file_state` still work and report no baseline."""
    manifest = _fresh_area(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.txt").write_text("a", encoding="utf-8")
    assert _freshness(manifest, repo, "--update-state")["baseline_found"] is False
    again = _freshness(manifest, repo)
    assert again["baseline_found"] is True
    assert again["changed"] is False


def test_freshness_keeps_each_repo_baseline(tmp_path: Path) -> None:
    """Saving one repo's baseline must not replace another's."""
    manifest = _fresh_area(tmp_path, "  file_state: source_hashes.json\n")
    for name in ("repo-a", "repo-b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{name}.txt").write_text(name, encoding="utf-8")
        _freshness(manifest, tmp_path / name, "--update-state")
    for name in ("repo-a", "repo-b"):
        result = _freshness(manifest, tmp_path / name)
        assert result["changed"] is False, result
        assert result["removed"] == []


def test_freshness_reads_legacy_shared_state(tmp_path: Path) -> None:
    """A pre-existing single-file baseline is honoured for the repo it describes only."""
    manifest = _fresh_area(tmp_path, "  file_state: source_hashes.json\n")
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    (repo / "sub").mkdir(parents=True)
    other.mkdir()
    (repo / "sub" / "a.txt").write_bytes(b"a")
    (other / "b.txt").write_bytes(b"b")
    legacy = {"sub\\a.txt": {"size": 1, "mtime_ns": 0, "md5": "0cc175b9c0f1b6a831c399e269772661"}}
    (manifest.parent / "source_hashes.json").write_text(json.dumps(legacy), encoding="utf-8")
    result = _freshness(manifest, repo)
    assert result["baseline_found"] is True
    assert result["changed"] is False, result
    assert _freshness(manifest, other)["baseline_found"] is False


# A new area can be merged into straight away; a repeated init keeps its content.
def test_init_seeds_empty_companions(tmp_path: Path) -> None:
    """init writes empty sources/assertions files but never replaces existing ones."""
    _init_git_repo(tmp_path)
    area = tmp_path / "temp" / "seed"
    area.mkdir(parents=True)
    (area / "sources.yaml").write_text("sources: [{id: KEEP}]\n", encoding="utf-8")
    args = ("init", "--repo", str(tmp_path), "--id", "seed", "--title", "Seed", "--root", "temp/seed")
    assert _run_ws(*args)[0] == 0
    assert yaml.safe_load((area / "sources.yaml").read_text(encoding="utf-8"))["sources"][0]["id"] == "KEEP"
    assert json.loads((area / "assertions.json").read_text(encoding="utf-8")) == {"assertions": []}


def test_analysis_ontology_root_is_discoverable(tmp_path: Path) -> None:
    """A repository-relative analysis/ontology area locates without a local pointer."""
    _init_git_repo(tmp_path)
    args = (
        "init", "--repo", str(tmp_path), "--id", "demo", "--title", "Demo",
        "--root", "analysis/ontology/demo",
    )
    assert _run_ws(*args)[0] == 0
    pointer = tmp_path / ".agent" / "ontology-areas.json"
    assert not pointer.exists()
    code, payload = _run_ws("locate", "--repo", str(tmp_path), "--name", "demo")
    assert code == 0, payload
    assert payload["found"] is True


def test_compare_sources(tmp_path: Path) -> None:
    """Sort every source, count its claims, and list the files nobody has read."""
    repo = tmp_path / "shop"
    for name in ("docs/same.md", "docs/edited.md", "docs/unread.md", "src/app/a.py", "area/notes.md"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("one\n", encoding="utf-8")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    (repo / "docs/edited.md").write_text("two\n", encoding="utf-8")
    area = repo / "area"
    (area / "ontology-area.yaml").write_text(yaml.safe_dump(
        {"id": "a", "title": "A", "paths": {"sources": "sources.yaml", "assertions": "assertions.json"}}), encoding="utf-8")
    rows = {"SAME": ("shop/docs/same.md", "HEAD"), "EDITED": ("shop/docs/edited.md#L1", "HEAD"), "DATED": ("shop/docs/same.md", "2026-01-01"),
            "WEB": ("https://example.org", "2026-01-01"), "OTHER": ("lib/x.md", "abc")}
    (area / "sources.yaml").write_text(yaml.safe_dump(
        {"sources": [{"id": key, "locator": place, "revision": rev} for key, (place, rev) in rows.items()]}), encoding="utf-8")
    (area / "assertions.json").write_text(json.dumps(
        {"assertions": [{"id": "A", "evidence_refs": [{"source_id": "EDITED"}, {"source_id": "WEB"}]}]}), encoding="utf-8")
    code, data = _run_ws("compare-sources", "--manifest", str(area / "ontology-area.yaml"), "--repo-root", str(repo))
    assert code == 0
    assert data["changed"] == [{"source_id": "EDITED", "path": "docs/edited.md", "claims": 1}]
    assert [row["source_id"] for row in data["unchanged"]] == ["SAME"]
    assert (data["unknown"]["sources"], data["unknown"]["claims"]) == (3, 1)
    assert [row["source_id"] for row in data["unknown"]["in_this_repository"]] == ["DATED"]
    assert data["never_read_files_by_folder"] == {"docs": 1, "src/app": 1}
