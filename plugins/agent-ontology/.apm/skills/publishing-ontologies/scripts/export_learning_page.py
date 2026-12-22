#!/usr/bin/env python3
"""Write the "Learn ontologies" view on its own: one offline HTML page with no knowledge area behind it.

Purpose:
    Lets a reader (or a seed maintainer) open the skill's meta-ontology learning resource in isolation,
    using the same prebuilt viewer as every area report. The area-proof topic is left out because there
    is no area to prove; everything else in the seed (or a patched copy) is shown.

Usage:
    python3 scripts/export_learning_page.py                      # writes outputs/meta-ontology.html (git-ignored)
    python3 scripts/export_ontology_graph.py --meta-only          # same, from the main exporter
    python3 scripts/export_learning_page.py --input my-patched-seed.json --out /tmp/learn.html

    The page is generated, never committed: the tracked sources are assets/learning-nodes.seed.json,
    assets/learning-nodes.schema.json and references/meta-ontology.mmd (which must match the seed).

Exit codes: 0 written; 1 the learning file fails validation; 2 it cannot be read.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from export_ontology_graph import GRAPH_SCHEMA_VERSION, render_html  # noqa: E402
from generate_learning_nodes import SEED_PATH, render_meta_mermaid, validate_nodes_doc  # noqa: E402

AREA_PROOF_MENU = "area-proof"
SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUT = SKILL_DIR / "outputs" / "meta-ontology.html"
MERMAID_PATH = SKILL_DIR / "references" / "meta-ontology.mmd"


def learning_only(doc: dict[str, Any]) -> dict[str, Any]:
    """Drop the area-proof menu, its nodes and their links: a standalone page has no area evidence."""
    drop = {n["id"] for n in doc.get("nodes", []) if n.get("menu_id") == AREA_PROOF_MENU}
    return {
        **doc,
        "menus": [m for m in doc.get("menus", []) if m.get("id") != AREA_PROOF_MENU],
        "nodes": [n for n in doc.get("nodes", []) if n["id"] not in drop],
        "meta_edges": [e for e in doc.get("meta_edges", []) if e.get("source") not in drop and e.get("target") not in drop],
    }


def learning_graph(doc: dict[str, Any]) -> dict[str, Any]:
    """Minimal graph payload the viewer can open: no concepts, only `overview.learning`, in learning mode."""
    return {
        "schema_version": GRAPH_SCHEMA_VERSION,
        "mode": "learning",
        "ontology": {"name": "Learn ontologies", "version": str(doc.get("schema_version", "0.0.0")),
                     "domain": "", "status": "reference", "abox_source": "none"},
        "summary": {"counts": {}, "cq_coverage": [], "conflicts": [], "promotion_ready": False},
        "overview": {"title": "Learn ontologies", "learning": learning_only(doc)},
        "viewer": {}, "qa_catalogue": [], "nodes": [], "edges": [],
        "diagnostics": {"errors": [], "warnings": [], "blocked": []},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write the standalone 'Learn ontologies' HTML page.")
    ap.add_argument("--input", type=Path, default=SEED_PATH, help="learning nodes JSON (default: the bundled seed)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"HTML file to write (default: {DEFAULT_OUT.relative_to(SKILL_DIR)}, git-ignored)")
    args = ap.parse_args(argv)
    try:
        doc = json.loads(args.input.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read {args.input}: {exc}", file=sys.stderr)
        return 2
    errors = validate_nodes_doc(doc)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    # The tracked diagram must describe the same seed; say so rather than silently showing a different map.
    if args.input.resolve() == SEED_PATH and MERMAID_PATH.is_file() and MERMAID_PATH.read_text(encoding="utf-8") != render_meta_mermaid(doc):
        print("warning: references/meta-ontology.mmd is out of date; run generate_learning_nodes.py "
              "--input assets/learning-nodes.seed.json --mermaid-out references/meta-ontology.mmd --check", file=sys.stderr)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_html(learning_graph(doc)), encoding="utf-8")
    page = learning_only(doc)
    print(json.dumps({"ok": True, "out": str(args.out), "nodes": len(page["nodes"]), "meta_edges": len(page["meta_edges"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
