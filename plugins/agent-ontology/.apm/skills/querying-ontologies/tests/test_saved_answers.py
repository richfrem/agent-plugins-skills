"""Saved answers are matched by meaning, checked before reuse, and never used as evidence."""

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).parent))

import saved_answers
import semantic_index
from claim_search import load_corpus, search_claims
from query_ontology import main
from test_semantic_search import FakeModel
from test_stale_visibility import CLAIMS, _area, _write_registry


@pytest.fixture(autouse=True)
def model(monkeypatch):
    seen: list[str] = []

    class Recorder(FakeModel):
        def embed(self, texts):
            seen.extend(texts)
            return super().embed(texts)

    monkeypatch.setattr(semantic_index, "_load_model", lambda download=False: Recorder())
    monkeypatch.setattr(semantic_index, "_model_sha256", lambda: "fake")
    return seen


def _entry(aid: str = "Q1", question: str = "What does the widget need?", claims=("A1",), **more) -> dict:
    return {"id": aid, "question": question, "summary": "It needs the store.", "claim_ids": list(claims), **more}


def _saved(tmp_path: Path, *entries: dict) -> Path:
    manifest = _area(tmp_path)
    for entry in entries or (_entry(),):
        assert saved_answers.save_answer(entry, manifest)["ok"]
    return manifest


def _top(manifest: Path, question: str = "What does the widget need?") -> dict:
    return saved_answers.ask(question, manifest=manifest)["saved_answers"]["candidates"][0]


def _regraph(tmp_path: Path, change) -> None:
    path = tmp_path / "report" / "ontology.graph.json"
    graph = json.loads(path.read_text())
    change(graph)
    path.write_text(json.dumps(graph))


def test_exact_question_with_unchanged_evidence_is_ready_to_reuse(tmp_path: Path) -> None:
    packet = saved_answers.ask("what does the WIDGET need?", manifest=_saved(tmp_path))
    assert packet["next_step"] == "reuse_saved_answer" and packet["claims"] is None


def test_paraphrase_is_offered_but_must_be_confirmed(tmp_path: Path) -> None:
    packet = saved_answers.ask("Requirements of a gizmo", manifest=_saved(tmp_path))
    top = packet["saved_answers"]["candidates"][0]
    assert top["id"] == "Q1" and top["scores"]["semantic"] > 0.9
    assert top["same_question"] == "confirm" and packet["claims"]["ok"]


def test_misleading_near_match_never_replaces_claim_search(tmp_path: Path) -> None:
    packet = saved_answers.ask("What does the widget not need?", manifest=_saved(tmp_path))
    assert packet["next_step"] == "confirm_a_candidate_or_answer_from_claims" and packet["claims"]["results"]


def test_returns_at_most_three_candidates_exact_first(tmp_path: Path) -> None:
    manifest = _saved(tmp_path, *(_entry(f"Q{i}", f"Widget question number {i}") for i in range(5)))
    found = saved_answers.ask("Widget question number 4", manifest=manifest)["saved_answers"]["candidates"]
    assert len(found) == 3 and found[0]["id"] == "Q4" and found[0]["scores"]["exact"]


def test_changed_claim_text_sends_the_answer_to_review(tmp_path: Path) -> None:
    manifest = _saved(tmp_path)
    changed = json.loads(json.dumps(CLAIMS))
    changed[0]["evidence_refs"][0]["excerpt"] = "the widget now needs nothing"
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": changed}))
    top = _top(manifest)
    assert top["automatic_checks"] == "review" and any("evidence it cites has changed" in r for r in top["review_reasons"])


def test_override_and_missing_evidence_check_need_review(tmp_path: Path) -> None:
    manifest = _saved(tmp_path)
    doc = json.loads((tmp_path / "answers.json").read_text())
    del doc["answers"][0]["evidence_digest"]
    (tmp_path / "answers.json").write_text(json.dumps(doc))
    assert any("without an evidence check" in r for r in _top(manifest)["review_reasons"])
    _regraph(tmp_path, lambda g: next(n for n in g["nodes"] if n["id"] == "assertion:A1").update(superseded_by_override="O1"))
    assert any("override replaced" in r for r in _top(manifest)["review_reasons"])


