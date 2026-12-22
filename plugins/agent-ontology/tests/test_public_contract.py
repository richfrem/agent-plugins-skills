"""
test_public_contract.py
=======================

Purpose:
    Reproduce the pre-upgrade consumer contract without refreshing golden files.

Key Input Dependencies:
    golden/ (baseline graphs and the rich area), strict_reader.py, the closure
    example in querying-ontologies, and the scripts of the three ontology skills.
    ONTOLOGY_TEST_CORE (optional) points at another building-ontologies folder.

Usage:
    python3 -m pytest plugins/agent-ontology/tests/test_public_contract.py

Script/Function Index:
    _resolve_script                             find a script in the three skills
    run                                         run a skill script on an area
    publish                                     export an area and return its graph path
    test_original_producer_bytes                exports match the golden files exactly
    test_reader_negative_controls               the strict reader rejects changed graphs
    test_override_survives_conflicting_refresh  human overrides outlive new evidence
    test_assessment_redacts_and_stays_scoped    migration report leaks no names or text
    test_external_consumer_directory            publication check reports added and changed files
    check                                       run that check and parse its report (nested)
"""


import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from strict_reader import read

GOLD = Path(__file__).resolve().parent / "golden"
SKILLS = GOLD.parents[1] / ".apm/skills"
CORE = Path(
    os.environ.get(
        "ONTOLOGY_TEST_CORE",
        SKILLS / "building-ontologies",
    )
)
QUERYING = SKILLS / "querying-ontologies"
PUBLISHING = SKILLS / "publishing-ontologies"


# Scripts are split across three skills, so look in each.
def _resolve_script(script: str) -> Path:
    """Return the script's path, defaulting to building-ontologies."""
    for folder in (CORE / "scripts", QUERYING / "scripts", PUBLISHING / "scripts"):
        candidate = folder / script
        if candidate.is_file():
            return candidate
    return CORE / "scripts" / script


