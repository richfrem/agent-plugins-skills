"""Design and accessibility checks for the offline report viewer (B.C. Design System core mode)."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "assets" / "viewer-template.html"
VIEWER = SKILL / "scripts" / "viewer"
SRC = VIEWER / "src"
VENDOR = VIEWER / "vendor" / "bc-gov-design-system"


def _js() -> str:
    return "".join(p.read_text("utf-8") for p in sorted(SRC.glob("*.js")))


def _readable_shell() -> str:
    """Un-minified shell with the vendored tokens and viewer CSS, built without Node."""
    tokens = re.sub(r"/\*[\s\S]*?\*/", "", (VENDOR / "colors_and_type.css").read_text("utf-8"))
    for face in re.findall(r"@font-face\s*{[^}]*}", tokens):  # the build keeps only Regular and Bold
        if not re.search(r"BCSans-(Regular|Bold)\.woff2", face):
            tokens = tokens.replace(face, "")
        else:
            tokens = tokens.replace(face, re.sub(r"src:[^;]*;", lambda m: re.search(r"url\([^)]*woff2'?\)[^,;]*", m.group(0)).group(0).join(["src: ", ";"]), face))
    shell = (VIEWER / "shell.html").read_text("utf-8").replace("__BC_LOGO_DATA_URI__", "./icons/bc-logo.png")
    css = tokens + "\n" + (SRC / "viewer.css").read_text("utf-8")
    return f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>Ontology review</title><style>{css}</style></head><body>\n{shell}\n</body></html>\n'


def test_bc_sans_embedded_offline() -> None:
    t = TEMPLATE.read_text("utf-8")
    assert re.search(r"@font-face\s*{[^}]*'BC Sans'[^}]*data:font/woff2;base64,", t)
    assert not re.search(r"url\(\s*['\"]?(?!data:|#)", t)
    assert "url(http" not in t and 'src="http' not in t


def test_bc_header_logo_and_footer() -> None:
    t = TEMPLATE.read_text("utf-8")
    assert re.search(r'<img[^>]+alt="Government of British Columbia"', t)
    assert 'data-asset="bc-logo.png"' in t and "data:image/png;base64," in t
    assert "acknowledges the territories of First Nations" in t
    assert "--color-surface-dark" in t and "--color-border-indigenous" in t


def test_focus_never_removed() -> None:
    assert not re.search(r"outline\s*:\s*(none|0)\b", (SRC / "viewer.css").read_text("utf-8"))


def test_no_raw_colours_outside_root() -> None:
    css = (SRC / "viewer.css").read_text("utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", re.sub(r":root\s*{[^}]*}", "", css))
    assert not re.findall(r"['\"]#[0-9a-fA-F]{3,8}['\"]", _js())
    assert not re.search(r"\.style\.(color|background|borderColor|border)\b", _js())


def test_type_scale_only() -> None:
    css = (SRC / "viewer.css").read_text("utf-8")
    sizes = {float(s) for s in re.findall(r"font-size\s*:\s*([\d.]+)px", css)}
    assert sizes <= {12, 14, 16, 18, 20, 24, 28, 32, 36, 48}


DOMAIN_WORDS = ("bastion", "key vault", "landing zone", "guardrails", "techdocs", "terraform", "azure", "application gateway")


def test_viewer_is_domain_neutral() -> None:
    src = _js().lower()
    for s in DOMAIN_WORDS:
        assert s not in src, s


def test_learning_seed_is_domain_neutral_and_valid() -> None:
    import json

    from generate_learning_nodes import validate_nodes_doc

    raw = (SKILL / "assets" / "learning-nodes.seed.json").read_text("utf-8")
    # "guardrails" is a generic term for AI-assistant limits in the seed, so only the area words are checked.
    for s in (w for w in DOMAIN_WORDS if w != "guardrails"):
        assert s not in raw.lower(), s
    assert not re.search(r"\.(jpe?g|png|gif)\b", raw), "seed must not name image files"
    assert validate_nodes_doc(json.loads(raw)) == []


def test_learn_view_is_split_pane_with_meta_map() -> None:
    learn = (SRC / "learn.js").read_text("utf-8")
    css = (SRC / "viewer.css").read_text("utf-8")
    # Rail of collapsible sub-menus, one active node, and a clickable map with a text list of the same links.
    assert 'class: "lx-rail"' in learn and '"aria-expanded"' in learn and '"aria-controls"' in learn
    assert "function detail(" in learn and "main.textContent = \"\"" in learn
    assert "function metaMap(" in learn and 'role: "button"' in learn and "tabindex: 0" in learn
    assert "lx-map-list" in learn and 'ev.key === "Enter"' in learn
    assert ".lx-layout" in css and "grid-template-columns: 260px" in css
    assert ".lx-map-node:focus-visible" in css
    # The area's own worked example moved under the area proof node; no long primer scroll remains.
    assert "exampleBlock(" in learn and "AREA_PROOF_MENU" in learn
    assert "primerSection" not in _js() and "scrollIntoView" not in (SRC / "intro.js").read_text("utf-8")
    # Selection lives in the URL hash next to the tab.
    state = (SRC / "state.js").read_text("utf-8")
    assert 'p.set("node", state.learnNode)' in state and 'p.get("node")' in state
    assert "innerHTML" not in learn


def test_learning_media_prerendered_offline() -> None:
    t = TEMPLATE.read_text("utf-8")
    block = re.search(r'<template id="learning-media">(.*?)</template>', t, re.S)
    assert block and "<svg" in block.group(1) and "data-media-key=" in block.group(1)
    # Pre-rendered SVG uses classes only (token colours) and references nothing outside the page.
    svgs = block.group(1)
    assert "mermaid" not in svgs.lower() and "<script" not in svgs and "href=" not in svgs
    assert not re.search(r'(src|href)="(?!data:|#)', t.split('<script id="ontology-graph-data"')[0].split("<body>")[1])
    learn = (SRC / "learn.js").read_text("utf-8")
    assert "learning-media" in learn and "runtimeFlowchart" in learn


def test_tabs_aria_valid() -> None:
    t = (VIEWER / "shell.html").read_text("utf-8")
    tablist = re.search(r'role="tablist"[^>]*>(.*?)</div>', t, re.S).group(1)
    assert "<select" not in tablist and "<input" not in tablist
    tabs = {}
    for tag in re.findall(r'<[^>]*role="tab"[^>]*>', t):
        tabs[re.search(r'\bid="([^"]+)"', tag).group(1)] = re.search(r'aria-controls="([^"]+)"', tag).group(1)
    panels = {}
    for tag in re.findall(r'<[^>]*role="tabpanel"[^>]*>', t):
        panels[re.search(r'aria-labelledby="([^"]+)"', tag).group(1)] = re.search(r'\bid="([^"]+)"', tag).group(1)
    # Every tab opens the panel that names it, with no spare or repeated tabs or panels.
    assert len(tabs) > 1 and tabs == panels and len(set(tabs.values())) == len(tabs)
    assert t.count('role="tab"') == t.count('role="tabpanel"') == len(tabs)


def test_sentence_case_labels() -> None:
    t = (VIEWER / "shell.html").read_text("utf-8")
    for m in re.finditer(r"<(h[1-6]|button|label)\b[^>]*>([^<]+)<", t):
        words = re.findall(r"\b[A-Za-z]+\b", m.group(2))
        assert not (len(words) >= 2 and all(w[0].isupper() for w in words)), m.group(2)


def test_lands_on_overview_and_has_review_queue() -> None:
    js = (SRC / "viewer.js").read_text("utf-8")
    assert '"overview"' in js
    assert (SRC / "review.js").is_file() and "Download CSV" in (SRC / "review.js").read_text("utf-8")


def test_sidebar_list_uses_full_concept_list() -> None:
    explore = (SRC / "explore.js").read_text("utf-8")
    assert "listNodes" in explore
    assert "const sourceNodes = sub.listNodes || sub.nodes;" in explore


def test_inspector_renders_concept_summary_before_relationships() -> None:
    inspector = (SRC / "inspector.js").read_text("utf-8")
    assert "function conceptSummary(" in inspector
    assert inspector.index("conceptSummary(") < inspector.index("relationshipGroups(node, direct, box)")


def test_conflict_table_resolves_non_assertion_targets() -> None:
    overview = (SRC / "overview.js").read_text("utf-8")
    assert "function conflictTargetId(" in overview
    assert "inspectNode(conflictTargetId(id), true)" in overview


def test_analytical_viewer_features_present() -> None:
    overview = (SRC / "overview.js").read_text("utf-8")
    inspector = (SRC / "inspector.js").read_text("utf-8")
    review = (SRC / "review.js").read_text("utf-8")
    assert "function readinessMatrix(" in overview
    assert "function userQaSection(" in overview
    assert "function impactPaths(" in inspector
    assert "copyAnalysisRequest(" in overview and "copyAnalysisRequest(" in inspector
    assert '"actionable"' in review and "items are unreviewed" not in overview


def test_bc_static_checker_passes(tmp_path: Path) -> None:
    verify_bc = Path.home() / ".agents/skills/bc-gov-design-system/scripts/verify_bc.py"
    if not verify_bc.is_file():
        pytest.skip("bc-gov-design-system skill not installed")
    (tmp_path / "index.html").write_text(_readable_shell(), encoding="utf-8")
    shutil.copytree(VENDOR / "fonts", tmp_path / "fonts")
    shutil.copytree(VENDOR / "icons", tmp_path / "icons")
    run = subprocess.run([sys.executable, str(verify_bc), "--mode", "core", "--full-page", "--target", str(tmp_path)],
                         capture_output=True, text=True)
    # verify_bc flags the word "white" inside `var(--color-surface-white)`; ignore that known false positive.
    errors = [ln for ln in (run.stdout + run.stderr).splitlines() if ": error:" in ln]
    real = [ln for ln in errors if not ("design token variables" in ln and "--color-surface-white" in _readable_shell().splitlines()[int(ln.split(": error:")[0].rsplit(":", 1)[1]) - 1])]
    assert not real, "\n".join(real)


def test_css_highlight_classes_and_danger_ring() -> None:
    """D3 highlight state uses CSS classes and preserves --color-danger dashed rings."""
    explore = (SRC / "explore.js").read_text("utf-8")
    css = (SRC / "viewer.css").read_text("utf-8")
    assert '.classed("dimmed"' in explore
    assert '.classed("highlighted"' in explore
    assert '.classed("selected"' in explore
    assert "node-ring-danger" in explore
    assert ".node.dimmed" in css
    assert ".edge.dimmed" in css
    assert ".node-ring-danger" in css


def test_viewer_exact_alias_ranking_and_focus_neighborhood() -> None:
    """Offline viewer search ranks exact aliases above partial matches and caps focused neighbors."""
    import json

    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = f"""
