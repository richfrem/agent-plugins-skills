"""Check a pre-analyzed code map or structured handoff JSON before ingesting it.

    python3 check_handoff.py <handoff.json> [--json]

Accepts a JSON list of items, or an object holding one under `items`, `evidence` or
`findings`. Each item must say where it came from and what it proves:

- `source_path`: non-empty string, relative to the analyzed repository.
- `line`: integer >= 1.
- `evidence_kind`: `visibility` (a menu, button or page shows something) or
  `enforcement` (code or data actually blocks or allows it).

A visibility item that claims to grant or deny access (`claim` of `enforces`, `grants`,
`denies` or `blocks`) is flagged: hiding a button is not access control.

Offline and read-only. Exit 0 when clean, 1 on findings, 2 when unreadable.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

EVIDENCE_KINDS = frozenset({"visibility", "enforcement"})
ENFORCING_CLAIMS = frozenset({"enforces", "grants", "denies", "blocks"})


# Pull the item list out of the accepted handoff shapes.
def items_of(doc: Any) -> list[Any] | None:
    """Return the list of items, or None when the shape is not recognised."""
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        for key in ("items", "evidence", "findings"):
            if isinstance(doc.get(key), list):
                return doc[key]
    return None


# Check every item; return findings as {where, message}.
def check(doc: Any) -> list[dict[str, str]]:
    """Return findings for a parsed handoff document."""
    items = items_of(doc)
    if items is None:
        return [{"where": "$", "message": "expected a list, or an object with `items`, `evidence` or `findings`"}]
    findings: list[dict[str, str]] = []
    for i, item in enumerate(items):
        where = f"$[{i}]"
        if not isinstance(item, dict):
            findings.append({"where": where, "message": "item must be an object"})
            continue
        path = item.get("source_path")
        if not isinstance(path, str) or not path.strip():
            findings.append({"where": where, "message": "missing `source_path`"})
        elif path.startswith("/") or ":\\" in path:
            findings.append({"where": where, "message": "`source_path` must be relative to the analyzed repository"})
        line = item.get("line")
        if isinstance(line, bool) or not isinstance(line, int) or line < 1:
            findings.append({"where": where, "message": "`line` must be an integer >= 1"})
        kind = item.get("evidence_kind")
        if kind not in EVIDENCE_KINDS:
            findings.append({"where": where, "message": f"`evidence_kind` must be one of {sorted(EVIDENCE_KINDS)}"})
        elif kind == "visibility" and item.get("claim") in ENFORCING_CLAIMS:
            findings.append({
                "where": where,
                "message": f"visibility evidence cannot claim `{item['claim']}`: cite the code that enforces it",
            })
    return findings


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Print findings and return 0, 1 or 2."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        doc = json.loads(args.path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"cannot read {args.path}: {exc}", file=sys.stderr)
        return 2
    findings = check(doc)
    if args.json:
        print(json.dumps({"ok": not findings, "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"ERROR {f['where']}: {f['message']}")
        print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