# Use the real command line, as a consumer would.
def run(area: Path, script: str, *args: str) -> str:
    """Run a script against the area's manifest and return its stdout."""
    return subprocess.run(
        [
            sys.executable,
            str(_resolve_script(script)),
            *args,
            "--manifest",
            str(area / "ontology-area.yaml"),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


# Exactly two output files are part of the contract.
def publish(area: Path) -> Path:
    """Finalize the area and return the exported graph path."""
    run(area, "workflow_gate.py", "finalize", "--no-wave")
    # The rich fixture is an older area that names its own output paths.
    if yaml.safe_load((area / "ontology-area.yaml").read_text())["id"] == "closure":
        out, names = area / "report", ["index.html", "ontology.graph.json"]
    else:
        out, names = area / "outputs", ["ontology.graph.json", "ontology.html"]
    assert sorted(p.name for p in out.iterdir()) == names
    return out / "ontology.graph.json"


# Consumers rely on byte-identical output.
@pytest.mark.parametrize("case", ["pilot", "rich"])
def test_original_producer_bytes(tmp_path: Path, case: str) -> None:
    """Exports equal the golden bytes, and analysis leaves them unchanged."""
    src = GOLD / "rich" if case == "rich" else QUERYING / "assets/examples/closure"
    area = shutil.copytree(src, tmp_path / "area")
    snapshot = GOLD / (case + ".json")
    before = snapshot.read_bytes()
    read(snapshot, snapshot)
    path = publish(area)
    graph = read(path, snapshot)
    assert path.read_bytes() == before
    assert all(e["source"] and e["target"] for e in graph["edges"])
    if case == "pilot":
        outputs = {p: p.read_bytes() for p in path.parent.iterdir()}
        subprocess.run(
            [sys.executable, str(QUERYING / "scripts/modernization.py"), str(area)],
            capture_output=True,
            check=True,
        )
        assert outputs == {p: p.read_bytes() for p in path.parent.iterdir()}
    else:
        assert sum("Formulaire" in n.get("aliases", []) for n in graph["nodes"]) >= 2
        assert graph["summary"]["human_overrides_count"] == 1


# Prove the strict reader can fail.
@pytest.mark.parametrize("change", ["extra", "missing", "type", "reverse"])
def test_reader_negative_controls(tmp_path: Path, change: str) -> None:
    """Each kind of damage to a graph is rejected."""
    original = GOLD / "rich.json"
    g = json.loads(original.read_bytes())
    edge = next(e for e in g["edges"] if e["source"] != e["target"])
    if change == "extra":
        edge["unknown"] = None
    if change == "missing":
        del edge["id"]
    if change == "type":
        edge["source"] = [edge["source"]]
    if change == "reverse":
        edge["source"], edge["target"] = edge["target"], edge["source"]
    candidate = tmp_path / "changed.json"
    candidate.write_text(json.dumps(g))
    with pytest.raises(ValueError):
        read(candidate, original)


# Human decisions must not be lost when evidence changes.
def test_override_survives_conflicting_refresh(tmp_path: Path) -> None:
    """A source refresh and a new conflicting claim leave the override intact."""
    area = shutil.copytree(GOLD / "rich", tmp_path / "area")
    override = (area / "overrides.json").read_bytes()
    publish(area)
    change = run(
        area,
        "workspace.py",
        "check-revision",
        "--source-id",
        "SRC-TRAIN-DECK",
        "--new-revision",
        "2025.2",
    )
    assert "ASN-V1-TRAINING" in change
    sources = area / "sources.yaml"
    sources.write_text(sources.read_text().replace("2024.1", "2025.2"))
    path = publish(area)
    g = json.loads(path.read_bytes())
    assert any(n.get("needs_re_review") for n in g["nodes"])
    assertions = area / "assertions.json"
    claims = json.loads(assertions.read_bytes())
    claims["assertions"].append(
        {
            "id": "ASN-NEW",
            "subject": "form_version:FormV1",
            "relationship": "contradicts",
            "object": "assertion:ASN-V1-POLICY",
            "authority_role": "advisory",
            "established_by": "agent_proposed",
            "evidence_refs": [
                {
                    "source_id": "SRC-TRAIN-DECK",
                    "revision": "2025.2",
                    "excerpt": "Training still says exempt.",
                }
            ],
        }
    )
    assertions.write_text(json.dumps(claims))
    graph = json.loads(publish(area).read_bytes())
    assert (area / "overrides.json").read_bytes() == override
    assert graph["summary"]["resolved_conflicts"][0]["resolved_by_override"] == "OVR-1"
    assert "ASN-NEW" in json.dumps(graph["summary"]["conflicts"])
    assert "ASN-V1-TRAINING" in assertions.read_text()


# File names and contents may be private.
def test_assessment_redacts_and_stays_scoped(tmp_path: Path) -> None:
    """The report gives statuses only and changes no files."""
    cases = [
        "ontology.graph.json",
        "import query_ontology",
        "agent-memory agent-ontology",
        "agent-memory/.apm/skills/building-ontologies",
    ]
    names = []
    for i, value in enumerate(cases):
        name = f"private-{i}.md"
        names.append(name)
        (tmp_path / name).write_text(value + " SENTINEL")
    before = {f: f.read_bytes() for f in tmp_path.iterdir()}
    data = subprocess.run(
        [
            sys.executable,
            str(CORE / "scripts/assess_migration.py"),
            "--root",
            str(tmp_path),
            *names,
            "..",
            ".",
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    assert [r["status"] for r in json.loads(data.stdout)] == [
        "unchanged",
        "update recommended",
        "unresolved",
        "incompatible",
        "unresolved",
        "unresolved",
    ]
    assert all(
        token not in data.stdout + data.stderr
        for token in ("SENTINEL", "private-", str(tmp_path))
    )
    assert before == {f: f.read_bytes() for f in tmp_path.iterdir()}


# Compare two publication folders without naming private files.
def test_external_consumer_directory(tmp_path: Path) -> None:
    """Identical, added and changed files are each reported."""
    script = (
        GOLD.parents[1]
        / ".apm/skills/publishing-ontologies/scripts/check_publication.py"
    )
    a = tmp_path / "before"
    b = tmp_path / "after"
    a.mkdir()
    shutil.copyfile(GOLD / "pilot.json", a / "ontology.graph.json")
    shutil.copytree(a, b)

    # Shared by the three comparisons below.
    def check(code: int) -> dict:
        """Run the publication check, expect exit `code`, and return its report."""
        response = subprocess.run(
            [sys.executable, str(script), str(a), str(b)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert response.returncode == code and "private" not in response.stdout
        return json.loads(response.stdout)

    assert check(0)["identical"]
    (b / "private.json").write_text("{}")
    assert check(1)["added"] == 1
    (b / "ontology.graph.json").write_text("{}")
    assert check(1)["changed"] == 1
