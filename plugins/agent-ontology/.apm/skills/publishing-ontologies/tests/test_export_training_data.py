"""Offline tests for the chat JSONL training export, on the bundled synthetic area."""

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

import export_training_data as etd

SKILL = Path(__file__).resolve().parents[1]
EXAMPLE = SKILL.parent / "building-ontologies/assets/examples/forms-signature-trace"
TRAINER = Path(__file__).resolve().parents[5] / "dev-utils/.apm/skills/fine-tuning-language-models/scripts"


@pytest.fixture
def area(tmp_path):
    shutil.copytree(EXAMPLE, tmp_path / "area")
    return tmp_path / "area"


@pytest.fixture
def selection():
    return json.loads((SKILL / "assets/training-selection.example.json").read_text())


def approve(area, selection):
    """Refresh every review digest, as a reviewer would after reading the examples."""
    current = {d["id"]: d["digest"] for d in etd.digests(area, selection)}
    for example in selection["examples"]:
        if example["id"] in current:
            example["review"]["digest"] = current[example["id"]]


def edit(area, claim_id, **changes):
    path = area / "assertions.json"
    doc = json.loads(path.read_text())
    next(a for a in doc["assertions"] if a["id"] == claim_id).update(changes)
    path.write_text(json.dumps(doc))


def reasons(area, selection, index=0):
    checked = etd.check_selection(selection)
    return etd.exclusion_reasons(selection["examples"][index], etd.load_area(area, checked["classification"]), checked)


def test_example_exports_verifies_repeats_and_leaves_the_area_alone(area, selection, tmp_path):
    def state():
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in area.rglob("*") if p.is_file()}

    before = state()
    manifest = etd.build(area, selection, tmp_path / "one")
    assert manifest["counts"]["excluded"] == 0
    assert manifest["counts"]["train"] and manifest["counts"]["eval"]
    assert etd.verify(tmp_path / "one") == [] and state() == before
    etd.build(area, selection, tmp_path / "two")
    for name in (*etd.DATA_FILES, "manifest.json"):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()
    with pytest.raises(etd.SelectionError):
        etd.build(area, selection, tmp_path / "one")


def test_trainer_accepts_the_export(area, selection, tmp_path, monkeypatch, capsys):
    if not TRAINER.is_dir():
        pytest.skip("fine-tuning-language-models is not in this checkout")
    monkeypatch.syspath_prepend(str(TRAINER))
    import train

    out = tmp_path / "out"
    etd.build(area, selection, out)
    config = str(TRAINER.parent / "assets/configs/training_config.yaml")
    args = ["--config", config, "--dataset", str(out / "train.jsonl"), "--eval-file", str(out / "eval.jsonl"),
            "--dataset-manifest", str(out / "manifest.json"), "--dry-run"]
    assert train.main(args) == 0
    resolved = json.loads(capsys.readouterr().out)["resolved"]
    assert resolved["dataset"]["status"] == "valid" and resolved["dataset"]["classification"] == "internal"
    assert resolved["blockers"] == []


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"answer": "Different."}, "changed_since_review"),
        ({"review": None}, "not_approved"),
        ({"review": {"outcome": "rejected", "by": "x", "on": "2026-12-06"}}, "not_approved"),
        ({"claims": ["NOPE"]}, "unknown_claim"),
        ({"claims": []}, "malformed_example"),
        ({"claims": ["ASN-CODE-IMPLEMENTS"]}, "unreviewed_claim"),
        ({"claims": ["ASN-V1-POLICY"]}, "undisclosed_dispute"),
        ({"claims": ["ASN-V1-TRAINING"]}, "undisclosed_dispute"),
        ({"classification": "public"}, "restricted_evidence"),
        ({"classification": "restricted"}, "above_ceiling"),
        ({"answer": "Call 250-555-0100."}, "sensitive_text"),
        ({"surprise": 1}, "malformed_example"),
    ],
)
def test_unusable_examples_are_left_out(area, selection, change, reason):
    selection["examples"][0].update(change)
    assert reason in reasons(area, selection)


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"label": "Edited"}, "changed_since_review"),
        ({"status": "disputed"}, "undisclosed_dispute"),
        ({"evidence_refs": [{"source_id": "SRC-PROC-SIGN", "revision": "v2", "excerpt": "Old."}]}, "stale_evidence"),
        ({"evidence_refs": [{"source_id": "SRC-PROC-SIGN", "revision": "v3"}]}, "missing_excerpt"),
    ],
)
def test_claim_changes_reach_the_example(area, selection, change, reason):
    edit(area, "ASN-V2-POLICY", **change)
    assert reason in reasons(area, selection)


