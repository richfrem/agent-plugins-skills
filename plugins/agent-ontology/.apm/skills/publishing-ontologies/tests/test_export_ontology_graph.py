"""
Purpose:
    Export and end-to-end tests: scoped synonyms, the order-fulfilment
    vertical slice, form-signature cross-domain fixture, deterministic graph
    JSON + offline D3 HTML export, explicit fail-closed classification
    filtering with zero-leak assertions, and end-to-end two-session workspace
    resume with revision-bound stale evidence.

Key Input Dependencies:
    - export_ontology_graph.py, check_vertical_slice.py, workspace.py,
      validate_ontology.py, assertions.py in the skills' `scripts/` folders.
    - ../assets/examples/order-fulfilment/ and ../assets/examples/forms-signature-trace/.
    - PyYAML (`requirements.txt`), pytest, and git.

Usage:
    python3 -m pytest tests/test_export_ontology_graph.py -q

Index:
    _run                               subprocess helper returning (rc, stdout, stderr)
    test_synonyms_scoped_by_system     same term allowed across systems, rejected within one
    test_order_vertical_slice_and_block ORD-1001 matches, ORD-1002 fails closed, rejected guard blocks
    test_forms_signature_fixture_graph zero dangling edges, deterministic JSON, V1 disputed / V2 supported
    test_offline_html_zero_cdn_and_escape offline HTML has zero external URLs and escapes </script>
    test_classification_filter_fail_closed_and_zero_leak fail-closed without flag; zero leakage with flag
    test_classification_filter_direct_and_multihop direct source object + 2-hop chain stripped cleanly
    test_concept_degree_invariant_to_cqs_and_citations adding CQs/citations leaves concept_degree unchanged
    test_end_to_end_resume_two_sessions ignored dir -> HTML -> revised procedure -> two fresh sessions
    test_export_never_writes_nothing_silently a run that has nowhere to write fails
"""

import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
import yaml

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
BUILDING_DIR = SKILL_DIR.parent / "building-ontologies"
BUILDING_SCRIPTS = BUILDING_DIR / "scripts"
VALIDATOR = BUILDING_SCRIPTS / "validate_ontology.py"
EXPORTER = SCRIPTS_DIR / "export_ontology_graph.py"
SLICE_CHECKER = BUILDING_SCRIPTS / "check_vertical_slice.py"
WORKSPACE = BUILDING_SCRIPTS / "workspace.py"
ORDER_DIR = BUILDING_DIR / "assets" / "examples" / "order-fulfilment"
FORMS_DIR = BUILDING_DIR / "assets" / "examples" / "forms-signature-trace"


# Invoke a Python script in a subprocess and return (returncode, stdout, stderr).
def _run(script: Path, *args: str) -> tuple[int, str, str]:
    """Run `script` with `args` under current Python interpreter."""
    proc = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


# Synonyms are scoped by (system, term): same term across systems passes; same system fails.
def test_synonyms_scoped_by_system(tmp_path: Path) -> None:
    """Allow identical synonym term in different systems; reject within the same system."""
    doc = yaml.safe_load((ORDER_DIR / "ontology.yaml").read_text(encoding="utf-8"))
    doc["semantic"]["entities"][0]["synonyms"].append({"term": "client", "system": "billing"})
    p_ok = tmp_path / "cross_sys_syn.yaml"
    p_ok.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc_ok, out_ok, _ = _run(VALIDATOR, str(p_ok), "--json")
    assert rc_ok == 0
    assert json.loads(out_ok)["ok"] is True

    doc_bad = copy.deepcopy(doc)
    doc_bad["semantic"]["entities"][0]["synonyms"].append({"term": "client", "system": "crm"})
    p_bad = tmp_path / "same_sys_syn.yaml"
    p_bad.write_text(yaml.safe_dump(doc_bad), encoding="utf-8")
    rc_bad, out_bad, _ = _run(VALIDATOR, str(p_bad), "--json")
    assert rc_bad == 1
    assert any("in system 'crm'" in e["message"] for e in json.loads(out_bad)["errors"])


