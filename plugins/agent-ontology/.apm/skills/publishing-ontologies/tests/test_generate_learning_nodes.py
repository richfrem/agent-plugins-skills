"""Tests for the learning resource: the bundled seed, area overrides in the export, and the media contract.

Run:
    python3 -m pytest plugins/agent-ontology/.apm/skills/building-ontologies/scripts/test_generate_learning_nodes.py -q
"""
from __future__ import annotations

import copy
import re
import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
BUILDING_DIR = SKILL_DIR.parent / "building-ontologies"
EXPORTER = SCRIPTS_DIR / "export_ontology_graph.py"
FORMS_DIR = BUILDING_DIR / "assets" / "examples" / "forms-signature-trace"


def _run(script: Path, *args: str) -> tuple[int, str, str]:
    """Run `script` with `args` under the current Python interpreter."""
    proc = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


# Every export carries the bundled learning seed; an area override merges menus, nodes and links by id.
def test_export_includes_learning_seed_and_area_override(tmp_path: Path) -> None:
    """Seed always present under overview.learning; override wins per field and keeps governance history."""
    area = tmp_path / "area"
    shutil.copytree(FORMS_DIR, area)
    out = tmp_path / "g.json"
    rc, _, err = _run(EXPORTER, "--manifest", str(area / "ontology-area.yaml"), "--out-json", str(out))
    assert rc == 0, err
    learning = json.loads(out.read_text(encoding="utf-8"))["overview"]["learning"]
    seed = json.loads((SKILL_DIR / "assets" / "learning-nodes.seed.json").read_text(encoding="utf-8"))
    assert [n["id"] for n in learning["nodes"]] == [n["id"] for n in seed["nodes"]]
    assert "area_override" not in learning

    override = {
        "menus": [{"id": "local", "label": "Local topics", "order": 7, "parent_id": None}],
        "nodes": [
            {"id": "ontology", "analogy": "A shared floor plan.", "governance": {"version": "2.1.0", "change_summary": "Area wording."}},
            {"id": "local-rule", "title": "Local rule", "menu_id": "local", "question": "Q?", "definition": "D.", "analogy": "A.",
             "key_terms": [], "worked_example": {"scenario": "S.", "takeaway": "T."}},
        ],
        "meta_edges": [{"id": "e1", "source": "taxonomy", "target": "ontology", "relation": "feeds"},
                       {"id": "e-local", "source": "local-rule", "target": "ontology", "relation": "serves"}],
    }
    (area / "learning-nodes.override.json").write_text(json.dumps(override), encoding="utf-8")
    rc, _, err = _run(EXPORTER, "--manifest", str(area / "ontology-area.yaml"), "--out-json", str(out))
    assert rc == 0, err
    learning = json.loads(out.read_text(encoding="utf-8"))["overview"]["learning"]
    nodes = {n["id"]: n for n in learning["nodes"]}
    assert learning["area_override"] is True
    assert nodes["ontology"]["analogy"] == "A shared floor plan."
    assert nodes["ontology"]["definition"] == next(n for n in seed["nodes"] if n["id"] == "ontology")["definition"]
    assert nodes["ontology"]["governance"]["version"] == "2.1.0"
    assert nodes["ontology"]["governance"]["history"][0]["version"] == "2.0.0"
    assert "local-rule" in nodes and any(m["id"] == "local" for m in learning["menus"])
    edges = {e["id"]: e for e in learning["meta_edges"]}
    assert edges["e1"]["relation"] == "feeds" and "e-local" in edges

    # A broken override is reported and ignored, never fatal.
    (area / "learning-nodes.override.json").write_text(json.dumps({"nodes": [{"id": "x", "menu_id": "nope"}]}), encoding="utf-8")
    rc, _, err = _run(EXPORTER, "--manifest", str(area / "ontology-area.yaml"), "--out-json", str(out))
    assert rc == 0 and "learning override ignored" in err
    assert "area_override" not in json.loads(out.read_text(encoding="utf-8"))["overview"]["learning"]


# Image media must be offline (data URI or relative path) and carry alt, caption and repaired_from.
def test_learning_media_contract_and_patch_history(tmp_path: Path) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    from generate_learning_nodes import upsert_node, validate_nodes_doc

    seed = json.loads((SKILL_DIR / "assets" / "learning-nodes.seed.json").read_text(encoding="utf-8"))
    doc = copy.deepcopy(seed)
    doc["nodes"][0]["media"] = [{"kind": "image", "src": "https://example.org/x.png", "alt": ""}]
    errs = " ".join(validate_nodes_doc(doc))
    assert "alt" in errs and "data URI or a relative path" in errs and "caption" in errs and "repaired_from" in errs
    doc["nodes"][0]["media"] = [{"kind": "image", "src": "media/x.png", "alt": "A", "caption": "C", "repaired_from": "R"}]
    assert validate_nodes_doc(doc) == []
    patched = upsert_node(copy.deepcopy(seed), {"id": "ontology", "governance": {"version": "2.2.0"}})
    gov = next(n for n in patched["nodes"] if n["id"] == "ontology")["governance"]
    assert gov["version"] == "2.2.0" and gov["history"][0]["version"] == "2.0.0"


