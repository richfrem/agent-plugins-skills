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
    assert not re.search(r"url\(\s*['\"]?(?!data:)", t)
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


def test_viewer_is_domain_neutral() -> None:
    src = _js().lower()
    for s in ("bastion", "key vault", "public-cloud-techdocs", "azure-lz-terraform-modules",
              "action-deployer-vm-bastion-alz", "guardrails", "bc gov"):
        assert s not in src, s


def test_tabs_aria_valid() -> None:
    t = (VIEWER / "shell.html").read_text("utf-8")
    tablist = re.search(r'role="tablist"[^>]*>(.*?)</div>', t, re.S).group(1)
    assert "<select" not in tablist and "<input" not in tablist
    assert t.count('role="tabpanel"') == 4 and t.count('role="tab"') == 4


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
    real = [ln for ln in errors if not ("design token variables" in ln and "--color-surface-white" in _readable_shell().splitlines()[int(ln.split(":")[1]) - 1])]
    assert not real, "\n".join(real)