# Order vertical slice: ORD-1001 matches, ORD-1002 fails closed, rejected guard blocks ship_order.
def test_order_vertical_slice_and_block(tmp_path: Path) -> None:
    """Verify CQ2 vertical slice on separate ABox and rejected-guard blocking in export."""
    rc, out, _ = _run(
        SLICE_CHECKER,
        "--ontology", str(ORDER_DIR / "ontology.yaml"),
        "--abox", str(ORDER_DIR / "order-fulfilment-abox.json"),
        "--action", "ship_order",
    )
    assert rc == 0
    res = {r["record_id"]: r for r in json.loads(out)["results"]}
    assert res["ORD-1001"]["matched"] is True
    assert res["ORD-1001"]["result_label"] == "Matches the modeled action conditions"
    assert res["ORD-1002"]["matched"] is False
    assert res["ORD-1002"]["failures"][0]["guard"] == "G-PAID-BEFORE-SHIP"

    doc = yaml.safe_load((ORDER_DIR / "ontology.yaml").read_text(encoding="utf-8"))
    doc["kinetic"]["guards"][0]["review"] = {
        "outcome": "rejected", "by": "ops-lead", "on": "2026-12-06", "note": "Needs fraud check"
    }
    rej_ont = tmp_path / "rej_order.yaml"
    rej_ont.write_text(yaml.safe_dump(doc), encoding="utf-8")
    out_json = tmp_path / "rej.graph.json"
    out_html = tmp_path / "rej.html"
    rc_exp, _, _ = _run(
        EXPORTER, "--ontology", str(rej_ont), "--out-json", str(out_json), "--out-html", str(out_html)
    )
    assert rc_exp == 0
    graph = json.loads(out_json.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in graph["nodes"]}
    assert nodes["action:ship_order"]["promotion_status"] == "blocked"
    assert any("guard:G-PAID-BEFORE-SHIP" in r for r in nodes["action:ship_order"]["blocked_reasons"])


# Cross-domain form-signature fixture: zero dangling edges, byte-identical JSON, V1 disputed / V2 supported.
def test_forms_signature_fixture_graph(tmp_path: Path) -> None:
    """Verify deterministic graph export, zero dangling references, and V1/V2 distinction."""
    j1, h1 = tmp_path / "g1.json", tmp_path / "r1.html"
    j2 = tmp_path / "g2.json"
    rc1, _, err1 = _run(
        EXPORTER, "--manifest", str(FORMS_DIR / "ontology-area.yaml"),
        "--out-json", str(j1), "--out-html", str(h1),
    )
    assert rc1 == 0, err1
    rc2, _, _ = _run(
        EXPORTER, "--manifest", str(FORMS_DIR / "ontology-area.yaml"),
        "--out-json", str(j2), "--out-html", str(tmp_path / "r2.html"),
    )
    assert rc2 == 0
    assert j1.read_bytes() == j2.read_bytes()

    graph = json.loads(j1.read_text(encoding="utf-8"))
    node_ids = {n["id"] for n in graph["nodes"]}
    for edge in graph["edges"]:
        assert edge["source"] in node_ids, f"dangling source {edge['source']}"
        assert edge["target"] in node_ids, f"dangling target {edge['target']}"

    nodes = {n["id"]: n for n in graph["nodes"]}
    assert nodes["assertion:ASN-V1-POLICY"]["disputed"] is True
    assert nodes["assertion:ASN-V2-POLICY"]["disputed"] is False
    assert nodes["assertion:ASN-CODE-IMPLEMENTS"]["established_by"] == "parser"
    assert nodes["assertion:ASN-CODE-IMPLEMENTS"]["review_state"] == "unreviewed"
    cq1 = next(c for c in graph["summary"]["cq_coverage"] if c["id"] == "CQ1")
    assert {"ASN-V1-POLICY", "ASN-V2-POLICY", "ASN-V1-TRAINING", "ASN-CODE-IMPLEMENTS"} <= set(cq1["assertion_ids"])


