#!/usr/bin/env python3
"""Deterministic generator, validator, and evolver for ontology learning nodes.json."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def validate_nodes_doc(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for req in ("schema_version", "menus", "nodes", "meta_edges"):
        if req not in doc:
            errors.append(f"missing required top-level key: {req}")
    if errors:
        return errors
    menu_ids = {m["id"] for m in doc["menus"]}
    node_ids = {n["id"] for n in doc["nodes"]}
    for n in doc["nodes"]:
        if n.get("menu_id") not in menu_ids:
            errors.append(f"node {n.get('id')} references unknown menu_id {n.get('menu_id')}")
        for field in ("id", "title", "question", "definition", "analogy"):
            if not isinstance(n.get(field), str) or not n[field].strip():
                errors.append(f"node {n.get('id')} missing non-empty {field}")
        for i, qa in enumerate(n.get("faq") or []):
            if not all(isinstance(qa.get(k), str) and qa.get(k).strip() for k in ("q", "a")):
                errors.append(f"node {n.get('id')} faq[{i}] needs non-empty q and a")
        for i, ap in enumerate(n.get("anti_patterns") or []):
            if not all(isinstance(ap.get(k), str) and ap.get(k).strip() for k in ("name", "symptom", "fix")):
                errors.append(f"node {n.get('id')} anti_patterns[{i}] needs non-empty name, symptom and fix")
        for m in n.get("media") or []:
            kind = m.get("kind")
            if not isinstance(m.get("alt"), str) or not m["alt"].strip():
                errors.append(f"node {n.get('id')} media ({kind}) needs alt text")
            if kind == "mermaid" and not str(m.get("mermaid") or "").strip():
                errors.append(f"node {n.get('id')} mermaid media has no diagram text")
            if kind in ("image", "svg"):
                src = str(m.get("src") or "")
                if not (src.startswith("data:image/") or (src and "://" not in src and not src.startswith("//"))):
                    errors.append(f"node {n.get('id')} {kind} media src must be a data URI or a relative path")
                for field in ("caption", "repaired_from"):
                    if not str(m.get(field) or "").strip():
                        errors.append(f"node {n.get('id')} {kind} media needs {field}")
    for e in doc["meta_edges"]:
        if e.get("source") not in node_ids or e.get("target") not in node_ids:
            errors.append(f"meta_edge {e.get('id')} references unknown node(s)")
    return errors


def upsert_node(doc: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Insert or merge one node by id, keeping the earlier governance block in `governance.history`."""
    doc["nodes"] = _merge_by_id(doc.get("nodes", []), [patch], node_mode=True)
    return doc


SEED_PATH = Path(__file__).resolve().parent.parent / "assets" / "learning-nodes.seed.json"
OVERRIDE_NAME = "learning-nodes.override.json"


def _merge_by_id(base: list[dict[str, Any]], extra: list[dict[str, Any]], node_mode: bool = False) -> list[dict[str, Any]]:
    """Merge `extra` into `base` by `id`; the override wins per field and keeps the base order."""
    out = [dict(x) for x in base]
    index = {x.get("id"): i for i, x in enumerate(out)}
    for item in extra:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        i = index.get(item["id"])
        if i is None:
            index[item["id"]] = len(out)
            out.append(dict(item))
            continue
        old = out[i]
        merged = {**old, **item}
        if node_mode and isinstance(old.get("governance"), dict) and isinstance(item.get("governance"), dict):
            prev = {k: v for k, v in old["governance"].items() if k != "history"}
            gov = {**old["governance"], **item["governance"]}
            if prev != {k: v for k, v in gov.items() if k != "history"}:
                gov["history"] = list(old["governance"].get("history", [])) + [prev]
            merged["governance"] = gov
        out[i] = merged
    return out


def merge_learning(seed: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    """Return the seed with an area override merged: menus, nodes and meta_edges by id."""
    if not override:
        return seed
    return {
        **seed,
        "menus": _merge_by_id(seed.get("menus", []), override.get("menus", [])),
        "nodes": _merge_by_id(seed.get("nodes", []), override.get("nodes", []), node_mode=True),
        "meta_edges": _merge_by_id(seed.get("meta_edges", []), override.get("meta_edges", [])),
        "area_override": True,
    }


def load_learning(area_dir: Path | None, viewer: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Load the bundled seed plus the area override (`viewer.learning_override` or `<area>/learning-nodes.override.json`).

    Returns the merged document and any problems; a bad override is reported and ignored, never fatal.
    """
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    problems: list[str] = []
    override_path = None
    if area_dir is not None:
        named = (viewer or {}).get("learning_override")
        override_path = (area_dir / named) if isinstance(named, str) and named.strip() else area_dir / OVERRIDE_NAME
    if override_path is None or not override_path.is_file():
        if area_dir is not None and (viewer or {}).get("learning_override"):
            problems.append(f"learning override not found: {override_path}")
        return seed, problems
    try:
        override = json.loads(override_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return seed, [f"learning override unreadable ({override_path.name}): {exc}"]
    merged = merge_learning(seed, override if isinstance(override, dict) else None)
    errors = validate_nodes_doc(merged)
    if errors:
        return seed, [f"learning override ignored: {e}" for e in errors]
    return merged, problems


def render_meta_mermaid(doc: dict[str, Any]) -> str:
    lines = ["flowchart LR"]
    for n in doc.get("nodes", []):
        nid = n["id"].replace("-", "_")
        title = n["title"].replace('"', "'")
        lines.append(f'  {nid}["{title}"]')
    for e in doc.get("meta_edges", []):
        s = e["source"].replace("-", "_")
        t = e["target"].replace("-", "_")
        rel = e["relation"]
        lines.append(f"  {s} -->|{rel}| {t}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate, evolve, and export learning nodes.json.")
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--patch", type=Path, help="JSON node object to insert or merge by id")
    ap.add_argument("--mermaid-out", type=Path, help="Optional output path for meta-ontology .mmd")
    ap.add_argument("--check", action="store_true", help="Validate only. --mermaid-out still writes its file")
    args = ap.parse_args(argv)

    doc = json.loads(args.input.read_text(encoding="utf-8"))
    if args.patch:
        patch = json.loads(args.patch.read_text(encoding="utf-8"))
        doc = upsert_node(doc, patch)
    errors = validate_nodes_doc(doc)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    if args.mermaid_out:
        args.mermaid_out.parent.mkdir(parents=True, exist_ok=True)
        args.mermaid_out.write_text(render_meta_mermaid(doc), encoding="utf-8")
    target = args.output or (None if args.check else args.input)
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(doc, indent=2, sort_keys=False, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "nodes": len(doc["nodes"]), "meta_edges": len(doc["meta_edges"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