def test_superseded_claim_is_left_out(area, selection):
    record = {"id": "OVR-1", "domain": "forms", "target_id": "FormVersion", "statement": "S", "rationale": "R",
              "decided_by": "owner", "decided_on": "2026-12-07", "status": "active",
              "supersedes_assertion_ids": ["ASN-V2-POLICY"]}
    (area / "overrides.json").write_text(json.dumps({"overrides": [record]}))
    assert reasons(area, selection) == ["superseded_claim"]


def test_restricted_source_never_reaches_any_file(area, selection, tmp_path):
    path = area / "sources.yaml"
    doc = yaml.safe_load(path.read_text())
    next(s for s in doc["sources"] if s["id"] == "SRC-DB-SIG-COL")["export_classification"] = "restricted"
    path.write_text(yaml.safe_dump(doc))
    approve(area, selection)
    manifest = etd.build(area, selection, tmp_path / "out")
    assert manifest["counts"]["excluded"] == 1
    text = "".join(p.read_text() for p in (tmp_path / "out").iterdir())
    for secret in ("SRC-DB-SIG-COL", "ALTER TABLE", "signature-storage-retention"):
        assert secret not in text


def test_related_examples_stay_together(area, selection, tmp_path):
    first = selection["examples"][0]
    again = {**copy.deepcopy(first), "id": "reworded", "question": "Is a signature needed on V2 forms?"}
    selection["examples"].append(again)
    approve(area, selection)
    etd.build(area, selection, tmp_path / "out")
    rows = [json.loads(line) for line in (tmp_path / "out/provenance.jsonl").read_text().splitlines()]
    sides = {r["id"]: r["split"] for r in rows}
    # The V1 example cites the same procedure, so all three share one source.
    assert sides["reworded"] == sides["signature-v2"] == sides["signature-v1-disputed"]


def test_near_duplicate_questions_share_a_group():
    def record(name, question):
        example = {"id": name, "question": question, "claims": [name]}
        return {"example": example, "evidence": [{"source_id": name, "excerpt": name}]}

    rows = [record("a", "When does the order ship?"), record("b", "when does the ORDER ship"), record("c", "Who pays?")]
    assert sorted(map(len, etd.cluster(rows, "source"))) == [1, 2]


def test_split_problems_stop_the_export(area, selection, tmp_path):
    pinned = copy.deepcopy(selection)
    pinned["examples"][0]["split"], pinned["examples"][1]["split"] = "train", "eval"
    single = {**selection, "examples": selection["examples"][:1]}
    for broken in (pinned, single):
        with pytest.raises(etd.SelectionError):
            etd.build(area, broken, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "change", [{"destination": "hub"}, {"version": 2}, {"approved_by": " "}, {"examples": []}, {"extra": 1},
               {"split": {"by": "random"}}, {"split": {"eval_fraction": 0.9}}]
)
def test_bad_settings_are_refused(selection, change):
    with pytest.raises(etd.SelectionError):
        etd.check_selection({**selection, **change})


def test_command_line_exit_codes_and_tamper_check(area, selection, tmp_path, capsys):
    selection["examples"][3]["review"] = None
    path = tmp_path / "selection.json"
    path.write_text(json.dumps(selection))
    out = tmp_path / "out"
    assert etd.main(["build", str(area), str(path), str(area / "report/x")]) == 2
    assert etd.main(["build", str(area), str(path), str(out), "--strict"]) == 1
    assert json.loads((out / "exclusions.json").read_text())["excluded"][0]["reasons"] == ["not_approved"]
    assert etd.main(["verify", str(out)]) == 0
    with (out / "train.jsonl").open("a") as f:
        f.write("{}\n")
    assert etd.main(["verify", str(out)]) == 1
    path.write_text("SECRET")
    capsys.readouterr()
    assert etd.main(["build", str(area), str(path), str(tmp_path / "b")]) == 2
    assert "SECRET" not in capsys.readouterr().err