# Every edge between two concepts carries a readable label, so the viewer never draws an anonymous line.
def test_every_concept_edge_has_a_label(tmp_path: Path) -> None:
    out = tmp_path / "g.json"
    rc, _, err = _run(EXPORTER, "--manifest", str(FORMS_DIR / "ontology-area.yaml"),
                      "--out-json", str(out), "--out-html", str(tmp_path / "r.html"))
    assert rc == 0, err
    graph = json.loads(out.read_text(encoding="utf-8"))
    types = {n["id"]: n["type"] for n in graph["nodes"]}
    meta = {"assertion", "source", "competency_question"}
    concept_edges = [e for e in graph["edges"] if types[e["source"]] not in meta and types[e["target"]] not in meta]
    assert concept_edges
    assert all(e.get("label") for e in concept_edges), [e["id"] for e in concept_edges if not e.get("label")]


# Offline HTML has zero external URLs and safely escapes </script> sequences.
def test_offline_html_zero_cdn_and_escape(tmp_path: Path) -> None:
    """Verify offline HTML makes no external requests and escapes closing script tags."""
    doc = yaml.safe_load((ORDER_DIR / "ontology.yaml").read_text(encoding="utf-8"))
    doc["semantic"]["entities"][0]["definition"] = "Injected </script><script>alert(1)</script> test"
    ont_path = tmp_path / "xss.yaml"
    ont_path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    out_html = tmp_path / "xss.html"
    rc, _, _ = _run(EXPORTER, "--ontology", str(ont_path), "--out-html", str(out_html))
    assert rc == 0
    html = out_html.read_text(encoding="utf-8")
    assert not re.search(r'<script[^>]+src=["\']https?://', html, re.IGNORECASE)
    assert not re.search(r'<link[^>]+href=["\']https?://', html, re.IGNORECASE)
    assert "Injected </script>" not in html
    assert "\\u003c/script\\u003e" in html


# Explicit classification filter: fail-closed without flag; zero leakage with --omit-restricted.
def test_classification_filter_fail_closed_and_zero_leak(tmp_path: Path) -> None:
    """Fail closed on restricted sources; with --omit-restricted verify zero serialized leakage."""
    area = tmp_path / "area"
    shutil.copytree(FORMS_DIR, area)
    sources = yaml.safe_load((area / "sources.yaml").read_text(encoding="utf-8"))
    sources["sources"].append({
        "id": "SRC-SECRET-MEMO",
        "title": "Restricted Secret Memo",
        "kind": "doc",
        "locator": "vault/secret-locator-xyz.pdf#p9",
        "revision": "r1",
        "export_classification": "restricted",
    })
    (area / "sources.yaml").write_text(yaml.safe_dump(sources), encoding="utf-8")

    asns = json.loads((area / "assertions.json").read_text(encoding="utf-8"))
    asns["assertions"].append({
        "id": "ASN-SECRET-CLAIM",
        "label": "Restricted Secret Label XYZ",
        "summary": "Restricted conflict text XYZ",
        "cq_ids": ["CQ1"],
        "subject": "form_version:FormV2",
        "relationship": "contradicts",
        "object": "assertion:ASN-V2-POLICY",
        "evidence_refs": [{"source_id": "SRC-SECRET-MEMO", "revision": "r1", "excerpt": "TOP_SECRET_EXCERPT_999"}],
        "established_by": "human_authored",
        "authority_role": "advisory",
    })
    (area / "assertions.json").write_text(json.dumps(asns, indent=2), encoding="utf-8")

    out_json, out_html = tmp_path / "f.json", tmp_path / "f.html"
    rc_fail, _, err_fail = _run(
        EXPORTER, "--manifest", str(area / "ontology-area.yaml"),
        "--max-classification", "internal",
        "--out-json", str(out_json), "--out-html", str(out_html),
    )
    assert rc_fail == 1
    assert "SRC-SECRET-MEMO" in err_fail

    rc_ok, _, err_ok = _run(
        EXPORTER, "--manifest", str(area / "ontology-area.yaml"),
        "--max-classification", "internal", "--omit-restricted",
        "--out-json", str(out_json), "--out-html", str(out_html),
    )
    assert rc_ok == 0, err_ok
    serialized = out_json.read_text(encoding="utf-8") + "\n" + out_html.read_text(encoding="utf-8")
    for forbidden in (
        "SRC-SECRET-MEMO", "vault/secret-locator-xyz.pdf", "TOP_SECRET_EXCERPT_999",
        "ASN-SECRET-CLAIM", "Restricted Secret Label XYZ", "Restricted conflict text XYZ",
    ):
        assert forbidden not in serialized
    graph = json.loads(out_json.read_text(encoding="utf-8"))
    assert graph["summary"]["filtered"]["omitted_sources"] == 1
    assert graph["summary"]["filtered"]["omitted_assertions"] == 1
    assert len(graph["summary"]["conflicts"]) == 1  # only the non-restricted Form V1 conflict remains


