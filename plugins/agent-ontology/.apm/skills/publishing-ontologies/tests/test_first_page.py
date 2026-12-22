"""Tests for first_page.py and the first-page viewer modules."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from first_page import first_page_counts, humanize_id, readable_excerpt, worked_example

SRC = Path(__file__).resolve().parent.parent / "scripts" / "viewer" / "src"


def _graph() -> tuple[list[dict], list[dict]]:
    nodes = [
        {"id": "resource:OrderService", "type": "resource", "concept_degree": 3, "description": "Takes orders.", "aliases": ["Orders"]},
        {"id": "resource:PaymentGateway", "type": "resource", "concept_degree": 1},
        {"id": "policy:PCIRule", "type": "policy", "concept_degree": 1},
        {"id": "capability:ShipOrder", "type": "capability", "concept_degree": 1},
        {"id": "source:S1", "type": "source", "label": "Design guide"},
        {"id": "cq:CQ1", "type": "competency_question", "promotion_status": "eligible"},
        {"id": "entity:Order", "type": "entity", "promotion_status": "unreviewed", "concept_degree": 0},
    ]
    claims = [
        ("A1", "resource:OrderService", "depends_on", "resource:PaymentGateway", "The order service calls the payment gateway for every order.", "validated"),
        ("A2", "policy:PCIRule", "constrains", "resource:OrderService", "Card data must never be stored by the order service.", "unreviewed"),
        ("A3", "capability:ShipOrder", "requires", "resource:OrderService", "order_id = ${var.id}", "unreviewed"),
    ]
    edges = []
    for aid, s, rel, o, excerpt, state in claims:
        nodes.append({"id": f"assertion:{aid}", "type": "assertion", "review_state": state, "evidence_refs": [{"source_id": "S1", "excerpt": excerpt}]})
        edges.append({"id": f"edge:{s}->{rel}->{o}", "source": s, "target": o, "type": rel, "direct_concept_edge": True, "assertion_id": aid})
    return nodes, edges


def test_humanize_id_keeps_acronyms() -> None:
    assert humanize_id("resource:AKSClusterNodePool") == "AKS Cluster Node Pool"
    assert humanize_id("capability:ship_order") == "ship order"


def test_readable_excerpt_rejects_code() -> None:
    assert readable_excerpt("The order service calls the payment gateway for every order.")
    assert not readable_excerpt("order_id = ${var.id}")
    assert not readable_excerpt("short")


def test_counts_separate_gate_from_backlog() -> None:
    nodes, edges = _graph()
    c = first_page_counts(nodes, edges, {"conflicts": [], "stale_assertions_count": 0})
    assert c["concepts"] == 5 and c["claims"] == 3 and c["claims_validated"] == 1
    assert c["gating_elements"] == 1 and c["questions"] == 1 and c["links"] == 3


def test_worked_example_is_deterministic_and_plain() -> None:
    nodes, edges = _graph()
    a = worked_example(nodes, edges)
    assert a == worked_example(list(reversed(nodes)), list(reversed(edges)))
    assert a["concept_id"] == "resource:OrderService" and a["aliases"] == ["Orders"]
    assert [s["assertion_id"] for s in a["sentences"]] == ["assertion:A1", "assertion:A2"]  # validated first, code excluded
    assert all(s["subject"] != s["object"] for s in a["sentences"])
    assert {n["id"] for n in a["neighbours"]} == {"resource:PaymentGateway", "policy:PCIRule", "capability:ShipOrder"}


def test_worked_example_honours_pinned_concept() -> None:
    nodes, edges = _graph()
    assert worked_example(nodes, edges, "resource:PaymentGateway")["concept_id"] == "resource:PaymentGateway"


# Only one tab shows at a time, so each tab that overview.js builds has its own main heading.
def test_first_page_has_one_h1_and_safe_links() -> None:
    overview = (SRC / "overview.js").read_text("utf-8")
    intro = (SRC / "intro.js").read_text("utf-8")
    text = (SRC / "intro_text.js").read_text("utf-8")
    functions = dict(re.findall(r"^(?:export )?function (\w+)\([^\n]*\n(.*?)^}", overview, re.M | re.S))
    render = functions["renderOverview"]
    for builder, root in (("hero", "overviewRoot"), ("askThisOntology", "questionsRoot")):
        assert functions[builder].count('el("h1"') == 1
        assert render.count(f"{builder}(graph)") == render.count(f"{root}.appendChild({builder}(graph))") == 1
    assert render.count('el("h1"') == render.count('sourcesRoot.appendChild(el("h1"') == 1
    assert overview.count('el("h1"') == 3 and 'el("h1"' not in intro
    assert "innerHTML" not in intro + overview
    links = re.findall(r'href: "([^"]+)"', text)
    assert len(links) >= 3 and all(h.startswith("https://") for h in links)
    for section in ("howTitle", "exampleTitle", "glossaryTitle", "LEARN"):
        assert section in text


# The optional analogy is defined in the text defaults, shown in the Learn guide's intro, and can be hidden.
def test_guide_analogy_is_optional() -> None:
    src = Path(__file__).resolve().parent.parent / "scripts" / "viewer" / "src"
    text = (src / "intro_text.js").read_text(encoding="utf-8")
    analogy = (src / "analogy.js").read_text(encoding="utf-8")
    learn = (src / "learn.js").read_text(encoding="utf-8")
    assert "analogy: {" in text and "elephant" in text
    assert "if (!a || !a.title) return null;" in analogy and "analogyBlock(graph)" in learn
    assert "analogyBlock" not in (src / "overview.js").read_text(encoding="utf-8")
