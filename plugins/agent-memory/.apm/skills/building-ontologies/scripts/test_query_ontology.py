"""
Purpose:
    Automated tests for `query_ontology.py`: deterministic ranking (exact
    canonical > alias > partial name > evidence-only), ambiguity, no-match,
    workspace discovery, missing inputs, stale graph & stale evidence flags,
    conflicting assertions, and strict preservation of export classification
    boundaries.

Key Input Dependencies:
    - pytest, PyYAML (`requirements.txt`).
    - query_ontology.py, export_ontology_graph.py, workspace.py in this folder.

Usage:
    pytest scripts/test_query_ontology.py -q

Index:
    _write_sample_area                 create a complete knowledge area fixture in tmp_path
    test_deterministic_ranking_tiers   verify exact > alias > partial > evidence-only and related separation
    test_broad_query_ambiguous_ranking verify broad 'gateway' returns multiple candidates above generic Azure
    test_no_match_returns_structured   verify structured no_match response and category gaps
    test_missing_inputs_and_stale_graph verify missing graph/manifest handling and mtime staleness flag
    test_stale_evidence_and_conflicts  verify stale citation and conflict flags surface cleanly
    test_classification_boundary_preserved verify restricted omitted records never leak back from companion files
    test_workspace_auto_discovery      verify --repo single-area auto-discovery and multi-area ambiguity
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import export_ontology_graph as exporter
import query_ontology as qo
import workspace as ws


# Build a self-contained knowledge area with exported graph, sources, assertions, and aliases.
def _write_sample_area(
    root: Path,
    *,
    area_id: str = "sample-alz",
    max_classification: str = "internal",
    omit_restricted: bool = True,
    include_restricted_secret: bool = False,
) -> Path:
    """Write manifest, ontology, sources, assertions, and exported graph; return manifest path."""
    area_dir = root / "ontology"
    (area_dir / "outputs").mkdir(parents=True, exist_ok=True)
    manifest = area_dir / "ontology-area.yaml"
    manifest.write_text(
        f"schema_version: 1\nid: {area_id}\ntitle: Sample ALZ Area\ngit_ignored: false\n"
        "paths:\n  ontology: ontology.yaml\n  sources: sources.yaml\n"
        "  assertions: assertions.json\n  graph: outputs/ontology.graph.json\n",
        encoding="utf-8",
    )
    ont_doc = {
        "ontology": {"name": area_id, "version": "0.1.0", "domain": "azure", "status": "draft"},
        "competency_questions": [
            {"id": f"CQ{i}", "question": f"Question {i}?"} for i in range(1, 6)
        ],
        "semantic": {
            "entities": [
                {
                    "id": "Workload",
                    "definition": "Managed application workload.",
                    "synonyms": [{"system": "azure", "term": "LandingZoneApp"}],
                    "serves": ["CQ1"],
                    "evidence": ["doc:arch"],
                    "status": "observed",
                }
            ],
            "relationships": [],
            "metrics": [],
            "axioms": [],
        },
        "kinetic": {"guards": [], "actions": []},
    }
    (area_dir / "ontology.yaml").write_text(json.dumps(ont_doc, indent=2), encoding="utf-8")

    sources = [
        {
            "id": "SRC-MSLEARN-APPGW",
            "title": "Microsoft Learn — Azure Application Gateway overview",
            "kind": "microsoft_learn",
            "locator": "https://learn.microsoft.com/en-us/azure/application-gateway/overview",
            "revision": "2026-12-06",
            "export_classification": "public",
        },
        {
            "id": "SRC-BCGOV-NET",
            "title": "BC Gov Landing Zone Networking Guardrails",
            "kind": "doc",
            "locator": "public-cloud-techdocs/azure/networking.md",
            "revision": "rev-2",
            "export_classification": "internal",
        },
        {
            "id": "SRC-SKILL-WAF",
            "title": "jag-azure-platform WAF skill",
            "kind": "skill",
            "locator": "plugins/jag-azure-platform/skills/waf/SKILL.md",
            "revision": "v1",
            "export_classification": "internal",
        },
    ]
    if include_restricted_secret:
        sources.append({
            "id": "SRC-RESTRICTED-SECRET",
            "title": "Restricted Cabinet Memo",
            "kind": "doc",
            "locator": "restricted/secret-vault-keys.md",
            "revision": "v1",
            "export_classification": "restricted",
        })
    (area_dir / "sources.yaml").write_text(json.dumps({"sources": sources}, indent=2), encoding="utf-8")

    assertions = [
        {
            "id": "ASN-APPGW-MSLEARN",
            "subject": "resource:AzureApplicationGateway",
            "relationship": "depends_on",
            "object": "resource:MicrosoftAzure",
            "established_by": "human_authored",
            "authority_role": "advisory",
            "cq_ids": ["CQ1"],
            "evidence_refs": [
                {
                    "source_id": "SRC-MSLEARN-APPGW",
                    "revision": "2026-12-06",
                    "excerpt": "Layer 7 load balancer with Web Application Firewall (WAF v2) and private ingress.",
                }
            ],
        },
        {
            "id": "ASN-APPGW-STALE",
            "subject": "policy:PrivateIngressOnly",
            "relationship": "constrains",
            "object": "resource:AzureApplicationGateway",
            "established_by": "agent_proposed",
            "authority_role": "policy",
            "cq_ids": ["CQ1"],
            "evidence_refs": [
                {
                    "source_id": "SRC-BCGOV-NET",
                    "revision": "rev-1",
                    "excerpt": "Application Gateway must use hub-peered subnet and WAF_v2.",
                }
            ],
        },
        {
            "id": "ASN-APPGW-CONFLICT",
            "subject": "resource:AzureApplicationGateway",
            "relationship": "contradicts",
            "object": "assertion:ASN-APPGW-STALE",
            "established_by": "agent_proposed",
            "authority_role": "configuration",
            "cq_ids": ["CQ1"],
            "evidence_refs": [
                {
                    "source_id": "SRC-SKILL-WAF",
                    "revision": "v1",
                    "excerpt": "Dev prototype tested direct public listener before private cutover; mentions canarytoken.",
                }
            ],
        },
        {
            "id": "ASN-MCP-GW",
            "subject": "capability:MCPToolGateway",
            "relationship": "depends_on",
            "object": "resource:MicrosoftAzure",
            "established_by": "agent_proposed",
            "authority_role": "advisory",
            "cq_ids": ["CQ2"],
            "evidence_refs": [
                {
                    "source_id": "SRC-SKILL-WAF",
                    "revision": "v1",
                    "excerpt": "MCPToolGateway brokers agent tool calls.",
                }
            ],
        },
    ]
    if include_restricted_secret:
        assertions.append({
            "id": "ASN-RESTRICTED-ONLY",
            "subject": "resource:SecretGatewayX",
            "relationship": "depends_on",
            "object": "resource:MicrosoftAzure",
            "established_by": "human_authored",
            "authority_role": "policy",
            "cq_ids": ["CQ1"],
            "evidence_refs": [
                {
                    "source_id": "SRC-RESTRICTED-SECRET",
                    "revision": "v1",
                    "excerpt": "TopSecretKeyword999 restricted cabinet note.",
                }
            ],
        })
    (area_dir / "assertions.json").write_text(json.dumps({"assertions": assertions}, indent=2), encoding="utf-8")

    sources_by_id = {s["id"]: s for s in sources}
    graph = exporter.build_graph(
        ont_doc,
        sources_by_id,
        assertions,
        max_classification=max_classification,
        omit_restricted=omit_restricted,
    )
    (area_dir / "outputs" / "ontology.graph.json").write_text(json.dumps(graph, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


def test_deterministic_ranking_tiers(tmp_path: Path) -> None:
    """Exact canonical > exact alias > partial name > evidence-only; related nodes stay separate."""
    manifest = _write_sample_area(tmp_path)

    exact = qo.query_knowledge_area("Azure Application Gateway", manifest=manifest)
    assert exact["ok"] is True
    assert exact["status"] == "matched"
    assert exact["matched_concept"]["id"] == "resource:AzureApplicationGateway"
    assert exact["matched_concept"]["match_tier"] == "exact_canonical"
    candidate_ids = {c["id"] for c in exact["candidates"]}
    related_ids = {r["id"] for r in exact["related_nodes"]}
    assert "resource:MicrosoftAzure" in related_ids
    assert "resource:MicrosoftAzure" not in candidate_ids

    alias = qo.query_knowledge_area("LandingZoneApp", manifest=manifest)
    assert alias["status"] == "matched"
    assert alias["matched_concept"]["id"] == "entity:Workload"
    assert alias["matched_concept"]["match_tier"] == "exact_alias"

    ev_only = qo.query_knowledge_area("canarytoken", manifest=manifest)
    assert ev_only["matched_concept"]["id"] == "resource:AzureApplicationGateway"
    assert ev_only["matched_concept"]["match_tier"] == "evidence_only"


def test_broad_query_ambiguous_ranking(tmp_path: Path) -> None:
    """Broad 'gateway' surfaces multiple gateway candidates and never ranks MicrosoftAzure above them."""
    manifest = _write_sample_area(tmp_path)
    res = qo.query_knowledge_area("gateway", manifest=manifest)
    assert res["ok"] is True
    assert res["status"] == "ambiguous"
    cand_ids = [c["id"] for c in res["candidates"]]
    assert "resource:AzureApplicationGateway" in cand_ids
    assert "capability:MCPToolGateway" in cand_ids
    if "resource:MicrosoftAzure" in cand_ids:
        assert cand_ids.index("resource:AzureApplicationGateway") < cand_ids.index("resource:MicrosoftAzure")


def test_no_match_returns_structured(tmp_path: Path) -> None:
    """Unknown term returns structured no_match without crashing."""
    manifest = _write_sample_area(tmp_path)
    res = qo.query_knowledge_area("nonexistent quantum toaster", manifest=manifest)
    assert res["ok"] is True
    assert res["status"] == "no_match"
    assert res["matched_concept"] is None
    assert res["candidates"] == []
    assert len(res["source_categories"]["gaps"]) == 5


def test_missing_inputs_and_stale_graph(tmp_path: Path) -> None:
    """Missing manifest/graph returns missing_inputs; newer source marks graph stale."""
    missing = qo.query_knowledge_area("gateway", manifest=tmp_path / "missing.yaml")
    assert missing["ok"] is False
    assert missing["status"] == "missing_inputs"

    manifest = _write_sample_area(tmp_path)
    graph_path = manifest.parent / "outputs" / "ontology.graph.json"
    asn_path = manifest.parent / "assertions.json"
    future = time.time() + 10
    os.utime(asn_path, (future, future))
    stale = qo.query_knowledge_area("Azure Application Gateway", manifest=manifest)
    assert stale["export_metadata"]["stale_graph"] is True
    assert "assertions" in stale["export_metadata"]["newer_inputs"]

    graph_path.unlink()
    no_graph = qo.query_knowledge_area("Azure Application Gateway", manifest=manifest)
    assert no_graph["ok"] is False
    assert no_graph["status"] == "missing_inputs"
    assert str(graph_path) in no_graph["missing_files"]


def test_stale_evidence_and_conflicts(tmp_path: Path) -> None:
    """Stale source revision and open conflict flags propagate into the retrieval packet."""
    manifest = _write_sample_area(tmp_path)
    res = qo.query_knowledge_area("Azure Application Gateway", manifest=manifest)
    assert res["flags"]["has_stale_evidence"] is True
    assert res["flags"]["has_conflicts"] is True
    stale_asns = [a for a in res["assertions"] if a["stale_evidence"]]
    assert stale_asns and stale_asns[0]["stale_evidence"][0]["cited_revision"] == "rev-1"
    assert stale_asns[0]["stale_evidence"][0]["current_revision"] == "rev-2"
    assert any(a["conflicts"] for a in res["assertions"])
    assert any(a["id"] == "ASN-APPGW-CONFLICT" for a in res["assertions"])


def test_classification_boundary_preserved(tmp_path: Path) -> None:
    """Restricted sources/assertions omitted at export never leak back from companion files."""
    manifest = _write_sample_area(
        tmp_path,
        max_classification="internal",
        omit_restricted=True,
        include_restricted_secret=True,
    )
    res = qo.query_knowledge_area("TopSecretKeyword999", manifest=manifest)
    assert res["status"] == "no_match"
    serialized = json.dumps(res)
    assert "SRC-RESTRICTED-SECRET" not in serialized
    assert "ASN-RESTRICTED-ONLY" not in serialized
    assert "SecretGatewayX" not in serialized
    assert res["export_metadata"]["max_classification"] == "internal"
    assert res["export_metadata"]["omitted_sources"] == 1


def test_workspace_auto_discovery(tmp_path: Path) -> None:
    """--repo auto-discovers a single knowledge area, flags ambiguity when two exist, and resolves --area."""
    _write_sample_area(tmp_path, area_id="single-area")
    single = qo.query_knowledge_area("Azure Application Gateway", repo=tmp_path)
    assert single["ok"] is True
    assert single["export_metadata"]["area_id"] == "single-area"

    ws.init_workspace(tmp_path, "second-area", "Second Area", tmp_path / "temp" / "second-area")
    amb = qo.query_knowledge_area("Azure Application Gateway", repo=tmp_path)
    assert amb["ok"] is False
    assert amb["status"] == "ambiguous_workspace"
    assert len(amb["candidates"]) == 2

    by_first = qo.query_knowledge_area("Azure Application Gateway", repo=tmp_path, area="single-area")
    assert by_first["ok"] is True
    assert by_first["export_metadata"]["area_id"] == "single-area"

    resolved_second, err_second = qo.resolve_manifest(None, tmp_path, "second-area")
    assert err_second is None
    assert resolved_second == (tmp_path / "temp" / "second-area" / "ontology-area.yaml").resolve()

    missing_area = qo.query_knowledge_area("Azure Application Gateway", repo=tmp_path, area="nonexistent-area")
    assert missing_area["ok"] is False
    assert missing_area["status"] == "missing_inputs"


def test_typed_analysis_operations_and_fingerprint(tmp_path: Path) -> None:
    """Typed analysis ops (`compare-control`, `trace-impact`, `evidence-gaps`, `readiness`) work deterministically."""
    manifest = _write_sample_area(tmp_path)
    cmp_res = qo.run_analysis("compare-control", query="resource:AzureApplicationGateway", manifest=manifest)
    assert cmp_res["ok"] is True
    assert cmp_res["result"]["layers"]["policy"]
    assert cmp_res["result"]["conflicts"]

    trace_res = qo.run_analysis("trace-impact", query="resource:AzureApplicationGateway", manifest=manifest, max_hops=2)
    assert trace_res["ok"] is True
    assert trace_res["result"]["upstream"] or trace_res["result"]["downstream"]

    gaps_res = qo.run_analysis("evidence-gaps", manifest=manifest)
    assert gaps_res["ok"] is True
    assert "citation_counts" in gaps_res["result"]

    ready_res = qo.run_analysis("readiness", manifest=manifest, expected_fingerprint="deadbeef0000")
    assert ready_res["ok"] is True
    assert ready_res["result"]["total_governed"] >= 1
    assert '"op": "compare-control"' in qo._format_text_report(cmp_res)


def test_alias_resolution_exact_id_and_bfs_impact(tmp_path: Path) -> None:
    """aliases.json resolves informal queries, exact_id skips ranking, and BFS returns relations."""
    manifest = _write_sample_area(tmp_path)
    (manifest.parent / "aliases.json").write_text(
        json.dumps({"resource:AzureApplicationGateway": [{"predicate": "exact", "literal_form": "App Gateway"}]}),
        encoding="utf-8",
    )
    alias_res = qo.query_knowledge_area("App Gateway", manifest=manifest)
    assert alias_res["ok"] is True
    assert alias_res["matched_concept"]["id"] == "resource:AzureApplicationGateway"

    exact_res = qo.query_knowledge_area("ignored", manifest=manifest, concept_id="resource:AzureApplicationGateway")
    assert exact_res["ok"] is True
    assert exact_res["matched_concept"]["id"] == "resource:AzureApplicationGateway"

    trace_res = qo.run_analysis("trace-impact", query="resource:AzureApplicationGateway", manifest=manifest, max_hops=2)
    paths = trace_res["result"]["upstream"] + trace_res["result"]["downstream"]
    assert paths and "relationship" in paths[0][0]


def test_missing_pyyaml_raises_import_error(tmp_path: Path, monkeypatch) -> None:
    """When PyYAML is absent (`yaml is None`), query_knowledge_area raises ImportError instead of AttributeError."""
    import yaml_loader

    manifest = _write_sample_area(tmp_path)
    monkeypatch.setattr(qo, "yaml", None)
    monkeypatch.setattr(yaml_loader, "yaml", None)
    try:
        qo.query_knowledge_area("Azure Application Gateway", manifest=manifest)
    except ImportError as exc:
        assert "PyYAML" in str(exc)
    else:
        raise AssertionError("Expected ImportError when PyYAML is unavailable")


# Build allowed-source records the way the loader returns them.
def _sources(*records: dict) -> dict[str, dict]:
    """Return `{source_id: record}` for the given source records."""
    return {f"S{i}": {"id": f"S{i}", **rec} for i, rec in enumerate(records)}


def test_source_categories_follow_area_settings() -> None:
    """Manifest rules, explicit categories and kinds resolve as in the report viewer."""
    srcs = _sources(
        {"kind": "microsoft_learn", "locator": "https://learn.microsoft.com/x"},
        {"kind": "wiki", "locator": "wiki/Platform-Docs/p"},
        {"kind": "wiki", "locator": "wiki/other", "category": "ms_learn"},
        {"kind": "procedure", "locator": "manuals/returns.pdf"},
    )
    viewer = {
        "source_categories": [
            {"id": "ms_learn", "label": "Microsoft Learn", "match": {"kind": ["microsoft_learn"]}},
            {"id": "platform", "label": "Platform", "match": {"locator_contains": ["platform-docs"]}},
        ],
        "expected_categories": ["ms_learn", "platform", "tests"],
    }
    expected = qo._stamp_source_categories(srcs, viewer)
    assert [s["source_category"] for s in srcs.values()] == ["ms_learn", "platform", "ms_learn", "procedure"]
    asns = {"A": {"cq_ids": ["CQ1"], "evidence_refs": [{"source_id": s, "revision": "1"} for s in srcs]}}
    gaps = qo._op_evidence_gaps({}, srcs, asns, expected)
    assert gaps["gaps"] == ["tests"]
    assert gaps["citation_counts"] == {"ms_learn": 2, "platform": 1, "tests": 0, "procedure": 1}


def test_business_area_has_no_azure_categories_or_gaps() -> None:
    """Without settings, a business area reports source kinds and invents no gaps."""
    srcs = _sources(
        {"kind": "procedure", "locator": "manuals/returns.pdf", "title": "Returns procedure"},
        {"kind": "spreadsheet", "locator": "registers/returns.csv", "title": "Returns register"},
    )
    assert qo._stamp_source_categories(srcs, None) == []
    assert [s["source_category"] for s in srcs.values()] == ["procedure", "spreadsheet"]


def test_azure_area_keeps_builtin_categories() -> None:
    """A landing-zone area without settings keeps the five built-in buckets, and a register is not a deployment."""
    srcs = _sources(
        {"kind": "microsoft_learn", "locator": "https://learn.microsoft.com/x"},
        {"kind": "spreadsheet", "locator": "registers/apps.csv"},
        {"kind": "doc", "locator": "exports/resources.csv"},
    )
    assert qo._stamp_source_categories(srcs, {}) == list(qo.SOURCE_CATEGORY_KEYS)
    assert [s["source_category"] for s in srcs.values()] == ["microsoft_learn", "other_repos", "deployment_evidence"]


def test_malformed_category_settings_are_ignored() -> None:
    """Bad `viewer` values fall back to source kinds instead of failing the query."""
    for viewer in ("x", {"source_categories": "x", "expected_categories": "y"}, {"source_categories": [1, {"label": "no id"}]}):
        srcs = _sources({"kind": "procedure", "locator": "p"})
        assert qo._stamp_source_categories(srcs, viewer) == []
        assert srcs["S0"]["source_category"] == "procedure"


def test_query_packet_reports_configured_categories(tmp_path: Path) -> None:
    """End to end, the manifest settings reach query, compare-control and evidence-gaps output."""
    manifest = _write_sample_area(tmp_path)
    with manifest.open("a", encoding="utf-8") as fh:
        fh.write(
            "viewer:\n  source_categories:\n"
            "    - {id: vendor, label: Vendor docs, match: {kind: [microsoft_learn]}}\n"
            "  expected_categories: [vendor, field_tests]\n"
        )
    res = qo.query_knowledge_area("", manifest=manifest, concept_id="resource:AzureApplicationGateway")
    assert res["source_categories"]["counts"]["vendor"] >= 1
    assert res["source_categories"]["gaps"] == ["field_tests"]
    assert "vendor" in {c["source_category"] for a in res["assertions"] for c in a["evidence"]}
    cmp_res = qo.run_analysis("compare-control", query="resource:AzureApplicationGateway", manifest=manifest)
    assert cmp_res["result"]["source_categories"]["gaps"] == ["field_tests"]
    assert qo.run_analysis("evidence-gaps", manifest=manifest)["result"]["gaps"] == ["field_tests"]
    none = qo.query_knowledge_area("nonexistent quantum toaster", manifest=manifest)
    assert none["source_categories"]["gaps"] == ["vendor", "field_tests"]