# Direct subject/object source references and 2-hop assertion chains must not leak omitted IDs.
def test_classification_filter_direct_and_multihop(tmp_path: Path) -> None:
    """Strip assertions pointing to an omitted source directly or via a 2-hop assertion chain."""
    area = tmp_path / "area_multihop"
    shutil.copytree(FORMS_DIR, area)
    sources = yaml.safe_load((area / "sources.yaml").read_text(encoding="utf-8"))
    sources["sources"].append({
        "id": "SRC-RESTRICTED-99",
        "title": "Restricted Architecture Doc",
        "kind": "doc",
        "locator": "private/restricted-99.md#L1",
        "revision": "r1",
        "export_classification": "restricted",
    })
    (area / "sources.yaml").write_text(yaml.safe_dump(sources), encoding="utf-8")

    asns = json.loads((area / "assertions.json").read_text(encoding="utf-8"))
    asns["assertions"].extend([
        {
            "id": "ASN-DIRECT-OBJ",
            "label": "Direct link to restricted source",
            "cq_ids": ["CQ1"],
            "subject": "action:submit_form",
            "relationship": "documents",
            "object": "source:SRC-RESTRICTED-99",
            "evidence_refs": [{"source_id": "SRC-PROC-SIGN", "revision": "v3"}],
            "established_by": "human_authored",
            "authority_role": "advisory",
        },
        {
            "id": "ASN-HOP-1",
            "label": "Hop 1 referencing direct assertion",
            "cq_ids": ["CQ1"],
            "subject": "assertion:ASN-DIRECT-OBJ",
            "relationship": "supersedes",
            "object": "action:submit_form",
            "evidence_refs": [{"source_id": "SRC-PROC-SIGN", "revision": "v3"}],
            "established_by": "human_authored",
            "authority_role": "advisory",
        },
        {
            "id": "ASN-HOP-2",
            "label": "Hop 2 referencing hop 1",
            "cq_ids": ["CQ1"],
            "subject": "form_version:FormV2",
            "relationship": "contradicts",
            "object": "assertion:ASN-HOP-1",
            "evidence_refs": [{"source_id": "SRC-PROC-SIGN", "revision": "v3"}],
            "established_by": "human_authored",
            "authority_role": "advisory",
        },
    ])
    (area / "assertions.json").write_text(json.dumps(asns, indent=2), encoding="utf-8")

    out_json, out_html = tmp_path / "mh.json", tmp_path / "mh.html"
    rc, _, err = _run(
        EXPORTER, "--manifest", str(area / "ontology-area.yaml"),
        "--max-classification", "internal", "--omit-restricted",
        "--out-json", str(out_json), "--out-html", str(out_html),
    )
    assert rc == 0, err
    serialized = out_json.read_text(encoding="utf-8") + "\n" + out_html.read_text(encoding="utf-8")
    for forbidden in ("SRC-RESTRICTED-99", "ASN-DIRECT-OBJ", "ASN-HOP-1", "ASN-HOP-2", "private/restricted-99.md"):
        assert forbidden not in serialized
    graph = json.loads(out_json.read_text(encoding="utf-8"))
    assert graph["summary"]["filtered"]["omitted_sources"] == 1
    assert graph["summary"]["filtered"]["omitted_assertions"] == 3


