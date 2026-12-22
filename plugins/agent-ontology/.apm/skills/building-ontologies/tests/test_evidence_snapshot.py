"""Purpose: Verify reusable evidence snapshots with invented process sources.
Key Input Dependencies: pytest, evidence_snapshot, structured handoff examples.
Usage: python -m pytest tests/test_evidence_snapshot.py
Index: sample, test_preserve, test_loss, test_bad_inputs, test_import, test_states,
       test_missing_claim, test_unknown, test_fact_context.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_snapshot import project, restore, compare, digest, ingest
from test_structured_handoff import _bundle, _write_area

PROFILE = {"fields": {"tasks": "stage", "tasks.id": "identity", "tasks.after": "requires",
                      "tasks.controls": "gate", "tasks.note": "description", "name": "title"},
           "references": {"tasks.after": "tasks"}, "dynamic": []}


# A generic producer has no dependency on a specialist source schema.
def sample(name: str = "Provision account") -> dict:
    """Create an ordered process with a gate and a reference to an earlier task."""
    return {"name": name, "tasks": [{"id": "review", "controls": []},
             {"id": "execute", "after": ["review"], "controls": ["Owner decision"], "note": None}]}


@pytest.mark.parametrize("name", ["Deploy build", "Provision account", "Review application"])
def test_preserve(name: str) -> None:
    """Preserve order, empty arrays, nulls and direction without promoting the evidence."""
    record = sample(name)
    snapshot = project(record, PROFILE)
    assert restore(snapshot) == record
    assert not compare(record, PROFILE, snapshot)
    assert any(f["predicate"] == "requires" and f["value"] == "review" for f in snapshot["facts"])
    assert "assertions" not in snapshot


# Same counts must not conceal changes in semantic direction or human decisions.
def test_loss() -> None:
    """Identify corrupted facts by path even when the value is unchanged."""
    record = sample()
    snap = project(record, PROFILE)
    next(f for f in snap["facts"] if f["predicate"] == "requires")["predicate"] = "enables"
    assert compare(record, PROFILE, snap)
    snap = project(record, PROFILE)
    snap["facts"].pop()
    assert compare(record, PROFILE, snap)


# Reject dangling references, duplicate identities and unexpected fields.
def test_bad_inputs() -> None:
    """Fail closed when references or field coverage cannot be proved."""
    for change in ({"after": ["missing"]}, {"id": "review"}, {"new": True}):
        record = sample()
        record["tasks"][1].update(change)
        with pytest.raises(ValueError):
            project(record, PROFILE)


# Exercise the existing receiver and its dry-run boundary.
def test_import(tmp_path: Path) -> None:
    """Reopen a persisted snapshot and refuse mismatched record revisions."""
    area, bundle, record = _write_area(tmp_path), _bundle(), sample()
    bundle["scope"]["revision"] = digest(record)
    before = {p: p.read_bytes() for p in area.parent.iterdir()}
    assert ingest(area, bundle, record, PROFILE, True)["ok"]
    assert before == {p: p.read_bytes() for p in area.parent.iterdir()}
    result = ingest(area, bundle, record, PROFILE, False)
    assert result["ok"]
    snapshot = json.loads((area.parent / result["snapshot"]).read_text())
    assert restore(snapshot) == record
    with pytest.raises(ValueError):
        ingest(area, bundle, sample("Changed"), PROFILE, False)


# Preserve a prior revision even if the producer reuses a handoff ID.
def test_states(tmp_path: Path) -> None:
    """Retain separate temporal snapshots without merging their facts."""
    area, bundle = _write_area(tmp_path), _bundle()
    for state in ("historical", "current", "transition", "target"):
        record = sample(state)
        bundle["scope"].update(state=state, revision=digest(record))
        result = ingest(area, bundle, record, PROFILE, False)
        assert result["ok"]
    assert len(list((area.parent / "history").glob("evidence-*.json"))) == 4


# A preserved record is insufficient if the claim store loses its evidence.
def test_missing_claim(tmp_path: Path) -> None:
    """Verify receiver state independently from snapshot reconstruction."""
    from evidence_snapshot import check_area
    area, bundle, record = _write_area(tmp_path), _bundle(), sample()
    bundle["scope"]["revision"] = digest(record)
    assert ingest(area, bundle, record, PROFILE, False)["ok"]
    assert check_area(area, bundle) == []
    (area.parent / "assertions.json").write_text('{"assertions": []}')
    assert "assertions" in check_area(area, bundle)


# Unknown relationships remain source observations with uncertainty attached.
def test_unknown() -> None:
    """Keep directional provenance queryable without affirming the link."""
    record = {"objects": [{"id": "a"}, {"id": "b"}],
              "links": [{"s": "a", "t": "b", "verb": "hosts", "certainty": "unknown", "locator": "doc:3"}]}
    profile = {"fields": {k: k for k in ("objects", "objects.id", "links", "links.s", "links.t",
                                         "links.verb", "links.certainty", "links.locator")},
               "relations": {"links": {"collection": "objects", "source": "s", "target": "t", "predicate": "verb"}},
               "citations": "locator", "qualifier": "certainty"}
    edge = project(record, profile)["links"][0]
    assert edge["qualifier"] == "unknown" and edge["cite"] == "doc:3"


# A qualifier must travel with the answer even when queried outside the area.
def test_fact_context() -> None:
    """Return the enclosing stage certainty and reject altered order."""
    profile = {**PROFILE, "qualifier": "certainty", "fields": {**PROFILE["fields"], "tasks.certainty": "certainty"}}
    record = sample()
    record["tasks"][1]["certainty"] = "inferred"
    projection = project(record, profile)
    gate = next(f for f in projection["facts"] if f["value"] == "Owner decision")
    assert gate["qualifier"] == "inferred"
    projection["links"][0]["object"] = "execute"
    assert compare(record, profile, projection)
