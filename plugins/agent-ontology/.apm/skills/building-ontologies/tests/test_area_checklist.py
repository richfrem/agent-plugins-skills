"""
Purpose:
    Tests for `area_checklist.py`: every stage is always listed, facts are ticked
    from the area files, judgement is never ticked, and nothing is written.

Key Input Dependencies:
    - area_checklist.py in `scripts/`; the design fixture in test_area_design.py; PyYAML.

Usage:
    python3 -m pytest tests/test_area_checklist.py -q

Index:
    _rows                              checklist rows of an area, by text
    _finish                            fill an area so every checkable item is done
    test_new_area_lists_every_stage    an empty area still shows the whole list
    test_area_without_design_still_gets_a_checklist  older areas work
    test_gaps_close_as_work_is_done    open items become done; nothing is written
    test_each_gap_reopens_its_item     one missing thing opens one item
    test_judgement_is_never_ticked     items no script can settle stay visible
    test_a_result_ticks_its_item_until_its_files_change  results expire with their files
    test_changed_source_file_reopens_the_source_check  source content counts, not only the registry
    test_empty_results_and_user_decisions_are_refused  no bare "done", no approvals
    test_every_judgement_can_be_recorded  every [?] item has a key
    test_every_guide_and_script_exists  the pointers in the list resolve
    test_command_line                  Markdown, --open, --json and a bad file
"""

import json
import re
from pathlib import Path

import area_checklist as ac
import pytest
import yaml
from test_area_design import _area

SKILLS = Path(__file__).resolve().parents[2]
VECTOR_SCRIPTS = {"check_vector.py"}


def _rows(manifest: Path) -> dict[str, dict]:
    """Return {text: row}."""
    return {row["text"]: row for rows in ac.build(manifest, manifest.parent.parent).values() for row in rows}


def _finish(manifest: Path) -> Path:
    """Write the files a finished area has and return its folder."""
    area = manifest.parent
    claim = {"id": "A", "subject": "domain:Orders", "object": "policy:Pay", "review": {"outcome": "validated"}}
    for name, data in {
        "assertions.json": {"assertions": [claim]}, "vector_manifest.json": {"root": "..", "include": ["docs/"]},
        "answers.json": {"answers": [{"id": "ANS", "cq_id": "CQ1", "export_fingerprint": "f1", "evidence_digest": "d"}]},
        "report/ontology.graph.json": {"summary": {"export_fingerprint": "f1"}},
    }.items():
        (area / name).parent.mkdir(exist_ok=True)
        (area / name).write_text(json.dumps(data), encoding="utf-8")
    (area / "ontology.yaml").write_text("competency_questions: [{id: CQ1}]\n", encoding="utf-8")
    (area / "sources.yaml").write_text("sources: [{id: S1, locator: docs/a.md}]\n", encoding="utf-8")
    (area / "search-index").mkdir()
    for name in ("claims.npz", "questions.npz", "source-files.1.npz"):
        (area / "search-index" / name).touch()
    return area


def test_new_area_lists_every_stage(tmp_path: Path) -> None:
    """Domains, names, aliases, relationships, lookups, answers and the report are all there."""
    text = ac.to_markdown(ac.build(_area(tmp_path), tmp_path)).lower()
    for word in ("domains", "common name", "aliases", "relationship", "saved twice", "disagreements", "source-file search",
                 "competency question", "test questions", "quotes", "reload the report"):
        assert word in text
    rows = _rows(_area(tmp_path))
    assert rows["Every knowledge source has been read"]["state"] == ac.OPEN
    assert rows["A person reviewed the claims"]["state"] == ac.OPEN
    assert rows["The user agreed the diagram"]["state"] == ac.USER


def test_area_without_design_still_gets_a_checklist(tmp_path: Path) -> None:
    """The design is one open item; the rest of the list is unchanged."""
    manifest = _area(tmp_path)
    before = list(ac.build(manifest, tmp_path))
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    del doc["design"]
    manifest.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert list(ac.build(manifest, tmp_path)) == before
    assert _rows(manifest)["The design is complete"]["state"] == ac.OPEN


