"""
Purpose:
    Tests for BAE/SME Word (.docx) override template generation, extraction
    into domain-keyed `overrides.json`, schema validation, and top-precedence
    override application & conflict resolution in `export_ontology_graph.py`.

Key Input Dependencies:
    - overrides.py and export_ontology_graph.py in this folder.
    - ../assets/examples/forms-signature-trace/.
    - pytest and Python standard library only.

Usage:
    python3 -m pytest plugins/agent-ontology/.apm/skills/building-ontologies/scripts/test_overrides.py -q

Index:
    _run                               subprocess helper
    test_docx_roundtrip_and_domain_merge create-docx -> extract-docx preserves other domains
    test_override_takes_precedence_and_resolves_conflict BAE override resolves Form V1 dispute
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
PUB_SCRIPTS = SKILL_DIR.parent / "publishing-ontologies" / "scripts"
OVERRIDES_CLI = SCRIPTS_DIR / "overrides.py"
EXPORTER = PUB_SCRIPTS / "export_ontology_graph.py"
FORMS_DIR = SKILL_DIR / "assets" / "examples" / "forms-signature-trace"


# Invoke a Python CLI script and return (returncode, stdout, stderr).
def _run(script: Path, *args: str) -> tuple[int, str, str]:
    """Run `script` with `args` under current Python interpreter."""
    proc = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


# Create a Word .docx template, extract it into overrides.json, and preserve other domains.
def test_docx_roundtrip_and_domain_merge(tmp_path: Path) -> None:
    """Verify .docx -> overrides.json round-trip and domain-scoped merging."""
    out_json = tmp_path / "overrides.json"
    out_json.write_text(json.dumps({
        "schema_version": "1.0.0",
        "overrides": [{
            "id": "OVR-OTHER-001",
            "domain": "other-domain",
            "target_id": "entity:Other",
            "supersedes_assertion_ids": [],
            "statement": "Preserved from another domain.",
            "rationale": "Must not be clobbered.",
            "authority_role": "human_override",
            "decided_by": "Other BAE",
            "decided_on": "2026-12-06",
            "status": "active",
        }],
    }), encoding="utf-8")

    docx_path = tmp_path / "bae-overrides.docx"
    rc_c, _, err_c = _run(OVERRIDES_CLI, "create-docx", "--out", str(docx_path), "--domain", "order-fulfilment")
    assert rc_c == 0, err_c
    assert docx_path.exists()

    rc_e, out_e, err_e = _run(
        OVERRIDES_CLI, "extract-docx", "--docx", str(docx_path),
        "--out", str(out_json), "--domain", "order-fulfilment",
    )
    assert rc_e == 0, err_e
    assert json.loads(out_e)["count"] == 2

    rc_v, out_v, _ = _run(OVERRIDES_CLI, "validate", "--overrides", str(out_json))
    assert rc_v == 0
    assert json.loads(out_v)["ok"] is True


# Active BAE override attaches to target concept and resolves a superseded conflict.
def test_override_takes_precedence_and_resolves_conflict(tmp_path: Path) -> None:
    """Verify BAE override resolves Form V1 dispute and attaches to target concept."""
    area = tmp_path / "forms_ovr"
    shutil.copytree(FORMS_DIR, area)
    ovr_path = area / "overrides.json"
    ovr_path.write_text(json.dumps({
        "schema_version": "1.0.0",
        "overrides": [{
            "id": "OVR-FORMS-V1",
            "domain": "forms-signature-trace",
            "target_id": "form_version:FormV1",
            "supersedes_assertion_ids": ["ASN-V1-TRAINING"],
            "statement": "Form V1 requires a signature as of 2025-01-01; the 2024 training deck is obsolete.",
            "rationale": "Confirmed by Intake Director on 2026-12-06.",
            "authority_role": "human_override",
            "decided_by": "Intake BAE",
            "decided_on": "2026-12-06",
            "status": "active",
        }],
    }), encoding="utf-8")

    out_json, out_html = tmp_path / "ovr.graph.json", tmp_path / "ovr.html"
    rc, _, err = _run(
        EXPORTER, "--manifest", str(area / "ontology-area.yaml"),
        "--overrides", str(ovr_path),
        "--out-json", str(out_json), "--out-html", str(out_html),
    )
    assert rc == 0, err
    graph = json.loads(out_json.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in graph["nodes"]}
    assert nodes["form_version:FormV1"]["has_human_override"] is True
    assert nodes["form_version:FormV1"]["human_overrides"][0]["id"] == "OVR-FORMS-V1"
    assert graph["summary"]["human_overrides_count"] == 1
    assert graph["summary"]["conflicts"] == []
    assert len(graph["summary"]["resolved_conflicts"]) == 1
    assert graph["summary"]["resolved_conflicts"][0]["resolved_by_override"] == "OVR-FORMS-V1"
