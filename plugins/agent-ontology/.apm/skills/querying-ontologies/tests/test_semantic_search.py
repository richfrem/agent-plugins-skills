"""Vector search uses only visible claims and falls back openly. A fake model keeps this offline."""

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).parent))

import semantic_index
from claim_search import alternate, load_corpus, search_claims
from test_stale_visibility import CLAIMS, _area, _claim, _write_registry

GROUPS = (("widget", "gizmo"), ("cache", "memory"), ("depends",))


class FakeModel:
    """Embeds by word group, so 'gizmo' is close to 'widget'."""

    def embed(self, texts):
        return [[float(any(w in t.lower() for w in g)) for g in GROUPS] + [0.1] for t in texts]

    query_embed = embed


@pytest.fixture(autouse=True)
def _fake_model(monkeypatch):
    monkeypatch.setattr(semantic_index, "_load_model", lambda download=False: FakeModel())
    monkeypatch.setattr(semantic_index, "_model_sha256", lambda: "fake")


def _build(manifest: Path) -> None:
    corpus, err = load_corpus(manifest)
    assert err is None
    semantic_index.build_index(corpus["passages"], corpus["ceiling"], semantic_index.index_path(manifest.parent))


def test_semantic_finds_a_different_word_and_keeps_citations(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    _build(manifest)
    assert search_claims("gizmo", manifest=manifest)["status"] == "no_match"
    for strategy in ("semantic", "hybrid"):
        packet = search_claims("gizmo", manifest=manifest, strategy=strategy)
        assert [r["id"] for r in packet["results"]] == ["A1"]
        assert packet["results"][0]["evidence"][0]["source_id"] == "s1"


def test_unrelated_question_returns_nothing(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    _build(manifest)
    assert search_claims("kangaroo", manifest=manifest, strategy="semantic")["status"] == "no_match"


def test_missing_or_outdated_index_falls_back_openly(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    packet = search_claims("widget", manifest=manifest, strategy="hybrid")
    assert packet["strategy"] == "lexical" and packet["fallback_reason"] and packet["results"]
    assert search_claims("widget", manifest=manifest, strategy="semantic")["status"] == "semantic_unavailable"
    _build(manifest)
    changed = json.loads(json.dumps(CLAIMS))
    changed[0]["evidence_refs"][0]["excerpt"] = "same id, new text"
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": changed}))
    assert "does not match" in search_claims("widget", manifest=manifest, strategy="hybrid")["fallback_reason"]


def test_corrupt_index_falls_back(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    _build(manifest)
    semantic_index.index_path(tmp_path).write_bytes(b"broken")
    assert "unreadable" in search_claims("widget", manifest=manifest, strategy="hybrid")["fallback_reason"]


def test_hidden_source_blocks_before_the_index_is_used(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    _build(manifest)
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    for strategy in ("semantic", "hybrid"):
        assert search_claims("gizmo", manifest=manifest, strategy=strategy)["status"] == "stale_visibility"


def test_superseded_claims_are_neither_indexed_nor_returned(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    path = tmp_path / "outputs" / "ontology.graph.json"
    graph = json.loads(path.read_text())
    next(n for n in graph["nodes"] if n["id"] == "assertion:A1")["superseded_by_override"] = "O1"
    path.write_text(json.dumps(graph))
    _build(manifest)
    assert "A1" not in load_corpus(manifest)[0]["passages"]
    assert search_claims("widget", manifest=manifest, strategy="hybrid")["status"] == "no_match"


def test_exact_id_comes_first(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    _build(manifest)
    for strategy in ("lexical", "hybrid"):
        assert search_claims("A2 widget", manifest=manifest, strategy=strategy)["results"][0]["id"] == "A2"


def test_repeated_evidence_is_shown_once(tmp_path: Path) -> None:
    twin = _claim("A3", "resource:Widget", "resource:Cache", "s1", CLAIMS[0]["evidence_refs"][0]["excerpt"])
    packet = search_claims("widget store", manifest=_area(tmp_path, claims=[*CLAIMS, twin]))
    assert [(r["id"], r["same_evidence_ids"]) for r in packet["results"]] == [("A1", ["A3"])]


def test_alternate_keeps_a_claim_strong_in_one_list() -> None:
    assert alternate(["a", "b"], ["c", "b", "d"]) == ["a", "c", "b", "d"]
