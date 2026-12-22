"""
Purpose:
    Offline end-to-end check of every wave mode. Each test drives the real
    command line scripts on small invented inputs, recording gate receipts from
    the files those commands produced. No model, network or external skill is used.

Key Input Dependencies:
    - The scripts in this folder, ../assets/ontology-template.yaml, PyYAML and pytest.

Usage:
    python3 -m pytest scripts/test_simulation_workflows.py -q

Index:
    Wave                               one scratch area plus helpers that run the CLIs
    wave                               fixture returning a fresh Wave
    _docs_wave                         complete manual wave that other tests build on
    test_*                             one pipeline per mode, resume after a late contradiction, and
                                       no import of another skill
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
SKILLS_ROOT = SCRIPTS.parents[1]
QUERY_SCRIPTS = SKILLS_ROOT / "querying-ontologies" / "scripts"
PUB_SCRIPTS = SKILLS_ROOT / "publishing-ontologies" / "scripts"
TEMPLATE = SCRIPTS.parent / "assets" / "ontology-template.yaml"


def _resolve_script(script: str) -> Path:
    for folder in (SCRIPTS, QUERY_SCRIPTS, PUB_SCRIPTS):
        candidate = folder / script
        if candidate.is_file():
            return candidate
    return SCRIPTS / script
SUMMARY = "Invented fixture text that explains how an order is released and which checks come before that step."


class Wave:
    """Drive one knowledge area through the real scripts."""

    # Create the area the way a user would.
    def __init__(self, root: Path) -> None:
        """Initialize an area and its inputs folder."""
        self.inputs, self.area = root / "inputs", root / "repo" / "temp" / "orders"
        self.inputs.mkdir()
        (root / "repo").mkdir()
        self.run("workspace.py", "init", "--repo", root / "repo", "--id", "orders", "--title", "Orders", "--root", "temp/orders")
        self.manifest = self.area / "ontology-area.yaml"
        self.reports = self.area / "scratch"
        self.reports.mkdir()
        self.set_ontology(source="unknown")
        self.extractions: list[Path] = []
        self.merges: list[tuple[Path, str, str]] = []

    # Run a script and insist on the expected exit code.
    def run(self, script: str, *args: object, expect: int = 0) -> str:
        """Run `script`; return stdout, or stderr when a failure is expected."""
        done = subprocess.run([sys.executable, "-B", str(_resolve_script(script)), *map(str, args)], capture_output=True, text=True)
        assert done.returncode == expect, f"{script} {args}: {done.returncode}\n{done.stdout}\n{done.stderr}"
        return done.stderr if expect else done.stdout

    # Draft the ontology as a cold start would.
    def set_ontology(self, source: str) -> None:
        """Write the template with inferred status and `source` as the ABox."""
        text = TEMPLATE.read_text(encoding="utf-8").replace("status: observed", "status: inferred")
        doc = yaml.safe_load(text.replace("<source> (<location>)", "sme-interview:2026-12-17#orders"))
        doc["abox"]["source"] = source
        (self.area / "ontology.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")

    # Add an input file.
    def source(self, name: str, text: str) -> Path:
        """Write and return an input file."""
        path = self.inputs / name
        path.write_text(text, encoding="utf-8")
        return path

    # Save command output or a note as evidence.
    def note(self, name: str, text: str) -> Path:
        """Write and return a report in the area's scratch folder."""
        path = self.reports / name
        path.write_text(text, encoding="utf-8")
        return path

    # Start a gated wave.
    def init(self, mode: str, *sources: Path) -> None:
        """Pin `sources` and start `mode`."""
        self.run("workflow_gate.py", "init", "--area-dir", self.area, "--mode", mode, "--replace", "--sources", *sources)
        self.extractions, self.merges = [], []

    # Record one receipt.
    def record(self, step: str, *artifacts: Path, expect: int = 0) -> str:
        """Record `step` against `artifacts`."""
        flags = [x for path in artifacts for x in ("--artifact", path)]
        return self.run("workflow_gate.py", "record", "--area-dir", self.area, "--step", step,
                        "--observation", f"{step} observed", *flags, expect=expect)

    # Read the gate.
    def status(self) -> dict[str, Any]:
        """Return the gate status."""
        return json.loads(self.run("workflow_gate.py", "status", "--area-dir", self.area, "--json"))

    # Write one worker result.
    def extract(self, source: Path, kind: str, role: str, excerpt: str, obj: str = "entity:Payment",
                relationship: str = "requires", **extra: str) -> Path:
        """Write an extraction with one claim about releasing an order."""
        claim = {"subject": "capability:ReleaseOrder", "relationship": relationship, "object": obj,
                 "authority_role": role, "cq_ids": ["CQ2"], "excerpt": excerpt, **extra}
        payload = {"path": source.name, "title": source.stem, "summary": SUMMARY,
                   "concept_summaries": {"capability:ReleaseOrder": "Releases a paid order to the warehouse."}, "claims": [claim]}
        folder = self.reports / f"wave-{source.stem}"
        folder.mkdir(exist_ok=True)
        path = folder / f"{source.stem}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        self.extractions.append(path)
        self.merges.append((path, kind, source.stem.upper()))
        return path

    # Verify and bind every extraction.
    def verify(self) -> None:
        """Run `verify` on each extraction, then record the step."""
        for path in self.extractions:
            self.run("ingest_claims.py", "verify", "--repo-root", self.inputs, "--extraction", path)
        self.record("verify", *self.extractions)

    # Merge one extraction.
    def merge_one(self, path: Path, kind: str, prefix: str, expect: int = 0) -> str:
        """Run a gated merge."""
        return self.run("ingest_claims.py", "merge", "--manifest", self.manifest, "--repo-root", self.inputs,
                        "--extraction", path, "--id-prefix", prefix, "--kind", kind, "--revision", "2026-12-17",
                        "--require-wave", expect=expect)

    # Check twins, then merge everything.
    def merge(self) -> None:
        """Record twins and merge, proving merge is refused first."""
        assert "twins" in self.merge_one(*self.merges[0], expect=1)
        found = [self.run("ingest_claims.py", "twins", "--manifest", self.manifest, "--extraction-dir", p.parent) for p in self.extractions]
        self.record("twins", self.note("twins.json", "\n".join(found)))
        for item in self.merges:
            self.merge_one(*item)
        self.record("merge", self.area / "assertions.json", self.area / "sources.yaml")

    # Run the shared closing steps.
    def close(self) -> None:
        """Classify, validate, audit and make the gated export."""
        self.run("assign_kinds.py", "--area-dir", self.area)
        self.run("suggest_titles.py", "--area-dir", self.area)
        self.record("kinds_titles", self.area / "node-kinds.json", self.area / "titles.json")
        self.run("validate_ontology.py", self.area / "ontology.yaml")
        self.record("validate", self.area / "ontology.yaml")
        self.run("export_ontology_graph.py", "--manifest", self.manifest)
        self.record("audit_graph", self.note("audit-graph.json", self.run("audit_graph.py", "--manifest", self.manifest, "--json")))
        refused = self.run("export_ontology_graph.py", "--manifest", self.manifest, "--require-wave", expect=1)
        assert "audit_relationships" in refused
        report = self.run("audit_relationships.py", "--manifest", self.manifest, "--json", "--fail-on-smells", 0)
        self.record("audit_relationships", self.note("audit-relationships.json", report))

    # Make the final export.
    def export(self) -> None:
        """Run and record the gated export."""
        self.run("export_ontology_graph.py", "--manifest", self.manifest, "--require-wave")
        self.record("export", self.area / "outputs/ontology.graph.json", self.area / "outputs/ontology.html")

    # Confirm the wave is finished.
    def assert_complete(self) -> None:
        """Require `verify` to pass."""
        self.run("workflow_gate.py", "verify", "--area-dir", self.area)

    # Return the claims of the area.
    def claims(self) -> list[dict[str, Any]]:
        """Read assertions.json."""
        return json.loads((self.area / "assertions.json").read_text(encoding="utf-8"))["assertions"]

    # Compare the layers for the shared concept.
    def compare(self) -> dict[str, Any]:
        """Return the compare-control result."""
        return json.loads(self.run("query_ontology.py", "--manifest", self.manifest, "--op", "compare-control",
                                   "--id", "capability:ReleaseOrder", "--json"))["result"]


