#!/usr/bin/env python3
"""Make a local, UNBOUND copy of a cloned Copilot Studio agent workspace so the copy can be modified safely.

    python copy_agent.py <source-workspace> <new-name> [--dest-dir <dir>] [--schema-name <schema>] [--execute]

A cloned workspace is bound to the live agent (.mcs/conn.json holds its agent id; settings.mcs.yml holds its
schemaName). A plain folder copy would still point at the original, and pushing it would overwrite the
original. This script instead:
  * copies the workspace to <dest-dir>/<new-name> (default dest-dir: the source's parent folder);
  * leaves out .mcs/ (the sync binding) so the copy cannot be pushed to the original agent by accident;
  * sets displayName to <new-name>;
  * replaces the old schemaName with the new one everywhere: inside text files (settings, skill and knowledge
    metadata) AND in file and folder names (component files are named after the schema), so every component
    gets a unique schema name in Dataverse. The new schemaName defaults to
    <publisher-prefix>_<new-name lowercased, non-alphanumerics -> _> using the source's prefix.

LOCAL ONLY: no pac call, no tenant change. Dry run by default (prints the plan and counts); --execute writes
the copy. The copy is NOT an agent in any environment until you create it online
(references/copy-agent.md: pac copilot init + copy the files in + push, owner-run).

Dependencies: Python 3.9+ (standard library only).
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

TEXT_EXT = {".yml", ".yaml", ".md", ".json", ".txt", ".csv", ".html"}
SKIP_DIRS = {".mcs"}


def read_scalar(path: Path, key: str) -> str | None:
    m = re.search(rf"^{key}:\s*(.+?)\s*$", path.read_text(encoding="utf-8-sig"), re.M)
    return m.group(1).strip("\"'") if m else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="cloned agent workspace folder (contains settings.mcs.yml)")
    ap.add_argument("new_name", help="display name AND folder name of the copy, e.g. NewAgent")
    ap.add_argument("--dest-dir", help="parent folder for the copy (default: the source's parent)")
    ap.add_argument("--schema-name", help="schema name for the copy (default: derived from the source prefix + new name)")
    ap.add_argument("--execute", action="store_true", help="write the copy (default: dry run)")
    a = ap.parse_args()

    src = Path(a.source).resolve()
    settings = src / "settings.mcs.yml"
    if not settings.is_file():
        sys.exit(f"{src} is not an agent workspace (no settings.mcs.yml).")
    if not re.fullmatch(r"[A-Za-z0-9_\- ]+", a.new_name):
        sys.exit("new_name may contain only letters, digits, space, '-' and '_'.")
    old_schema = read_scalar(settings, "schemaName")
    old_display = read_scalar(settings, "displayName")
    if not old_schema or "_" not in old_schema:
        sys.exit("Could not read schemaName (expected '<prefix>_<name>') from settings.mcs.yml.")
    prefix = old_schema.split("_", 1)[0]
    new_schema = a.schema_name or f"{prefix}_{re.sub(r'[^a-z0-9]+', '_', a.new_name.lower()).strip('_')}"
    if not re.fullmatch(r"[A-Za-z0-9]+_[A-Za-z0-9_]+", new_schema):
        sys.exit(f"Invalid schema name: {new_schema}")
    if new_schema == old_schema:
        sys.exit("The new schema name equals the source's; choose a different name.")
    dest = (Path(a.dest_dir).resolve() if a.dest_dir else src.parent) / a.new_name
    if dest.exists():
        sys.exit(f"{dest} already exists; refusing to overwrite. Choose another name or remove it yourself.")
    if dest == src or src in dest.parents:
        sys.exit("The copy must not be inside the source.")

    files = [p for p in src.rglob("*") if p.is_file() and not (set(p.relative_to(src).parts) & SKIP_DIRS)]
    edits = {}
    for p in files:
        if p.suffix.lower() in TEXT_EXT:
            t = p.read_bytes().decode("utf-8")  # keep CRLF/LF exactly as in the source
            n = t.replace(old_schema, new_schema)
            if p == settings and old_display:
                n = re.sub(r"^displayName:[^\r\n]*", f"displayName: {a.new_name}", n, count=1, flags=re.M)
            if n != t:
                edits[p] = n

    print(f"{'DRY RUN: ' if not a.execute else ''}copy {src.name} -> {dest}")
    print(f"  displayName : {old_display} -> {a.new_name}")
    print(f"  schemaName  : {old_schema} -> {new_schema}")
    renamed = sum(old_schema in str(p.relative_to(src)) for p in files)
    print(f"  files       : {len(files)} copied; {len(edits)} rewritten; {renamed} renamed; .mcs/ (sync binding) left out")
    if not a.execute:
        print("Dry run only. Add --execute to write the copy.")
        return 0

    for p in files:
        out = dest / Path(*[part.replace(old_schema, new_schema) for part in p.relative_to(src).parts])
        out.parent.mkdir(parents=True, exist_ok=True)
        if p in edits:
            out.write_bytes(edits[p].encode("utf-8"))
        else:
            shutil.copy2(p, out)
    left = sum(old_schema in q.read_bytes().decode("utf-8") for q in dest.rglob("*")
               if q.is_file() and q.suffix.lower() in TEXT_EXT)
    print(f"Done. Copy written to {dest} ({left} file(s) still mention the old schema name).")
    print("The copy is local only. To create it online (owner-run), see references/copy-agent.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
