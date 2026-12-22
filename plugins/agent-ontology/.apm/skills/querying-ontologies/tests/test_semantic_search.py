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


def test_rebuild_embeds_only_changed_claims(tmp_path: Path) -> None:
    corpus = load_corpus(_area(tmp_path))[0]
    target = tmp_path / "claims.npz"
    passages = corpus["passages"]
    assert semantic_index.build_index(passages, "internal", target)["embedded"] == 2
    assert semantic_index.build_index(passages, "internal", target)["embedded"] == 0
    changed = {**passages, "A1": ["gizmo is new text"]}
    assert semantic_index.build_index(changed, "internal", target)["embedded"] == 1
    fresh = tmp_path / "fresh.npz"
    semantic_index.build_index(changed, "internal", fresh)
    with np.load(target) as reused, np.load(fresh) as full:
        assert np.allclose(reused["vectors"], full["vectors"]) and (reused["owners"] == full["owners"]).all()
    semantic_index.build_index({"A2": passages["A2"]}, "internal", target)
    with np.load(target) as pruned:
        assert pruned["owners"].tolist() == ["A2"]


def test_different_model_files_reuse_nothing(tmp_path: Path, monkeypatch) -> None:
    passages = load_corpus(_area(tmp_path))[0]["passages"]
    target = tmp_path / "claims.npz"
    semantic_index.build_index(passages, "internal", target)
    monkeypatch.setattr(semantic_index, "_model_sha256", lambda: "other")
    assert semantic_index.build_index(passages, "internal", target)["embedded"] == 2


@pytest.mark.parametrize(("before", "after"), [
    (None, "*\n"), ("*.tmp\n!keep.md", "*.tmp\n!keep.md\nclaims.npz\n"), ("*\n!notes.md\n", "*\n!notes.md\n"),
])
def test_existing_gitignore_is_preserved(tmp_path: Path, before: str | None, after: str) -> None:
    if before is not None:
        (tmp_path / ".gitignore").write_text(before)
    semantic_index.build_index({"A1": ["widget"]}, "internal", tmp_path / "claims.npz")
    assert (tmp_path / ".gitignore").read_text() == after