# Adding extra CQs or extra citation links must leave concept_degree completely unchanged.
def test_concept_degree_invariant_to_cqs_and_citations(tmp_path: Path) -> None:
    """Verify concept_degree counts distinct concept neighbors, ignoring CQs and citations."""
    area = tmp_path / "area_inv"
    shutil.copytree(FORMS_DIR, area)
    g1_path = tmp_path / "g1.json"
    rc1, _, err1 = _run(EXPORTER, "--manifest", str(area / "ontology-area.yaml"), "--out-json", str(g1_path))
    assert rc1 == 0, err1
    g1 = json.loads(g1_path.read_text(encoding="utf-8"))
    deg_before = {
        n["id"]: n["concept_degree"]
        for n in g1["nodes"]
        if n["type"] not in {"competency_question", "assertion", "source"}
    }

    # Add extra CQ serves links and extra citation evidence_refs without changing concept edges.
    ont = yaml.safe_load((area / "ontology.yaml").read_text(encoding="utf-8"))
    ont["competency_questions"].append({
        "id": "CQ6", "question": "Extra question?", "decision": "Extra decision",
    })
    ont["semantic"]["entities"][0]["serves"].append("CQ6")
    ont["kinetic"]["actions"][0]["serves"].append("CQ6")
    (area / "ontology.yaml").write_text(yaml.safe_dump(ont), encoding="utf-8")

    asns = json.loads((area / "assertions.json").read_text(encoding="utf-8"))
    asns["assertions"][0]["cq_ids"].append("CQ6")
    asns["assertions"][0]["evidence_refs"].append({"source_id": "SRC-OPENAPI-SUBMIT", "revision": "1.2.0"})
    (area / "assertions.json").write_text(json.dumps(asns, indent=2), encoding="utf-8")

    g2_path = tmp_path / "g2.json"
    rc2, _, err2 = _run(EXPORTER, "--manifest", str(area / "ontology-area.yaml"), "--out-json", str(g2_path))
    assert rc2 == 0, err2
    g2 = json.loads(g2_path.read_text(encoding="utf-8"))
    deg_after = {
        n["id"]: n["concept_degree"]
        for n in g2["nodes"]
        if n["type"] not in {"competency_question", "assertion", "source"}
    }
    assert deg_after == deg_before
    # Direct concept edge from assertion must be present between guard and FormV1.
    assert any(
        e.get("direct_concept_edge") and e["source"] == "guard:G-SIGNATURE-REQUIRED" and e["target"] == "form_version:FormV1"
        for e in g2["edges"]
    )