@pytest.fixture
def wave(tmp_path: Path) -> Wave:
    """Return a fresh area."""
    return Wave(tmp_path)


# Run a complete manual wave; other tests build on it.
def _docs_wave(wave: Wave) -> None:
    """Ingest one manual as policy."""
    manual = wave.source("manual.md", "# Release\nStaff must confirm payment before releasing an order.\n")
    wave.init("docs", manual)
    wave.record("convert", manual)
    wave.record("scope", wave.note("scope.md", "Simulated user approved manual.md"))
    path = wave.extract(manual, "manual", "policy", "Staff must confirm payment before releasing an order.")
    wave.record("pilot", path)
    wave.record("fan_out", path)
    wave.verify()
    wave.merge()
    wave.close()
    wave.export()
    wave.assert_complete()


def test_schema_first_cold_start(wave: Wave) -> None:
    """With no inputs, guards fail closed on synthetic records and promotion stays blocked."""
    wave.init("schema-first")
    ontology = wave.area / "ontology.yaml"
    wave.record("questions", wave.note("questions.md", "CQ1 to CQ5 confirmed by the simulated user"))
    wave.record("standards_sme", wave.note("sme.md", "Schema.org Order checked"))
    wave.record("draft", ontology)
    wave.record("validate", wave.note("validate.json", wave.run("validate_ontology.py", ontology, "--json")))
    abox = wave.note("synthetic-abox.json", json.dumps({"records": [
        {"id": "HAPPY", "lifecycle_state": "paid", "payment_status": "captured"},
        {"id": "MISSING", "lifecycle_state": "paid"},
        {"id": "STATE", "lifecycle_state": "placed", "payment_status": "captured"},
    ]}))
    wave.record("synthetic_abox", abox)
    out = wave.run("check_vertical_slice.py", "--ontology", ontology, "--abox", abox, "--action", "ship_order")
    assert {r["record_id"]: r["matched"] for r in json.loads(out)["results"]} == {"HAPPY": True, "MISSING": False, "STATE": False}
    wave.record("slice_check", wave.note("slice.json", out))
    wave.record("cq_trace", wave.note("trace.md", "CQ2 answered by HAPPY"))
    (wave.area / "assumptions.md").write_text("A1 UNVALIDATED: payment_status has a captured value\n", encoding="utf-8")
    wave.record("assumptions", wave.area / "assumptions.md")
    wave.assert_complete()
    wave.run("validate_ontology.py", ontology, "--check-promotion", expect=1)
    wave.run("export_ontology_graph.py", "--manifest", wave.manifest)


