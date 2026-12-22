"""A stale graph must not return evidence whose source is no longer visible."""

import json
import os
from pathlib import Path

import pytest
from query_ontology import main, query_knowledge_area, run_analysis

SECRET = "zebra-token widget depends on store"
OTHER = "gadget uses cache"
BLOCKED = "stale_visibility"


def _claim(aid: str, subject: str, obj: str, sid: str, excerpt: str) -> dict:
    return {
        "id": aid, "subject": subject, "relationship": "depends_on", "object": obj,
        "authority_role": "advisory", "established_by": "parser",
        "evidence_refs": [{"source_id": sid, "revision": "1", "excerpt": excerpt}],
    }


CLAIMS = [
    _claim("A1", "resource:Widget", "resource:Store", "s1", SECRET),
    _claim("A2", "resource:Gadget", "resource:Cache", "s2", OTHER),
]


def _write_registry(area: Path, classes: dict[str, str]) -> None:
    """Write sources.yaml and give it the same timestamp as an old input."""
    rows = "".join(
        f"- id: {sid}\n  title: Title-{sid}\n  revision: '1'\n  export_classification: {cls}\n"
        for sid, cls in classes.items()
    )
    path = area / "sources.yaml"
    path.write_text(f"sources:\n{rows}", encoding="utf-8")
    os.utime(path, (1_000_000, 1_000_000))


def _area(tmp_path: Path, claims: list[dict] | None = None, sources: tuple[str, ...] = ("s1", "s2")) -> Path:
    """Write an area whose graph was exported while every listed source was internal."""
    claims = CLAIMS if claims is None else claims
    concepts = sorted({c[key] for c in claims for key in ("subject", "object")})
    graph = {
        "summary": {"filtered": {"max_classification": "internal"}},
        "nodes": [
            *({"id": c, "type": "resource", "label": c.split(":")[1]} for c in concepts),
            *({"id": f"source:{s}", "type": "source", "label": f"Title-{s}",
               "export_classification": "internal", "revision": "1"} for s in sources),
            *(dict(c, id=f"assertion:{c['id']}", type="assertion") for c in claims),
        ],
        "edges": [
            {"source": c["subject"], "target": c["object"], "type": c["relationship"],
             "assertion_id": c["id"], "direct_concept_edge": True}
            for c in claims
        ],
    }
    (tmp_path / "outputs").mkdir(exist_ok=True)
    (tmp_path / "outputs" / "ontology.graph.json").write_text(json.dumps(graph), encoding="utf-8")
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": claims}), encoding="utf-8")
    (tmp_path / "ontology.yaml").write_text("semantic: {entities: []}\n", encoding="utf-8")
    (tmp_path / "ontology-area.yaml").write_text("id: demo\nname: demo\n", encoding="utf-8")
    _write_registry(tmp_path, {s: "internal" for s in sources})
    return tmp_path / "ontology-area.yaml"


def _assert_blocked(packet: dict) -> None:
    assert packet["ok"] is False
    assert packet["status"] == BLOCKED
    assert set(packet) == {"ok", "status", "message"}
    text = json.dumps(packet)
    for hidden in ("zebra", "Title-", "s1", "Widget", "Store", "A1"):
        assert hidden not in text


def test_visible_area_returns_evidence(tmp_path: Path) -> None:
    packet = query_knowledge_area("Widget", manifest=_area(tmp_path))
    assert packet["ok"] and SECRET in json.dumps(packet)


@pytest.mark.parametrize("kwargs", [{"query": "Widget"}, {"query": "zebra"}, {"query": "", "concept_id": "resource:Widget"}])
def test_reclassified_source_blocks_lookup(tmp_path: Path, kwargs: dict) -> None:
    manifest = _area(tmp_path)
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    _assert_blocked(query_knowledge_area(manifest=manifest, **kwargs))


@pytest.mark.parametrize("op", ["query", "trace-impact", "compare-control", "evidence-gaps", "readiness"])
def test_reclassified_source_blocks_every_operation(tmp_path: Path, op: str) -> None:
    manifest = _area(tmp_path)
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    _assert_blocked(run_analysis(op, query="Widget", manifest=manifest))


@pytest.mark.parametrize("extra", [[], ["--json"], ["--op", "trace-impact"]])
def test_cli_prints_no_evidence(tmp_path: Path, capsys: pytest.CaptureFixture, extra: list[str]) -> None:
    manifest = _area(tmp_path)
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    assert main(["--manifest", str(manifest), "--query", "Widget", *extra]) != 0
    out = capsys.readouterr().out
    assert BLOCKED in out
    assert "zebra" not in out and "Title-" not in out


def test_removed_source_blocks(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    _write_registry(tmp_path, {"s2": "internal"})
    _assert_blocked(query_knowledge_area("Widget", manifest=manifest))


@pytest.mark.parametrize("content", [None, "sources: [", "[]\n"])
def test_unverifiable_registry_blocks(tmp_path: Path, content: str | None) -> None:
    manifest = _area(tmp_path)
    registry = tmp_path / "sources.yaml"
    registry.unlink()
    if content is not None:
        registry.write_text(content, encoding="utf-8")
    _assert_blocked(query_knowledge_area("Widget", manifest=manifest))


def test_claim_that_now_cites_a_restricted_source_blocks(tmp_path: Path) -> None:
    manifest = _area(tmp_path)
    changed = json.loads(json.dumps(CLAIMS))
    changed[0]["evidence_refs"].append({"source_id": "s3", "revision": "1", "excerpt": "new"})
    (tmp_path / "assertions.json").write_text(json.dumps({"assertions": changed}), encoding="utf-8")
    _write_registry(tmp_path, {"s1": "internal", "s2": "internal", "s3": "restricted"})
    _assert_blocked(query_knowledge_area("Widget", manifest=manifest))


def test_reexport_without_hidden_source_restores_the_rest(tmp_path: Path) -> None:
    manifest = _area(tmp_path, claims=[CLAIMS[1]], sources=("s2",))
    _write_registry(tmp_path, {"s1": "restricted", "s2": "internal"})
    packet = query_knowledge_area("Gadget", manifest=manifest)
    assert packet["ok"] and OTHER in json.dumps(packet)
    assert "zebra" not in json.dumps(packet)
