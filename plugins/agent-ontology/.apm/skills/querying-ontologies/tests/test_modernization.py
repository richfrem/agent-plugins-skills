"""Compatibility contracts and isolated discovery scenarios."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_SELF = Path(__file__).resolve().parent.parent / "scripts"
_SKILLS = _SELF.parents[1]
_BUILDING = _SKILLS / "building-ontologies"
_PUBLISHING = _SKILLS / "publishing-ontologies"
for _p in (_SELF, _BUILDING / "scripts", _PUBLISHING / "scripts"):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from discovery_sources import inspect_source, sha
from modernization import analyze, changes, markdown

ROOT = _SELF.parent
GOLDEN = _BUILDING / "tests/golden"
PDF = pytest.mark.skipif(
    not shutil.which("pdftotext"),
    reason="requires optional Poppler for complete PDF coverage",
)


def _resolve_script(script):
    for folder in (_SELF, _BUILDING / "scripts", _PUBLISHING / "scripts"):
        candidate = folder / script
        if candidate.is_file():
            return candidate
    return _SELF / script


def cli(area, script, *args):
    return subprocess.run(
        [
            sys.executable,
            str(_resolve_script(script)),
            *args,
            "--manifest",
            str(area / "ontology-area.yaml"),
        ],
        capture_output=True,
        check=True,
        text=True,
    ).stdout


def publish(area):
    cli(area, "workflow_gate.py", "finalize", "--no-wave")
    assert (area / "outputs/ontology.html").stat().st_size > 10000
    return json.loads((area / "outputs/ontology.graph.json").read_text())


def test_original_contract(tmp_path):
    a = shutil.copytree(
        _BUILDING / "assets/examples/forms-signature-trace", tmp_path / "old"
    )
    assert publish(a) == json.loads((GOLDEN / "forms.json").read_text())
    packet = json.loads(
        cli(a, "query_ontology.py", "--query", "FormSubmission", "--json")
    )
    for k in ("manifest_path", "graph_path", "graph_mtime_utc"):
        packet["export_metadata"][k] = type(packet["export_metadata"][k]).__name__
    assert packet == json.loads((GOLDEN / "query.json").read_text())


@pytest.fixture
def area(tmp_path):
    a = shutil.copytree(ROOT / "assets/examples/closure", tmp_path / "closure")
    publish(a)
    return a


def save(area, name, value):
    (area / name).write_text(json.dumps(value, indent=2))


def load(area, name="discovery.yaml"):
    return yaml.safe_load((area / name).read_text())


def result(report, path="Batch", rule="Approval"):
    return next(r for r in report["matrix"] if r["path"] == path and r["rule"] == rule)


@PDF
def test_pilot(area):
    original = {p: p.read_bytes() for p in area.rglob("*") if p.is_file()}
    r = analyze(area, trace="P1")
    assert r == analyze(area, trace="P1") and all(
        k.read_bytes() == v for k, v in original.items()
    )
    assert json.loads((area / "report.json").read_text()) == r
    assert (area / "report.md").read_text().strip() == markdown(r).strip()
    assert result(r)["status"] == "contradicted" and result(r)["overstatements"] == [
        "A-T1",
        "A-S1",
    ]
    assert result(r, "Screen")["status"] == "supported"
    assert result(r, rule="Hold")["status"] == "undocumented candidate"
    assert r["layers"]["observed"] == "unknown" and r["retrieval"] == "matched"
    assert all(
        c["approval"] == "pending" and c["requirementId"] is None
        for c in r["candidates"]
    )
    assert {"M1", "T1", "F1", "B1", "D1", "I1"} <= set(r["reviewOnly"])
    assert "P1" in analyze(area, trace="D1")["reviewOnly"]
    assert "table=2/row=2/cell=2" in markdown(r) and "page=1/section=4" in markdown(r)
    assert not r["gaps"] and markdown(r).count("```mermaid") == 2
    assert all(e["evidence"] in r["claims"] for e in r["workflow"])
    assert len(publish(area)["nodes"]) == 36
    assert len(load(area, "assertions.json")["assertions"]) == 10


def test_missing(area):
    (area / "evidence/package.plsql").unlink()
    assert all(r["local"] == "unknown" for r in analyze(area)["matrix"])
    (area / "evidence/policy.pdf").unlink()
    assert result(analyze(area))["authority"] == "unknown"
    for suffix in (".java", ".conf", ".json", ".sql", ".plsql"):
        for f in (area / "evidence").glob("*" + suffix):
            f.unlink()
    assert analyze(area)["layers"]["implemented"] == "unknown"


def test_incomplete(area):
    spec = load(area)
    spec["paths"][1]["unresolved"] = ["dynamic call"]
    save(area, "discovery.yaml", spec)
    assert result(analyze(area))["local"] == "unknown"
    spec["claims"][0]["start"] = "2026-01-01"
    spec["claims"][0]["end"] = "2026-12-31"
    save(area, "discovery.yaml", spec)
    assert result(analyze(area))["authority"] == "unknown"
    (area / "evidence/policy.pdf").write_bytes(b"%PDF-broken")
    assert analyze(area)["coverage"]["P1"]["quality"] == "unreadable"
    (area / "old.doc").write_bytes(b"legacy")
    assert inspect_source(area, {"locator": "old.doc#L1"})["quality"] == "partial"
    s = load(area, "sources.yaml")
    s["sources"][4]["revision"] = "changed"
    save(area, "sources.yaml", s)
    assert "A-F1" in analyze(area)["gaps"]
    s["sources"][0].update(title="PRIVATE-SENTINEL", export_classification="restricted")
    save(area, "sources.yaml", s)
    r = analyze(area)
    assert r["coverage"] == "withheld" and "PRIVATE-SENTINEL" not in json.dumps(
        r
    ) + markdown(r)


@PDF
def test_release(area):
    prior = analyze(area)
    spec = load(area)
    spec["scope"]["release"] = "R2"
    for f in spec["claims"]:
        if "release" in f:
            f["release"] = "R2"
    src = load(area, "sources.yaml")
    assertions = load(area, "assertions.json")
    new = "IF approval IS NULL OR active_hold THEN reject_request; ELSE set_state('CLOSED'); END IF;"
    path = area / "evidence/package.plsql"
    path.write_text(new)
    spec["hashes"]["D1"] = sha(path.read_bytes())
    next(s for s in src["sources"] if s["id"] == "D1")["revision"] = "R2"
    next(a for a in assertions["assertions"] if a["id"] == "A-D1")["evidence_refs"][
        0
    ].update(revision="R2", excerpt=new)
    d = next(f for f in spec["claims"] if f["id"] == "A-D1")
    d["effects"]["Approval"] = "blocks"
    d["result"] = new
    for name, v in [
        ("discovery.yaml", spec),
        ("sources.yaml", src),
        ("assertions.json", assertions),
    ]:
        save(area, name, v)
    publish(area)
    current = analyze(area)
    assert changes(prior, current) == [
        {
            "path": "Batch",
            "rule": "Approval",
            "before": "contradicted",
            "after": "supported",
            "previousRelease": "R1",
        }
    ]
    assert (
        result(current)["status"] == "supported"
        and result(prior)["status"] == "contradicted"
    )
    assert current["layers"]["observed"] == "unknown"


@PDF
def test_duplicate_and_broken_path(area):
    spec = load(area)
    claims = load(area, "assertions.json")
    claims["assertions"].append(dict(claims["assertions"][2], id="Repeat"))
    spec["claims"].append(dict(spec["claims"][2], id="Repeat"))
    save(area, "assertions.json", claims)
    save(area, "discovery.yaml", spec)
    assert result(analyze(area))["authority"] == ["A-P1"]
    spec["paths"][0]["steps"].pop(1)
    save(area, "discovery.yaml", spec)
    with pytest.raises(ValueError):
        analyze(area)


@pytest.mark.skipif(
    not os.getenv("DISCOVERY_BROWSER"),
    reason="opt in with DISCOVERY_BROWSER=1, Playwright and Chrome",
)
@pytest.mark.parametrize(
    "example,term",
    [("forms-signature-trace", "FormSubmission"), ("closure", "Closure")],
)
def test_browser(tmp_path, example, term):
    pw = pytest.importorskip("playwright.sync_api")
    src = ROOT / "assets/examples" / example if (ROOT / "assets/examples" / example).is_dir() else _BUILDING / "assets/examples" / example
    a = shutil.copytree(src, tmp_path / example)
    publish(a)
    with pw.sync_playwright() as runtime:
        browser = runtime.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", errors.append)
        page.goto((a / "outputs/ontology.html").as_uri())
        page.click("#tab-explore")
        page.wait_for_selector("#graph-svg .node")
        assert page.locator("#graph-svg .edge").count() > 0
        page.fill("#concept-search", term)
        page.wait_for_selector("#node-list button:has-text('Exact match')")
        page.fill("#concept-search", "")
        page.locator("#lens-chips").get_by_text("Sources and claims").click()
        page.click("#filters-toggle")
        page.select_option("#type-filter", label="Claim")
        page.wait_for_selector("#filter-chips button")
        page.locator("#node-list button[data-id^=assertion]").first.click()
        page.locator("#explorer-inspector button.btn-link").filter(
            has_text=r"("
        ).first.click()
        assert "Locator" in page.locator("#explorer-inspector").inner_text()
        page.click("#tab-details")
        assert page.locator("#full-inspector").inner_text() and not errors
        browser.close()


def test_absent_pdf_converter(area, monkeypatch):
    monkeypatch.setenv("PATH", "")
    report = analyze(area)
    assert report["coverage"]["P1"]["quality"] == "unreadable"
    assert result(report)["authority"] == "unknown"
    assert result(report)["local"] == "passes"
    assert report["coverage"]["M1"]["quality"] == "located"


def test_observation_requires_independence(area):
    spec = load(area)
    spec["claims"][3].update(layer="observed", independent=True, release="R1")
    save(area, "discovery.yaml", spec)
    with pytest.raises(ValueError):
        analyze(area)


def test_reject_approval_injection(area):
    spec = load(area)
    spec["candidates"][0]["approval"] = "approved"
    save(area, "discovery.yaml", spec)
    with pytest.raises(ValueError):
        analyze(area)


def test_shared_file_is_extracted_once_per_run(area, monkeypatch):
    import discovery_sources

    original = discovery_sources.extract
    calls = []

    def counted(path):
        calls.append(path)
        return original(path)

    monkeypatch.setattr(discovery_sources, "extract", counted)
    cache = {}
    bad = inspect_source(
        area, {"locator": "evidence/manual.docx#table=9/row=1/cell=1"}, cache
    )
    good = inspect_source(
        area, {"locator": "evidence/manual.docx#table=2/row=2/cell=2"}, cache
    )
    assert bad["quality"] == "partial" and good["quality"] == "located"
    assert len(calls) == 1


def test_override_invalidates_path_until_reconciled(area):
    manifest = load(area, "ontology-area.yaml")
    manifest["paths"]["overrides"] = "overrides.json"
    save(area, "ontology-area.yaml", manifest)
    overrides = load(_BUILDING / "assets", "override-template.json")
    overrides["overrides"][0].update(
        target_id="entity:Closure",
        supersedes_assertion_ids=["A-D1"],
        status="active",
        decided_by="Synthetic reviewer",
        statement="Package scope requires review",
    )
    save(area, "overrides.json", overrides)
    assert all(row["local"] == "unknown" for row in analyze(area)["matrix"])