# The reality nodes each carry a diagram; Mermaid is pre-rendered into the page and images are embedded offline.
def test_reality_nodes_have_offline_media() -> None:
    seed = json.loads((SKILL_DIR / "assets" / "learning-nodes.seed.json").read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in seed["nodes"]}
    added = ["textbook-vs-reality", "normative-spectrum", "gap-inference", "governance-drift", "meta-ontology-evolution"]
    edge_ends = {e["source"] for e in seed["meta_edges"]} | {e["target"] for e in seed["meta_edges"]}
    mermaid = []
    for nid in added:
        assert nodes[nid]["media"], nid
        assert nid in edge_ends, nid
        for m in nodes[nid]["media"]:
            if m["kind"] == "image":
                assert m["src"].startswith("data:image/") and m["alt"] and m["caption"] and m["repaired_from"]
            else:
                mermaid.append(m["mermaid"])
    template = (SKILL_DIR / "assets" / "viewer-template.html").read_text(encoding="utf-8")
    block = re.search(r'<template id="learning-media">(.*?)</template>', template, re.S).group(1)
    assert block.count("<svg") == len({*mermaid, *(m["mermaid"] for n in seed["nodes"] for m in n.get("media", []) if m["kind"] == "mermaid")})


# The learning view can be written on its own, without an area, and leaves out the area-proof topic.
def test_standalone_learning_page(tmp_path: Path) -> None:
    out = tmp_path / "learn.html"
    rc, stdout, err = _run(SCRIPTS_DIR / "export_learning_page.py", "--out", str(out))
    assert rc == 0, err
    html = out.read_text(encoding="utf-8")
    payload = json.loads(re.search(r'<script id="ontology-graph-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert payload["mode"] == "learning" and payload["nodes"] == []
    ids = {n["id"] for n in payload["overview"]["learning"]["nodes"]}
    assert "area-worked-example" not in ids and {"ontology", "normative-spectrum"} <= ids
    assert all(e["source"] in ids and e["target"] in ids for e in payload["overview"]["learning"]["meta_edges"])
    assert '<template id="learning-media"><svg' in html and "url(http" not in html
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema_version": "1.0.0", "menus": [], "nodes": [], "meta_edges": []}), encoding="utf-8")
    rc, _, _ = _run(SCRIPTS_DIR / "export_learning_page.py", "--input", str(bad), "--out", str(tmp_path / "x.html"))
    assert rc == 0  # an empty but well-formed file is valid; a malformed one is not
    bad.write_text("{", encoding="utf-8")
    rc, _, _ = _run(SCRIPTS_DIR / "export_learning_page.py", "--input", str(bad), "--out", str(tmp_path / "x.html"))
    assert rc == 2


# The tracked diagram matches the seed, and the default preview path is generated and git-ignored.
def test_meta_mermaid_in_sync_and_preview_ignored(tmp_path: Path) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    from export_learning_page import DEFAULT_OUT
    from generate_learning_nodes import render_meta_mermaid

    seed = json.loads((SKILL_DIR / "assets" / "learning-nodes.seed.json").read_text(encoding="utf-8"))
    assert (SKILL_DIR / "references" / "meta-ontology.mmd").read_text(encoding="utf-8") == render_meta_mermaid(seed)
    if shutil.which("git"):
        res = subprocess.run(["git", "check-ignore", "-q", str(DEFAULT_OUT)], cwd=SKILL_DIR, capture_output=True)
        if res.returncode != 128:  # 128: not inside a git checkout (installed copy)
            assert res.returncode == 0, "outputs/meta-ontology.html must be git-ignored"
    out = tmp_path / "m.html"
    rc, stdout, err = _run(EXPORTER, "--meta-only", "--out", str(out))
    assert rc == 0, err
    assert json.loads(stdout)["ok"] is True
    assert '"mode": "learning"' in out.read_text(encoding="utf-8")


# The common-errors topic lists five failure modes, each with a symptom and a fix, and is linked into the map.
def test_common_errors_node_and_anti_pattern_contract() -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    from generate_learning_nodes import validate_nodes_doc

    seed = json.loads((SKILL_DIR / "assets" / "learning-nodes.seed.json").read_text(encoding="utf-8"))
    node = next(n for n in seed["nodes"] if n["id"] == "common-ontology-errors")
    assert len(node["anti_patterns"]) == 5 and any(m["kind"] == "mermaid" for m in node["media"])
    assert any(e["target"] == "common-ontology-errors" for e in seed["meta_edges"])
    assert "abox.source" in node["anti_patterns"][2]["fix"]
    bad = json.loads(json.dumps(seed))
    next(n for n in bad["nodes"] if n["id"] == "common-ontology-errors")["anti_patterns"][0]["fix"] = ""
    assert any("anti_patterns[0]" in e for e in validate_nodes_doc(bad))
    assert validate_nodes_doc(seed) == []


# The knowledge-graph topic answers the schema-first, value-without-data and privacy questions.
def test_knowledge_graph_faq_contract() -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    from generate_learning_nodes import validate_nodes_doc

    seed = json.loads((SKILL_DIR / "assets" / "learning-nodes.seed.json").read_text(encoding="utf-8"))
    kg = next(n for n in seed["nodes"] if n["id"] == "knowledge-graph")
    text = " ".join(qa["a"] for qa in kg["faq"])
    assert len(kg["faq"]) == 3 and "schema-first" in text and "query_ontology.py" in text
    bad = json.loads(json.dumps(seed))
    next(n for n in bad["nodes"] if n["id"] == "knowledge-graph")["faq"][0]["a"] = ""
    assert any("faq[0]" in e for e in validate_nodes_doc(bad))