def test_gaps_close_as_work_is_done(tmp_path: Path) -> None:
    """A finished area has no open item, and building the list writes nothing."""
    manifest = _area(tmp_path)
    area = _finish(manifest)
    before = {p: p.read_bytes() for p in area.rglob("*") if p.is_file()}
    assert [text for text, row in _rows(manifest).items() if row["state"] == ac.OPEN] == []
    assert {p: p.read_bytes() for p in area.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize(("name", "content", "expected", "why"), [
    ("assertions.json", {"assertions": [{"id": "A", "subject": "resource:X", "review": {"outcome": "validated"}}]}, "Domains are decided", "0 found"),
    ("answers.json", {"answers": [{"id": "ANS", "cq_id": "CQ1", "export_fingerprint": "f1"}]},
     "Every answer was saved with the script, which updates the question search", "saved another way: ANS"),
    ("assertions.json", {"assertions": [{"id": "A", "subject": "domain:X", "review": {"outcome": "validated"},
                                         "evidence_refs": [{"source_id": "S1", "excerpt": "Not in the file."}]}]},
     "Saved quotes are still in their files", "1 not found: A"),
    ("answers.json", {"answers": []}, "Every competency question has a saved answer", "missing: CQ1"),
    ("answers.json", {"answers": [{"id": "ANS", "cq_id": "CQ1", "export_fingerprint": "old", "evidence_digest": "d"}]},
     "Saved answers were rechecked since the ontology last changed", "1 of 1 need a recheck"),
    ("vector_manifest.json", {"root": "..", "include": ["other"]}, "Search files are built", "docs is not in vector_manifest.json"),
    ("sources.yaml", {"sources": []}, "Every knowledge source has been read", "No claims have been taken from `Manual`"),
    ("scratch/audit.json", {}, "Check results and trial copies were deleted", "scratch/ is still there"),
])
def test_each_gap_reopens_its_item(tmp_path: Path, name: str, content: dict, expected: str, why: str) -> None:
    """Exactly the affected item opens, with the reason."""
    manifest = _area(tmp_path)
    target = _finish(manifest) / name
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(content), encoding="utf-8")
    opened = {text: row["why"] for text, row in _rows(manifest).items() if row["state"] == ac.OPEN}
    assert opened == {expected: why}


def test_judgement_is_never_ticked(tmp_path: Path) -> None:
    """Names, aliases and relationships stay visible even when everything else is done."""
    manifest = _area(tmp_path)
    _finish(manifest)
    rows = _rows(manifest)
    for text in ("Each concept has one common name", "Other names for the same thing are recorded as aliases",
                 "Each relationship reads as a true sentence, in the right direction", "Every fact has a claim, a file or an opened outside source"):
        assert rows[text]["state"] == ac.JUDGE
        assert text in ac.to_markdown(ac.build(manifest, tmp_path), open_only=True)


def test_a_result_ticks_its_item_until_its_files_change(tmp_path: Path) -> None:
    """A recorded result counts only for the files it was based on, and never for another item."""
    manifest = _area(tmp_path)
    area = _finish(manifest)
    text = "Other names for the same thing are recorded as aliases"
    assert ac.record(manifest, tmp_path, "aliases", "Compared 4 names; none are aliases")["ok"]
    rows = _rows(manifest)
    assert rows[text]["state"] == ac.DONE and "Compared 4 names" in rows[text]["why"]
    assert rows["Each concept has one common name"]["state"] == ac.JUDGE
    (area / "answers.json").write_text('{"answers": []}', encoding="utf-8")
    assert _rows(manifest)[text]["state"] == ac.DONE
    (area / "aliases.json").write_text('{"policy:Pay": []}', encoding="utf-8")
    assert _rows(manifest)[text]["state"] == ac.JUDGE and "files changed since" in _rows(manifest)[text]["why"]