def test_docs_manual_wave(wave: Wave) -> None:
    """A manual goes from text to a gated export with one policy claim."""
    _docs_wave(wave)
    assert [(c["authority_role"], c["established_by"]) for c in wave.claims()] == [("policy", "agent_proposed")]


def test_code_map_wave_finds_drift_and_keeps_overrides(wave: Wave) -> None:
    """Parser claims stay apart from policy, the override survives, and a late contradiction reopens the wave."""
    _docs_wave(wave)
    policy_id = wave.claims()[0]["id"]
    quote = '"from": "release_order", "to": "Payment", "check": "optional"'
    codemap = wave.source("codemap.json", '{"edges": [{' + quote + ', "source_path": "src/release.sql", "source_line": 42}]}')
    wave.init("code", codemap)
    wave.record("scope", wave.note("scope.md", "Simulated user approved codemap.json"))
    path = wave.extract(codemap, "manifest", "runtime_behavior", quote, relationship="depends_on",
                        established_by="parser", heading="src/release.sql:42")
    wave.record("extract", path)
    wave.verify()
    wave.merge()
    code = wave.claims()[-1]
    assert (code["established_by"], code["evidence_refs"][0]["heading"]) == ("parser", "src/release.sql:42")
    overrides = wave.area / "overrides.json"
    overrides.write_text(json.dumps({"schema_version": "1.0.0", "overrides": [{
        "id": "OVR-1", "domain": "orders", "target_id": "capability:ReleaseOrder", "supersedes_assertion_ids": [],
        "statement": "Payment is always confirmed.", "rationale": "Fixture decision.", "authority_role": "human_override",
        "decided_by": "Simulated Owner", "decided_on": "2026-12-01", "status": "active"}]}), encoding="utf-8")
    original = overrides.read_bytes()
    wave.run("overrides.py", "validate", "--overrides", overrides)
    wave.record("overrides", overrides)
    wave.close()
    wave.export()
    before = wave.compare()
    assert [len(before["layers"][k]) for k in ("policy", "runtime_behavior")] == [1, 1]
    assert before["conflicts"] == []  # the command groups layers; it does not judge them
    wave.record("compare_control", wave.note("drift.json", json.dumps(before)))
    wave.assert_complete()

    doc = {"assertions": wave.claims() + [{**code, "id": "ASN-DRIFT-1", "relationship": "contradicts",
                                           "object": f"assertion:{policy_id}", "established_by": "agent_proposed"}]}
    (wave.area / "assertions.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    assert wave.status()["ready"] == ["merge"]
    wave.record("merge", wave.area / "assertions.json", wave.area / "sources.yaml")
    wave.record("overrides", overrides)
    wave.close()
    wave.export()
    after = wave.compare()
    assert policy_id in {a["id"] for a in after["conflicts"]}
    wave.record("compare_control", wave.note("drift.json", json.dumps(after)))
    wave.assert_complete()
    assert overrides.read_bytes() == original


def test_spreadsheet_wave_keeps_rows_out(wave: Wave) -> None:
    """Structure becomes configuration claims; the register itself is only referenced."""
    register = wave.source("register.csv", "order,payment_status\nROW-SENTINEL-77,captured\n")
    structure = wave.source("structure.md", "# Columns\nRelease column requires payment_status in: captured, pending\n")
    wave.init("spreadsheet", register)
    wave.record("structure", structure)
    wave.record("scope", wave.note("scope.md", "Simulated user approved sheet 1, internal"))
    wave.record("row_check", structure)
    wave.set_ontology(source="inputs/register.csv")
    wave.record("abox_source", wave.area / "ontology.yaml")
    wave.record("extract", wave.extract(structure, "spreadsheet", "configuration", "Release column requires payment_status in: captured, pending"))
    wave.verify()
    wave.merge()
    wave.close()
    wave.export()
    wave.assert_complete()
    assert wave.claims()[0]["authority_role"] == "configuration"
    for name in ("ontology.yaml", "assertions.json", "sources.yaml", "outputs/ontology.graph.json"):
        assert "ROW-SENTINEL-77" not in (wave.area / name).read_text(encoding="utf-8")


def test_secondary_wave_refuses_policy_then_records_drift(wave: Wave) -> None:
    """A ticket pattern cannot enter as policy; as verification it contradicts the manual without replacing it."""
    _docs_wave(wave)
    policy = wave.claims()[0]
    ticket = wave.source("tickets.md", "Pattern: staff release orders before payment is confirmed.\n")
    wave.init("secondary", ticket)
    wave.record("convert", ticket)
    wave.record("scope", wave.note("scope.md", "Simulated user approved the ticket summary"))
    quote = "staff release orders before payment is confirmed."
    for role in ("policy", "verification"):
        wave.extractions, wave.merges = [], []
        path = wave.extract(ticket, "ticket", role, quote, obj=f"assertion:{policy['id']}", relationship="contradicts")
        wave.record("extract", path)
        wave.record("contradictions", wave.note("contradictions.md", f"Contradicts {policy['id']}"))
        wave.verify()
        refused = role == "policy"
        out = wave.record("authority_gate", path, expect=int(refused))
        assert not refused or "'policy' is not allowed" in out
    assert "authority_gate" in wave.status()["passed"]
    wave.merge()
    wave.close()
    wave.export()
    wave.assert_complete()
    assert wave.claims()[0] == policy
    assert policy["id"] in {a["id"] for a in wave.compare()["conflicts"]}


def test_scripts_do_not_import_another_skill() -> None:
    """The skill runs without the rehearsal skill installed."""
    for path in (p for p in SCRIPTS.glob("*.py") if not p.name.startswith("test_")):
        text = path.read_text(encoding="utf-8")
        assert "simulating_skill_workflows" not in text and "agent-orchestration" not in text, path.name
