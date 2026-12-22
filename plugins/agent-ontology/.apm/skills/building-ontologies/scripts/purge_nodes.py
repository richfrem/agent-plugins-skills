"""Drop nodes that carry only a scope link and no content of their own, with a ledger to reverse it.

    python3 purge_nodes.py --area-dir <area> [--pattern REGEX] [--object-prefix organization:] [--apply]

Default target: manual topic and slide nodes (`TopicN`, `SlideNumber`) whose every claim is
`node applies_to organization:*` (a title linked to an organization, nothing more). A node is kept when it appears in
corrections.json (a human override) or has any other claim (a rule, a requirement, a link to a system).
Removed claims go to history/purge-ledger.json; the node's entries are removed from concept_descriptions.json, titles.json
and node-kinds.json. Dry run by default; back the area up first.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from workspace import area_file, history_file

DEFAULT_PATTERN = r"Topic\d+|SlideNumber"


# The part of an id after its type prefix.
def _name(node_id: str) -> str:
    return node_id.split(":", 1)[1] if ":" in node_id else node_id


# Ids to drop and the claims touching them.
def find_drops(claims: list[dict[str, Any]], protected_text: str, pattern: str = DEFAULT_PATTERN,
               object_prefix: str = "organization:") -> tuple[set[str], set[str], list[dict[str, Any]]]:
    """Return (candidates, drops, claims removed)."""
    rx = re.compile(pattern)
    cand = {e for c in claims for e in (c["subject"], c["object"]) if rx.search(_name(e))}
    drop = set()
    for n in cand:
        if n in protected_text:
            continue
        touching = [c for c in claims if n in (c["subject"], c["object"])]
        if touching and all(c["subject"] == n and c["relationship"] == "applies_to" and c["object"].startswith(object_prefix)
                            for c in touching):
            drop.add(n)
    return cand, drop, [c for c in claims if c["subject"] in drop or c["object"] in drop]


def _load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _save(p: Path, d: Any) -> None:
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the counts and, with --apply, rewrite the area files and the ledger."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area-dir", required=True, type=Path)
    ap.add_argument("--pattern", default=DEFAULT_PATTERN)
    ap.add_argument("--object-prefix", default="organization:")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    area = a.area_dir
    doc = _load(area_file(area, "assertions"))
    claims = doc["assertions"]
    corr = area / "corrections.json"
    cand, drop, gone = find_drops(claims, corr.read_text(encoding="utf-8") if corr.exists() else "", a.pattern, a.object_prefix)
    print(f"candidates: {len(cand)}; dropped: {len(drop)}; kept (content or human correction): {len(cand) - len(drop)}; "
          f"claims removed: {len(gone)}")
    if not a.apply:
        return 0
    doc["assertions"] = [c for c in claims if c not in gone]
    _save(area_file(area, "assertions"), doc)
    for f in ("concept_descriptions.json", "titles.json"):
        if (area / f).exists():
            d = _load(area / f)
            for n in drop:
                d.pop(n, None)
            _save(area / f, d)
    if (area / "node-kinds.json").exists():
        nk = _load(area / "node-kinds.json")
        for key in ("kinds", "locked"):
            v = nk.get(key)
            if isinstance(v, dict):
                for n in drop:
                    v.pop(n, None)
            elif isinstance(v, list):
                nk[key] = [x for x in v if x not in drop]
        _save(area / "node-kinds.json", nk)
    ledger = history_file(area, "purge-ledger.json")
    ledger.parent.mkdir(exist_ok=True)
    old = _load(ledger) if ledger.exists() else []
    old.append({"nodes": sorted(drop), "claims": gone})
    _save(ledger, old)
    print(f"written; ledger: {ledger.relative_to(area).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