# End-to-end resume test across two fresh sessions with revised procedure.
def test_end_to_end_resume_two_sessions(tmp_path: Path) -> None:
    """Create ignored area, export HTML, revise procedure, resume twice and verify stale flag persists."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("temp/\n.agent/\n", encoding="utf-8")

    rc_init, out_init, _ = _run(
        WORKSPACE, "init", "--repo", str(tmp_path),
        "--id", "document-validation", "--title", "Document validation",
        "--root", "temp/knowledge-area-document-validation", "--expect-ignored",
    )
    assert rc_init == 0
    manifest = Path(json.loads(out_init)["manifest"])
    area_dir = manifest.parent
    for fname in ("ontology.yaml", "sources.yaml", "assertions.json"):
        shutil.copy2(FORMS_DIR / fname, area_dir / fname)

    # First export via --manifest (reuses recorded paths)
    rc_e1, _, err_e1 = _run(EXPORTER, "--manifest", str(manifest))
    assert rc_e1 == 0, err_e1
    graph1 = json.loads((area_dir / "report" / "ontology.graph.json").read_text(encoding="utf-8"))
    assert graph1["summary"]["stale_assertions_count"] == 0

    # Revise SRC-PROC-SIGN from v3 -> v4 in sources.yaml
    src_doc = yaml.safe_load((area_dir / "sources.yaml").read_text(encoding="utf-8"))
    src_doc["sources"][0]["revision"] = "v4"
    (area_dir / "sources.yaml").write_text(yaml.safe_dump(src_doc), encoding="utf-8")

    # Fresh session 1: locate by name, regenerate at saved paths
    rc_loc1, out_loc1, _ = _run(WORKSPACE, "locate", "--repo", str(tmp_path), "--name", "Document validation")
    assert rc_loc1 == 0
    found_manifest = Path(json.loads(out_loc1)["manifest"])
    rc_e2, _, _ = _run(EXPORTER, "--manifest", str(found_manifest))
    assert rc_e2 == 0

    # Fresh session 2: locate again, verify prior review preserved and HTML still shows needs_re_review
    rc_loc2, out_loc2, _ = _run(WORKSPACE, "locate", "--repo", str(tmp_path), "--name", "document-validation")
    assert rc_loc2 == 0
    assert Path(json.loads(out_loc2)["manifest"]) == found_manifest
    graph2 = json.loads((area_dir / "report" / "ontology.graph.json").read_text(encoding="utf-8"))
    html2 = (area_dir / "report" / "index.html").read_text(encoding="utf-8")
    assert graph2["summary"]["stale_assertions_count"] == 2
    n_v1 = next(n for n in graph2["nodes"] if n["id"] == "assertion:ASN-V1-POLICY")
    assert n_v1["needs_re_review"] is True
    assert n_v1["review"]["outcome"] == "validated"
    assert n_v1["evidence_refs"][0]["revision"] == "v3"
    assert n_v1["stale_evidence_refs"][0]["current_revision"] == "v4"
    assert '"needs_re_review": true' in html2 or '"needs_re_review":true' in html2


def test_exporter_embeds_aliases_into_graph_and_html(tmp_path: Path) -> None:
    """Exporting a workspace with aliases.json attaches aliases to matching nodes in JSON and HTML."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("temp/\n.agent/\n", encoding="utf-8")
    rc_init, out_init, err_init = _run(
        WORKSPACE, "init", "--repo", str(tmp_path),
        "--id", "alias-export", "--title", "Alias Export",
        "--root", "temp/knowledge-area-alias-export", "--expect-ignored",
    )
    assert rc_init == 0, err_init
    manifest = Path(json.loads(out_init)["manifest"])
    area_dir = manifest.parent
    for fname in ("ontology.yaml", "sources.yaml", "assertions.json"):
        shutil.copy2(FORMS_DIR / fname, area_dir / fname)
    (area_dir / "aliases.json").write_text(
        json.dumps({
            "guard:G-SIGNATURE-REQUIRED": [
                {"predicate": "exact", "literal_form": "Signature Guard"},
                {"predicate": "synonym", "literal_form": "SigCheck"},
            ]
        }),
        encoding="utf-8",
    )
    rc_e, _, err_e = _run(EXPORTER, "--manifest", str(manifest))
    assert rc_e == 0, err_e
    graph = json.loads((area_dir / "report" / "ontology.graph.json").read_text(encoding="utf-8"))
    node = next(n for n in graph["nodes"] if n["id"] == "guard:G-SIGNATURE-REQUIRED")
    assert node["aliases"] == ["Signature Guard"]
    assert node["weak_aliases"] == ["SigCheck"]
    html = (area_dir / "report" / "index.html").read_text(encoding="utf-8")
    assert '"Signature Guard"' in html
    assert "provenance" in graph["summary"]
    assert graph["overview"]["title"] == "Alias Export"


# An export that writes no file must never report success.
def test_export_never_writes_nothing_silently(tmp_path: Path) -> None:
    """Fail, and create nothing, when neither the area nor the command names an output."""
    area = shutil.copytree(FORMS_DIR, tmp_path / "area")
    manifest = area / "ontology-area.yaml"
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    del doc["paths"]["graph"], doc["paths"]["report"]
    manifest.write_text(yaml.safe_dump(doc), encoding="utf-8")
    before = sorted(area.rglob("*"))
    for source in (("--manifest", str(manifest)), ("--ontology", str(area / "ontology.yaml"))):
        rc, _, err = _run(EXPORTER, *source)
        assert rc == 1
        assert "Nothing to write" in err
    assert sorted(area.rglob("*")) == before