import {{ rankSearchConcepts, focusNeighborhood }} from {json.dumps((SRC / "graphdata.js").resolve().as_uri())};
const graph = {{
  nodes: [
    {{ id: "capability:AppGatewayKeyVaultCertUpload", type: "capability", label: "AppGatewayKeyVaultCertUpload", concept_degree: 10 }},
    {{ id: "resource:AzureApplicationGateway", type: "resource", label: "AzureApplicationGateway", aliases: ["App Gateway"], concept_degree: 25 }},
    {{ id: "policy:PrivateOnly", type: "policy", label: "PrivateOnly", concept_degree: 5 }},
  ],
  edges: [
    {{ id: "e1", source: "policy:PrivateOnly", target: "resource:AzureApplicationGateway", type: "constrains", direct_concept_edge: true, authority_role: "policy", disputed: true }},
    {{ id: "e2", source: "capability:AppGatewayKeyVaultCertUpload", target: "resource:AzureApplicationGateway", type: "attaches_to", direct_concept_edge: true, authority_role: "implementation" }},
  ],
}};
const exactAlias = rankSearchConcepts(graph, "App Gateway");
const exactCanon = rankSearchConcepts(graph, "Azure Application Gateway");
const partial = rankSearchConcepts(graph, "gateway");
const focused = focusNeighborhood(graph, "resource:AzureApplicationGateway", 1);
console.log(JSON.stringify({{
  aliasTop: exactAlias.hits[0].id,
  aliasUnique: exactAlias.isUniqueExact,
  canonTop: exactCanon.hits[0].id,
  partialUnique: partial.isUniqueExact,
  partialCount: partial.hits.length,
  focusedIds: focused.nodes.map((n) => n.id),
  totalNeighbors: focused.totalNeighbors,
}}));
"""
    res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    if "ERR_MODULE_NOT_FOUND" in res.stderr and "Cannot find package" in res.stderr:
        pytest.skip("viewer npm packages not installed (run npm ci)")
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["aliasTop"] == "resource:AzureApplicationGateway"
    assert data["aliasUnique"] is True
    assert data["canonTop"] == "resource:AzureApplicationGateway"
    assert data["partialUnique"] is False
    assert data["partialCount"] == 2
    assert data["focusedIds"] == ["resource:AzureApplicationGateway", "policy:PrivateOnly"]
    assert data["totalNeighbors"] == 2
