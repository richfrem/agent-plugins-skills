"""
Purpose:
    Show, per file, when it last changed and whether the ontology and the search
    index have kept up, so only changed or new files are analysed again.

Key Input Dependencies:
    - an area manifest with `sources.yaml`; a Git repository.
    - optional: the JSON from `managing-vector-db` `audit_vector.py --files`.

Usage:
    python3 file_status.py --manifest <ontology-area.yaml> --repo-root <repo> [--vector-status FILE] [--all]

Index:
    changed_dates     last commit date of every tracked file
    file_status       one row per file
    main              command line
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from constants import EXIT_OK, EXIT_UNREADABLE
from workspace import area_file, compare_sources, repository_name, source_path
from yaml_loader import load_yaml_file

UNCOMMITTED = "uncommitted"


# One pass over history is far cheaper than one `git log` per file.
def changed_dates(root: Path) -> dict[str, str]:
    """Return {tracked path: date of its last commit, or `uncommitted`}."""
    def git(*args: str) -> list[str]:
        done = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", *args], capture_output=True, text=True, check=True)
        return done.stdout.split("\n")

    dates: dict[str, str] = {}
    day = ""
    for line in git("log", "--name-only", "--date=short", "--format=@%ad"):
        if line.startswith("@"):
            day = line[1:]
        elif line:
            dates.setdefault(line, day)
    tracked = {path for path in git("ls-files") if path}
    dirty = {path for path in git("diff", "--name-only", "HEAD") if path}
    return {path: UNCOMMITTED if path in dirty else dates.get(path, UNCOMMITTED) for path in sorted(tracked)}


# Join the three facts about each file.
def file_status(manifest: Path, root: Path, vector: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return rows of {path, changed_on, ontology, read_on, checked_on, search, loaded_on}."""
    area, root = manifest.resolve().parent, root.resolve()
    compared = compare_sources(manifest, root)
    records = {r["id"]: r for r in (load_yaml_file(area_file(area, "sources")) or {}).get("sources") or []}
    name = repository_name(root)
    read: dict[str, tuple[str, dict[str, Any]]] = {}
    for state in ("unchanged", "changed"):
        for item in compared[state]:
            record = records[item["source_id"]]
            read[source_path(record.get("locator"), name).rstrip("/")] = ("current" if state == "unchanged" else "behind", record)
    own = f"{area.relative_to(root).as_posix()}/" if area.is_relative_to(root) else None
    rows = []
    for path, day in changed_dates(root).items():
        if own and path.startswith(own):
            continue
        state, record = read.get(path) or next((v for k, v in read.items() if path.startswith(f"{k}/")), ("never read", {}))
        indexed = (vector or {}).get(path)
        rows.append({"path": path, "changed_on": day, "ontology": state, "read_on": record.get("read_on"),
                     "checked_on": record.get("checked_on"),
                     "search": indexed["state"] if indexed else ("not indexed" if vector is not None else "unknown"),
                     "loaded_on": indexed.get("loaded_on") if indexed else None})
    return rows


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the files that are behind, with counts for the rest."""
    parser = argparse.ArgumentParser(description="Which files have the ontology and search index not kept up with?")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--vector-status", type=Path, help="JSON from audit_vector.py --files")
    parser.add_argument("--all", action="store_true", help="list every file")
    args = parser.parse_args(argv)
    try:
        vector = json.loads(args.vector_status.read_text(encoding="utf-8"))["files"] if args.vector_status else None
        rows = file_status(args.manifest, args.repo_root, vector)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_UNREADABLE
    behind = [r for r in rows if r["ontology"] == "behind" or r["search"] in ("changed", "missing")]
    counts = {"files": len(rows), "ontology_behind": sum(r["ontology"] == "behind" for r in rows),
              "ontology_never_read": sum(r["ontology"] == "never read" for r in rows),
              "search_behind": sum(r["search"] in ("changed", "missing") for r in rows)}
    print(json.dumps({"counts": counts, "files": rows if args.all else behind}, indent=1))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
