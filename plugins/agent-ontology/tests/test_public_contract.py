"""Reproduce the pre-upgrade consumer contract without refreshing golden files."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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


def _resolve_script(script):
    for folder in (CORE / "scripts", QUERYING / "scripts", PUBLISHING / "scripts"):
        candidate = folder / script
        if candidate.is_file():
            return candidate
    return CORE / "scripts" / script


def run(area, script, *args):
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


def publish(area):
    run(area, "workflow_gate.py", "finalize", "--no-wave")
    out = area / "outputs"
    assert sorted(p.name for p in out.iterdir()) == [
        "ontology.graph.json",
        "ontology.html",
    ]
    return out / "ontology.graph.json"


@pytest.mark.parametrize("case", ["pilot", "rich"])
def test_original_producer_bytes(tmp_path, case):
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


@pytest.mark.parametrize("change", ["extra", "missing", "type", "reverse"])
def test_reader_negative_controls(tmp_path, change):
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


def test_override_survives_conflicting_refresh(tmp_path):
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


def test_assessment_redacts_and_stays_scoped(tmp_path):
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


def test_external_consumer_directory(tmp_path):
    script = (
        GOLD.parents[1]
        / ".apm/skills/publishing-ontologies/scripts/check_publication.py"
    )
    a = tmp_path / "before"
    b = tmp_path / "after"
    a.mkdir()
    shutil.copyfile(GOLD / "pilot.json", a / "ontology.graph.json")
    shutil.copytree(a, b)

    def check(code):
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