def test_reclassified_source_hides_the_answer(tmp_path: Path, model: list[str]) -> None:
    manifest = _saved(tmp_path, _entry(summary="zebra detail"), _entry("Q2", "What does the gadget use?", ["A2"]))
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    assert saved_answers.ask("widget", manifest=manifest)["status"] == "stale_visibility"

    def drop(graph):
        graph["nodes"] = [n for n in graph["nodes"] if n["id"] not in ("assertion:A1", "source:s1")]
        graph["edges"] = [e for e in graph["edges"] if e["assertion_id"] != "A1"]

    _regraph(tmp_path, drop)
    model.clear()
    packet = saved_answers.ask("What does the widget need?", manifest=manifest)
    assert packet["saved_answers"]["withheld"] == 1
    assert "zebra" not in json.dumps(packet) and "Q1" not in json.dumps(packet)
    saved_answers.refresh_questions(load_corpus(manifest)[0])
    with np.load(tmp_path / "search-index" / "questions.npz", allow_pickle=False) as data:
        assert not any("Q1" in str(data[k]) for k in data.files)
    clash = saved_answers.save_answer(_entry("Q9", claims=["A2"]), manifest)
    assert not clash["ok"] and "Q1" not in clash["message"]


def test_saving_updates_questions_only(tmp_path: Path, model: list[str]) -> None:
    manifest = _saved(tmp_path)
    corpus = load_corpus(manifest)[0]
    claims = semantic_index.index_path(tmp_path)
    semantic_index.build_index(corpus["passages"], corpus["ceiling"], claims)
    before = (claims.read_bytes(), claims.stat().st_mtime_ns)
    model.clear()
    result = saved_answers.save_answer(_entry("Q2", "What does the gadget use?", ["A2"]), manifest)
    assert result["question_index"] == "refreshed (1 newly embedded)" and model == ["What does the gadget use?"]
    assert (claims.read_bytes(), claims.stat().st_mtime_ns) == before


def test_saved_answers_never_appear_in_claim_results(tmp_path: Path) -> None:
    manifest = _saved(tmp_path, _entry(summary="kangaroo", question="kangaroo?"))
    assert search_claims("kangaroo", manifest=manifest)["status"] == "no_match"
    assert "kangaroo" not in json.dumps(load_corpus(manifest)[0]["passages"])


@pytest.mark.parametrize(("change", "message"), [
    ({"status": "validated"}, "only a person"),
    ({"claim_ids": ["NOPE"]}, "unknown"),
    ({"claim_ids": []}, "missing `claim_ids`"),
    ({"extra": 1}, "unknown field"),
    ({"id": "Q2"}, "already saved as Q1"),
])
def test_bad_entries_are_refused_and_change_nothing(tmp_path: Path, change: dict, message: str) -> None:
    manifest = _saved(tmp_path)
    before = (tmp_path / "answers.json").read_bytes()
    result = saved_answers.save_answer({**_entry(), **change}, manifest)
    assert not result["ok"] and message in result["message"]
    assert (tmp_path / "answers.json").read_bytes() == before


@pytest.mark.parametrize("escaped", [True, False])
def test_saving_leaves_other_entries_byte_identical(tmp_path: Path, escaped: bool) -> None:
    manifest = _saved(tmp_path, _entry(summary="one \u2014 two"))
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")), indent=2, ensure_ascii=escaped), encoding="utf-8")
    before = path.read_text(encoding="utf-8").rsplit("\n    }", 1)[0]
    assert saved_answers.save_answer(_entry("Q2", "Gadget?", ["A2"]), manifest)["ok"]
    assert path.read_text(encoding="utf-8").startswith(before)


