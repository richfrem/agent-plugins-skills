"""
Purpose:
    Tests for workflow_gate.py: graph validation, refused out-of-order steps,
    source and artifact drift, resume, the secondary-source authority gate,
    tampering, the merge/export point-of-action checks, and finalize with and
    without a wave.

Key Input Dependencies:
    - workflow_gate.py, constants.py, ingest_claims.py and export_ontology_graph.py in the skills' `scripts/` folders; pytest.

Usage:
    python3 -m pytest tests/test_workflow_gate.py -q

Index:
    area                               fixture: empty area with two source files
    _run                               invoke a script through the CLI
    _artifact                          write one artifact, or every file a step requires
    _record, _advance                  record one step, or every step up to one
    _real_area, _finalize              an area the real closing scripts accept, and the finalize call
    test_*                             see each docstring
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
PUB_SCRIPTS = SCRIPTS.parents[1] / "publishing-ontologies" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import workflow_gate as wg  # noqa: E402
from constants import EXIT_ERRORS, EXIT_OK, EXIT_UNREADABLE, WAVE_MODES, WAVE_STATE_FILE  # noqa: E402


@pytest.fixture
def area(tmp_path: Path) -> Path:
    """Return an area folder beside two source files."""
    (tmp_path / "manual.md").write_text("Manual text", encoding="utf-8")
    (tmp_path / "wiki.md").write_text("Wiki text", encoding="utf-8")
    folder = tmp_path / "area"
    folder.mkdir()
    return folder


# Run a skill script and return its result.
def _run(script: str, *args: object) -> subprocess.CompletedProcess:
    """Run `script` with `args` in a subprocess."""
    target = SCRIPTS / script if (SCRIPTS / script).is_file() else PUB_SCRIPTS / script
    return subprocess.run([sys.executable, "-B", str(target), *map(str, args)], capture_output=True, text=True)


# Start a wave on both sources.
def _init(area: Path, mode: str = "docs", *flags: str) -> subprocess.CompletedProcess:
    """Run `init` for `mode`."""
    return _run("workflow_gate.py", "init", "--area-dir", area, "--mode", mode,
                "--sources", area.parent / "manual.md", area.parent / "wiki.md", *flags)


# Create the files a step must bind.
def _artifact(area: Path, mode: str, step: str) -> list[Path]:
    """Write plausible artifacts for `step` unless they already exist."""
    files = [wg.area_path(area, name) for name in wg.mode_steps(mode)[step]["files"]]
    if not files:
        files = [area / ("verify.json" if step == wg.AUTHORITY_GATE_STEP else f"{step}.json")]
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text('{"claims": [{"authority_role": "advisory"}]}', encoding="utf-8")
    return files


# Record one step with its artifacts.
def _record(area: Path, mode: str, step: str) -> subprocess.CompletedProcess:
    """Run `record` for `step`."""
    flags = [x for path in _artifact(area, mode, step) for x in ("--artifact", path)]
    return _run("workflow_gate.py", "record", "--area-dir", area, "--step", step, "--observation", "seen", *flags)


# Record steps in order until `last` is done.
def _advance(area: Path, mode: str, last: str | None = None) -> None:
    """Record every step of `mode` up to and including `last`."""
    for layer in wg.plan_layers({k: v["requires"] for k, v in wg.mode_steps(mode).items()}):
        for step in layer:
            result = _record(area, mode, step)
            assert result.returncode == EXIT_OK, (step, result.stderr)
            if step == last:
                return


# Read the machine status.
def _status(area: Path) -> dict:
    """Return `status --json`."""
    return json.loads(_run("workflow_gate.py", "status", "--area-dir", area, "--json").stdout)


def test_graph_rejects_cycle_and_unknown_prerequisite() -> None:
    """A cyclic or dangling graph is refused."""
    with pytest.raises(ValueError, match="cycle"):
        wg.plan_layers({"a": ["b"], "b": ["a"]})
    with pytest.raises(ValueError, match="unknown prerequisite 'x'"):
        wg.plan_layers({"a": ["x"]})


@pytest.mark.parametrize("mode", sorted(WAVE_MODES))
def test_every_mode_completes_and_verifies(area: Path, mode: str) -> None:
    """Each built-in wave can finish, and the finished wave passes verify."""
    assert _init(area, mode).returncode == EXIT_OK
    assert _run("workflow_gate.py", "verify", "--area-dir", area).returncode == EXIT_ERRORS
    _advance(area, mode)
    assert _status(area)["complete"] is True
    result = _run("workflow_gate.py", "verify", "--area-dir", area)
    assert result.returncode == EXIT_OK, result.stdout


@pytest.mark.parametrize("done, early, needs", [
    ("fan_out", "merge", "twins"),
    ("verify", "merge", "twins"),
    ("audit_graph", "export", "audit_relationships"),
])
def test_premature_step_is_refused(area: Path, done: str, early: str, needs: str) -> None:
    """Merge before verify/twins, and export before the audits, exit 1 and write nothing."""
    _init(area)
    _advance(area, "docs", done)
    before = (area / WAVE_STATE_FILE).read_bytes()
    result = _record(area, "docs", early)
    assert result.returncode == EXIT_ERRORS
    assert needs in result.stderr
    assert (area / WAVE_STATE_FILE).read_bytes() == before


def test_changed_source_blocks_until_reconfirmed(area: Path) -> None:
    """Editing a pinned source invalidates receipts; re-confirming restarts from the first step."""
    _init(area)
    _advance(area, "docs", "pilot")
    (area.parent / "manual.md").write_text("Revised manual", encoding="utf-8")
    status = _status(area)
    assert status["changed_sources"] == ["../manual.md"]
    assert set(status["stale"]) == {"convert", "scope", "pilot"} and status["ready"] == []
    assert "pinned source changed" in _record(area, "docs", "fan_out").stderr
    assert _init(area, "docs", "--reconfirm").returncode == EXIT_OK
    assert _status(area)["ready"] == ["convert"]
    assert _record(area, "docs", "fan_out").returncode == EXIT_ERRORS
    _advance(area, "docs", "pilot")
    assert _status(area)["ready"] == ["fan_out"]


def test_changed_assertions_make_merge_and_later_steps_stale(area: Path) -> None:
    """Drift in assertions.json after merge invalidates merge and everything after it."""
    _init(area)
    _advance(area, "docs")
    (area / "assertions.json").write_text('{"assertions": [1]}', encoding="utf-8")
    status = _status(area)
    assert "assertions.json" in status["stale"]["merge"]
    assert "export" in status["stale"] and "twins" in status["passed"]
    assert status["ready"] == ["merge"] and status["complete"] is False
    assert _run("workflow_gate.py", "verify", "--area-dir", area).returncode == EXIT_ERRORS


def test_rerecorded_step_makes_dependents_stale(area: Path) -> None:
    """A new receipt for a step does not silently keep later receipts valid."""
    _init(area)
    _advance(area, "docs", "fan_out")
    (area / "pilot.json").write_text('{"claims": []}', encoding="utf-8")
    assert _record(area, "docs", "pilot").returncode == EXIT_OK
    assert "recorded again" in _status(area)["stale"]["fan_out"]


def test_interrupted_wave_resumes(area: Path) -> None:
    """A new process reads the exact next steps; init cannot discard the work by accident."""
    _init(area)
    _advance(area, "docs", "validate")
    assert _status(area)["ready"] == ["audit_graph", "audit_relationships"]
    refused = _init(area)
    assert refused.returncode == EXIT_ERRORS and "already exists" in refused.stderr
    assert _init(area, "docs", "--replace").returncode == EXIT_OK
    assert _status(area)["passed"] == []
    assert (area / "waves" / "wave-001.json").is_file()


def test_record_requires_named_nonempty_files(area: Path) -> None:
    """An unrelated, empty or missing artifact, or a blank observation, earns no receipt."""
    _init(area)
    _advance(area, "docs", "twins")
    other, empty = area / "note.md", area / "empty.md"
    other.write_text("x", encoding="utf-8")
    empty.write_text("", encoding="utf-8")
    base = ("workflow_gate.py", "record", "--area-dir", area, "--step", "merge")
    assert "must bind" in _run(*base, "--artifact", other, "--observation", "merged").stderr
    assert "missing or empty" in _run(*base, "--artifact", empty, "--observation", "merged").stderr
    assert "missing or empty" in _run(*base, "--artifact", area / "none", "--observation", "merged").stderr
    assert _run(*base, "--artifact", other, "--observation", " ").returncode == EXIT_ERRORS


@pytest.mark.parametrize("role", ["policy", "runtime_behavior", "configuration", "human_override"])
def test_secondary_wave_refuses_other_roles(area: Path, role: str) -> None:
    """A ticket, design or analysis wave cannot pass the gate with a rule-like claim."""
    _init(area, "secondary")
    _artifact(area, "secondary", "verify")[0].write_text(json.dumps({"claims": [{"authority_role": role}]}), encoding="utf-8")
    _advance(area, "secondary", "verify")
    result = _record(area, "secondary", "authority_gate")
    assert result.returncode == EXIT_ERRORS and role in result.stderr


def test_secondary_gate_covers_every_verified_file(area: Path) -> None:
    """Binding a clean file does not hide a verified one that was left out."""
    _init(area, "secondary")
    _advance(area, "secondary", "verify")
    clean = area / "clean.json"
    clean.write_text('{"claims": []}', encoding="utf-8")
    result = _run("workflow_gate.py", "record", "--area-dir", area, "--step", "authority_gate",
                  "--artifact", clean, "--observation", "clean")
    assert result.returncode == EXIT_ERRORS and "verify.json" in result.stderr


def test_edited_checklist_fails_verify(area: Path) -> None:
    """Ticking a box by hand does not complete a step."""
    _init(area)
    path = area / "wave-checklist.md"
    path.write_text(path.read_text(encoding="utf-8").replace("[ ]", "[x]"), encoding="utf-8")
    assert "does not match" in _run("workflow_gate.py", "verify", "--area-dir", area).stdout


def test_missing_corrupt_or_altered_state_exits_2(area: Path) -> None:
    """No wave, broken JSON and altered step definitions are input errors, not passes."""
    assert _run("workflow_gate.py", "status", "--area-dir", area).returncode == EXIT_UNREADABLE
    _init(area)
    state = json.loads((area / WAVE_STATE_FILE).read_text(encoding="utf-8"))
    state["steps_digest"] = "0" * 64
    for text in ("{", json.dumps(state)):
        (area / WAVE_STATE_FILE).write_text(text, encoding="utf-8")
        assert _run("workflow_gate.py", "verify", "--area-dir", area).returncode == EXIT_UNREADABLE


def test_sources_required_except_cold_start(area: Path) -> None:
    """Only the schema-first mode may start with nothing to pin."""
    assert _run("workflow_gate.py", "init", "--area-dir", area, "--mode", "docs").returncode == EXIT_ERRORS
    assert _run("workflow_gate.py", "init", "--area-dir", area, "--mode", "schema-first").returncode == EXIT_OK


def test_custom_manifest_paths_are_used(area: Path) -> None:
    """Required files follow `paths` in the area manifest."""
    (area / "ontology-area.yaml").write_text("id: x\npaths:\n  assertions: data/claims.json\nviewer:\n  sources: no.yaml\n", encoding="utf-8")
    assert wg.area_path(area, "@assertions") == area / "data/claims.json"
    assert wg.area_path(area, "@sources") == area / "sources.yaml"


def test_scripts_refuse_to_write_before_the_gate(area: Path) -> None:
    """`--require-wave` stops merge and export themselves, not only the record."""
    manifest = area / "ontology-area.yaml"
    manifest.write_text("id: x\n", encoding="utf-8")
    extraction = area / "verify.json"
    extraction.write_text('{"claims": []}', encoding="utf-8")
    merge = ("ingest_claims.py", "merge", "--manifest", manifest, "--repo-root", area.parent,
             "--extraction", extraction, "--id-prefix", "T", "--require-wave")
    assert "no wave" in _run(*merge).stderr
    _init(area)
    _advance(area, "docs", "verify")
    result = _run(*merge)
    assert result.returncode == EXIT_ERRORS and "twins" in result.stderr
    result = _run("export_ontology_graph.py", "--manifest", manifest, "--require-wave")
    assert result.returncode == EXIT_ERRORS and "audit_relationships" in result.stderr
    assert not (area / "report").exists()


def test_merge_accepts_only_verified_bytes(area: Path) -> None:
    """A file that was not bound by the verify receipt cannot be merged through the gate."""
    _init(area)
    _advance(area, "docs", "twins")
    other = area / "late.json"
    other.write_text('{"claims": []}', encoding="utf-8")
    assert "not one of the files" in str(wg.blocked_reason(area, "merge", other))
    assert wg.blocked_reason(area, "merge", area / "verify.json") is None


# Turn the bare folder into an area the closing scripts can process.
def _real_area(area: Path) -> Path:
    """Write a valid ontology, one source and two claims (one states a `value`); return the manifest."""
    (area / "ontology.yaml").write_text((SCRIPTS.parent / "assets/ontology-template.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    (area / "sources.yaml").write_text(
        "sources:\n- id: SRC-1\n  title: Manual\n  kind: manual\n  locator: manual.md\n  revision: v1\n"
        "  export_classification: internal\n", encoding="utf-8")
    shared = {"cq_ids": ["CQ2"], "established_by": "agent_proposed", "authority_role": "policy",
              "evidence_refs": [{"source_id": "SRC-1", "revision": "v1", "excerpt": "Manual text"}]}
    (area / "assertions.json").write_text(json.dumps({"schema_version": "1.0.0", "assertions": [
        {"id": "A1", "subject": "capability:ReleaseOrder", "relationship": "requires", "object": "entity:Payment", **shared},
        {"id": "A2", "subject": "capability:ReleaseOrder", "relationship": "requires", "value": "two signatures", **shared},
    ]}), encoding="utf-8")
    (area / "overrides.json").write_text('{"schema_version": "1.0.0", "overrides": []}', encoding="utf-8")
    manifest = area / "ontology-area.yaml"
    manifest.write_text("schema_version: 1\nid: orders\ntitle: Orders\npaths:\n  ontology: ontology.yaml\n  sources: sources.yaml\n"
                        "  assertions: assertions.json\n  graph: report/ontology.graph.json\n  report: report/index.html\n", encoding="utf-8")
    return manifest


# Run finalize and read its summary.
def _finalize(manifest: Path, *flags: str, expect: int = EXIT_OK) -> dict:
    """Return the finalize summary after checking the exit code."""
    result = _run("workflow_gate.py", "finalize", "--manifest", manifest, "--json", *flags)
    assert result.returncode == expect, (result.stdout, result.stderr)
    return json.loads(result.stdout) if result.stdout else {"refused": result.stderr}


def test_finalize_without_a_wave(area: Path) -> None:
    """A small merge gets every closing step, both saved reports and no wave files."""
    manifest = _real_area(area)
    (area / "titles.json").write_text('{"domain:Billing": "Billing and payment"}', encoding="utf-8")
    summary = _finalize(manifest)
    assert summary["ok"] and summary["wave_recorded"] is False and summary["validation_errors"] == 0
    graph = json.loads((area / "report/ontology.graph.json").read_text(encoding="utf-8"))
    assert (summary["nodes"], summary["edges"]) == (len(graph["nodes"]), len(graph["edges"]))
    reports = [json.loads((area / name).read_text(encoding="utf-8")) for name in summary["reports"]]
    assert (reports[0]["islands"], reports[1]["smell_claims"]) == (summary["islands"], summary["smell_claims"])
    assert reports[0]["question_coverage"] == {"CQ2": 2}
    assert json.loads((area / "titles.json").read_text(encoding="utf-8"))["domain:Billing"] == "Billing and payment"
    assert not (area / WAVE_STATE_FILE).exists()


@pytest.mark.parametrize("mode, last", [("docs", "merge"), ("spreadsheet", "merge"), ("secondary", "merge"), ("code", "overrides")])
def test_finalize_records_the_closing_steps(area: Path, mode: str, last: str) -> None:
    """Inside a wave the receipts bind the real files, and an unchanged re-run keeps later steps valid."""
    manifest = _real_area(area)
    _init(area, mode)
    _advance(area, mode, last)
    assert _finalize(manifest)["wave_recorded"] is True
    receipts = json.loads((area / WAVE_STATE_FILE).read_text(encoding="utf-8"))["receipts"]
    assert set(wg.FINALIZE_STEPS) <= set(receipts)
    for step in wg.FINALIZE_STEPS:
        for rel, digest in receipts[step]["artifacts"].items():
            assert wg.file_digest(area / rel) == digest
    if mode == "code":
        assert _status(area)["ready"] == ["compare_control"]
        _record(area, mode, "compare_control")
    assert _run("workflow_gate.py", "verify", "--area-dir", area).returncode == EXIT_OK
    _finalize(manifest)
    assert _run("workflow_gate.py", "verify", "--area-dir", area).returncode == EXIT_OK


@pytest.mark.parametrize("mode, last, needs", [("docs", "twins", "merge"), ("code", "merge", "overrides")])
def test_finalize_refuses_an_unready_wave(area: Path, mode: str, last: str, needs: str) -> None:
    """A missing merge or overrides receipt stops finalize before it writes anything."""
    manifest = _real_area(area)
    _init(area, mode)
    _advance(area, mode, last)
    before = sorted(area.rglob("*"))
    assert needs in _finalize(manifest, expect=EXIT_ERRORS)["refused"]
    assert sorted(area.rglob("*")) == before
    (area.parent / "manual.md").write_text("Revised", encoding="utf-8")
    assert "pinned source changed" in _finalize(manifest, expect=EXIT_ERRORS)["refused"]


def test_finalize_small_merge_after_a_finished_wave(area: Path) -> None:
    """A later merge outside the wave is refused until --no-wave says so, and never touches the receipts."""
    manifest = _real_area(area)
    _init(area)
    _advance(area, "docs", "merge")
    _finalize(manifest)
    doc = json.loads((area / "assertions.json").read_text(encoding="utf-8"))
    doc["assertions"].append({**doc["assertions"][0], "id": "A3", "object": "entity:Invoice"})
    (area / "assertions.json").write_text(json.dumps(doc), encoding="utf-8")
    refused = _finalize(manifest, expect=EXIT_ERRORS)["refused"]
    assert "file changed" in refused and "--no-wave" in refused
    before = (area / WAVE_STATE_FILE).read_bytes()
    assert _finalize(manifest, "--no-wave")["wave_recorded"] is False
    assert (area / WAVE_STATE_FILE).read_bytes() == before


def test_finalize_after_a_cold_start_wave(area: Path) -> None:
    """A schema-first wave has no closing steps, so it neither blocks finalize nor gains receipts."""
    manifest = _real_area(area)
    _init(area, "schema-first")
    assert _finalize(manifest)["wave_recorded"] is False


def test_finalize_stops_at_validation_errors(area: Path) -> None:
    """An invalid ontology exits 1, exports nothing and earns no receipt past kinds_titles."""
    manifest = _real_area(area)
    (area / "ontology.yaml").write_text("ontology: {}\n", encoding="utf-8")
    _init(area)
    _advance(area, "docs", "merge")
    summary = _finalize(manifest, expect=EXIT_ERRORS)
    assert summary["ok"] is False and summary["failed_step"] == "validate"
    assert summary["validation_errors"] == len(summary["details"]) > 0
    assert not (area / "report").exists()
    assert _status(area)["ready"] == ["validate"]


def test_finalize_passes_export_flags_and_reports_other_failures(area: Path) -> None:
    """A restricted source still blocks the export unless the caller chooses how to handle it."""
    manifest = _real_area(area)
    sources = area / "sources.yaml"
    sources.write_text(sources.read_text(encoding="utf-8").replace("internal", "restricted"), encoding="utf-8")
    summary = _finalize(manifest, expect=EXIT_ERRORS)
    assert summary["failed_step"] == "preview_export" and summary["details"]["blocked_sources"] == ["SRC-1"]
    assert _finalize(manifest, "--max-classification", "restricted", "--html-payload", "slim")["nodes"] > _finalize(manifest, "--omit-restricted")["nodes"]
    (area / "assertions.json").write_text("{", encoding="utf-8")
    assert _finalize(manifest, expect=EXIT_ERRORS)["failed_step"] == "kinds_titles"
    assert _run("workflow_gate.py", "finalize", "--manifest", area / "none.yaml").returncode == EXIT_UNREADABLE


def test_finalize_needs_a_graph_path_and_follows_custom_ones(area: Path) -> None:
    """A manifest with no graph path fails instead of auditing an old graph; a custom claims path is used."""
    manifest = _real_area(area)
    (area / "data").mkdir()
    (area / "assertions.json").rename(area / "data/claims.json")
    text = manifest.read_text(encoding="utf-8").replace("assertions: assertions.json", "assertions: data/claims.json")
    manifest.write_text(text, encoding="utf-8")
    assert _finalize(manifest)["ok"] is True
    assert "capability:ReleaseOrder" in (area / "node-kinds.json").read_text(encoding="utf-8")
    manifest.write_text(text.replace("  graph: report/ontology.graph.json\n", ""), encoding="utf-8")
    assert "paths.graph" in _finalize(manifest, expect=EXIT_ERRORS)["details"]