def test_changed_source_file_reopens_the_source_check(tmp_path: Path) -> None:
    """The source check depends on the source files themselves, not only on the registry."""
    manifest = _area(tmp_path)
    _finish(manifest)
    (tmp_path / "docs" / "a.md").write_text("one", encoding="utf-8")
    ac.record(manifest, tmp_path, "changed-sources", "One source compared; it is unchanged")
    text = "Sources that changed since last time were found and agreed"
    assert _rows(manifest)[text]["state"] == ac.DONE
    (tmp_path / "docs" / "a.md").write_text("two", encoding="utf-8")
    assert _rows(manifest)[text]["state"] == ac.JUDGE


@pytest.mark.parametrize(("key", "result"), [("aliases", "done"), ("nope", "Checked all of it carefully"), ("review", "The user approved every claim")])
def test_empty_results_and_user_decisions_are_refused(tmp_path: Path, key: str, result: str) -> None:
    """A bare 'done', an unknown item and a decision that belongs to the user are not saved."""
    manifest = _area(tmp_path)
    assert not ac.record(manifest, tmp_path, key, result)["ok"]
    assert not (manifest.parent / ac.RECORD_FILE).exists()


def test_every_judgement_can_be_recorded(tmp_path: Path) -> None:
    """Each [?] item has a key, and each key belongs to one item."""
    keys = [row["key"] for row in _rows(_area(tmp_path)).values() if row["key"]]
    assert sorted(keys) == sorted(ac.BASED_ON)
    assert all(row["key"] for row in _rows(_area(tmp_path)).values() if row["state"] == ac.JUDGE)


def test_every_guide_and_script_exists(tmp_path: Path) -> None:
    """A renamed guide or script breaks this test, not the reader."""
    for row in _rows(_area(tmp_path)).values():
        named = re.match(r"([a-z]+-[a-z-]+):", row["how"])
        skill = SKILLS / (named.group(1) if named and (SKILLS / named.group(1)).is_dir() else "building-ontologies")
        for guide in re.findall(r"references/[\w-]+\.md", row["how"]):
            assert (skill / guide).is_file() or named and named.group(1) == ac.VECTOR, row
        for script in set(re.findall(r"\b\w+\.py", row["how"])) - VECTOR_SCRIPTS:
            assert list(SKILLS.glob(f"*/scripts/{script}")), row


def test_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """All output forms work, and an unreadable area is an error."""
    manifest = _area(tmp_path)
    _finish(manifest)
    assert ac.main(["--manifest", str(manifest)]) == 0
    assert "- [x] Domains are decided" in capsys.readouterr().out
    assert ac.main(["--manifest", str(manifest), "--open"]) == 0
    assert "- [x]" not in capsys.readouterr().out
    assert ac.main(["--manifest", str(manifest), "--json"]) == 0
    assert "1. Plan" in json.loads(capsys.readouterr().out)
    manifest.write_text("a: [", encoding="utf-8")
    assert ac.main(["--manifest", str(manifest)]) == 2


def test_a_declined_answer_check_can_be_recorded(tmp_path: Path) -> None:
    """A skip closes the item, says it was skipped, and lapses when the facts change."""
    manifest = _area(tmp_path)
    area = _finish(manifest)
    (area / "answers.json").write_text(json.dumps({"answers": [{"id": "ANS", "cq_id": "CQ1", "export_fingerprint": "old",
                                                                "evidence_digest": "d"}]}), encoding="utf-8")
    text = "Saved answers were rechecked since the ontology last changed"
    assert _rows(manifest)[text]["state"] == ac.OPEN
    assert ac.record(manifest, tmp_path, ac.SKIP_KEY, "Skipped one answer at the user's request")["ok"]
    row = _rows(manifest)[text]
    assert row["state"] == ac.DONE and row["why"].startswith("skipped by the user")
    (area / "assertions.json").write_text('{"assertions": []}', encoding="utf-8")
    assert _rows(manifest)[text]["state"] == ac.OPEN