def test_validated_answer_is_never_overwritten(tmp_path: Path) -> None:
    manifest = _saved(tmp_path)
    path = tmp_path / "answers.json"
    path.write_text(path.read_text().replace("llm_generated", "validated"))
    assert "never overwritten" in saved_answers.save_answer(_entry(), manifest)["message"]


def test_without_embeddings_word_matching_still_works(tmp_path: Path, monkeypatch) -> None:
    def missing(download=False):
        raise semantic_index.IndexUnavailable("no packages")

    monkeypatch.setattr(semantic_index, "_load_model", missing)
    manifest = _area(tmp_path)
    assert "not refreshed" in saved_answers.save_answer(_entry(), manifest)["question_index"]
    saved = saved_answers.ask("widget need", manifest=manifest)["saved_answers"]
    assert saved["semantic_matching"] is False and saved["fallback_reason"] and saved["candidates"][0]["scores"]["keyword"] > 0


def test_rewordings_add_claims(tmp_path: Path) -> None:
    packet = saved_answers.ask("widget", manifest=_area(tmp_path), also=["gadget"], strategy="lexical")
    assert {r["id"] for r in packet["claims"]["results"]} == {"A1", "A2"}


def test_command_line_ask_and_unreadable_answers(tmp_path: Path, capsys) -> None:
    manifest = _saved(tmp_path)
    assert main(["--manifest", str(manifest), "--op", "ask", "--query", "What does the widget need?", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["next_step"] == "reuse_saved_answer"
    (tmp_path / "answers.json").write_text("{broken")
    packet = saved_answers.ask("widget", manifest=manifest)
    assert packet["next_step"] == "answer_from_claims" and "could not be read" in packet["saved_answers"]["fallback_reason"]


def test_schema_and_script_allow_the_same_fields() -> None:
    schema = json.loads((Path(__file__).parents[2] / "publishing-ontologies/assets/answers.schema.json").read_text())
    item = schema["properties"]["answers"]["items"]
    if "$ref" in item:
        item = schema["$defs"][item["$ref"].split("/")[-1]]
    assert set(item["properties"]) == saved_answers.ALLOWED_FIELDS


def test_review_prompt_is_filled_in_outside_the_area(tmp_path: Path) -> None:
    """The prompt names the question, saved answer and commands; braces in an answer stay as they are."""
    manifest = _saved(tmp_path, _entry(summary="Use {repo} literally."))
    out = tmp_path.parent / f"{tmp_path.name}-review"
    manifest.write_text("id: demo\nname: demo\npaths:\n  ontology: ontology.yaml\n  sources: sources.yaml\n"
                        "  assertions: assertions.json\n  graph: report/ontology.graph.json\n", encoding="utf-8")
    (tmp_path / "ontology.yaml").write_text(
        "competency_questions: [{id: CQ1, question: q}]\nsemantic: {entities: []}\n", encoding="utf-8")
    done = saved_answers.review_prompt(manifest, tmp_path, out, "Q1", None, "search-files")
    text = (out / "prompt.md").read_text(encoding="utf-8")
    assert done["ok"] and "What does the widget need?" in text and "Use {repo} literally." in text
    assert 'search-files "WORDS"' in text and "{claim_search}" not in text and "{output_dir}" not in text
    assert (out / "node_ids.txt").exists() and (out / "cqs.txt").exists()
    assert saved_answers.review_prompt(manifest, tmp_path, out, None, "A new one?", None)["saved_status"] is None
    assert '"none": none' in (out / "prompt.md").read_text(encoding="utf-8")
    assert saved_answers.review_prompt(manifest, tmp_path, out, "Nope", None, None)["status"] == "not_found"
    assert saved_answers.review_prompt(manifest, tmp_path, manifest.parent / "x", "Q1", None, None)["status"] == "invalid_out_dir"
