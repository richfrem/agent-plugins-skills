"""Tests for suggest_perspectives.py."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suggest_perspectives import DEFAULT_PERSPECTIVES, KIND_FAMILY, TYPE_FAMILY, family_of, render_yaml, suggest

CONFIG_JS = Path(__file__).resolve().parents[2] / "publishing-ontologies" / "scripts" / "viewer" / "src" / "config.js"


# Read the `key: "value"` pairs of one exported object in config.js.
def _js_map(name: str) -> dict[str, str]:
    text = CONFIG_JS.read_text(encoding="utf-8")
    body = text.split(f"export const {name} = {{", 1)[1].split("};", 1)[0]
    return dict(re.findall(r"(\w+):\s*\"(\w+)\"", body))


# The Python family maps must not drift from the viewer's.
def test_family_maps_match_viewer_config() -> None:
    assert _js_map("TYPE_FAMILY") == TYPE_FAMILY
    assert _js_map("KIND_FAMILY") == KIND_FAMILY


# The default perspectives must match the viewer's default LENSES (key and families).
def test_default_perspectives_match_viewer_config() -> None:
    text = CONFIG_JS.read_text(encoding="utf-8")
    block = text.split("export const LENSES = [", 1)[1].split("];", 1)[0]
    js = {k: re.findall(r"\"(\w+)\"", fams) for k, fams in re.findall(r"key: \"(\w+)\",[^\n]*?families: \[([^\]]*)\]", block)}
    assert js == {key: fams for key, _label, fams in DEFAULT_PERSPECTIVES}


# A kind refines the type; an unknown type falls back to schema like the viewer.
def test_family_of_uses_kind_then_type() -> None:
    assert family_of({"type": "resource", "kind": "platform"}) == "platform"
    assert family_of({"type": "policy"}) == "policy"
    assert family_of({"type": "mystery"}) == "schema"


# Empty perspectives are reported, kept ones list only the families present, and big ones are flagged.
def test_suggest_reports_empty_and_large() -> None:
    nodes = [{"type": "resource", "kind": "platform"}] * 6 + [{"type": "policy"}] * 3 + [{"type": "source"}, {"type": "assertion"}]
    out = suggest(nodes)
    assert out["total_concepts"] == 9
    assert "people" in out["empty_perspectives"] and "areas" in out["empty_perspectives"]
    systems = next(p for p in out["perspectives"] if p["key"] == "systems")
    assert systems["families"] == ["platform"] and systems["concepts"] == 6
    assert [b["key"] for b in out["consider_splitting"]] == ["systems"]
    assert "perspectives:" in render_yaml(out)


# The exporter warns about perspectives the viewer would ignore, and accepts a good block silently.
def test_viewer_warnings() -> None:
    pub_scripts = Path(__file__).resolve().parents[2] / "publishing-ontologies" / "scripts"
    if pub_scripts.is_dir() and str(pub_scripts) not in sys.path:
        sys.path.insert(0, str(pub_scripts))
    from export_ontology_graph import viewer_warnings

    good = {"perspectives": [{"key": "net", "label": "Networks", "families": ["resource", "platform"]}],
            "family_labels": {"schema": "Data models"}}
    assert viewer_warnings(good) == []
    bad = {"perspectives": [{"key": "concepts", "label": "x", "families": ["resource"]},
                            {"key": "z", "label": "Z", "families": ["nonsense"]}, "oops"],
           "family_labels": {"wat": "x"}}
    msgs = viewer_warnings(bad)
    assert any("reserved" in m for m in msgs) and any("unknown families" in m for m in msgs)
    assert any("needs a string" in m for m in msgs) and any("unknown family `wat`" in m for m in msgs)


def test_graph_path_comes_from_the_manifest(tmp_path) -> None:
    from suggest_perspectives import resolve_graph

    manifest = tmp_path / "ontology-area.yaml"
    manifest.write_text("id: demo\npaths: {graph: elsewhere/graph.json}\n")
    assert resolve_graph(str(manifest), None) == tmp_path.resolve() / "elsewhere" / "graph.json"
    manifest.write_text("id: demo\n")
    assert resolve_graph(str(manifest), None) == tmp_path.resolve() / "report" / "ontology.graph.json"
