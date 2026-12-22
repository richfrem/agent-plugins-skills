#!/usr/bin/env python3
"""
Purpose:
    Initialize, locate, summarize, and check source revisions for named
    knowledge-area workspaces (`ontology-area.yaml`). Supports Git-ignored
    repo-relative roots (verified via `git check-ignore`), local pointer
    registration for out-of-root areas, and revision-impact detection that
    preserves prior evidence and review history.

Key Input Dependencies:
    - PyYAML (`pip install -r requirements.txt`).
    - yaml_loader.py and constants.py in this folder.
    - Optional git binary for `git check-ignore` verification.

Usage:
    python3 workspace.py init --repo . --id document-validation --title "Document validation" --root temp/knowledge-area-document-validation [--expect-ignored]
    python3 workspace.py locate --repo . --name "document validation"
    python3 workspace.py status --manifest <path/to/ontology-area.yaml>
    python3 workspace.py check-revision --manifest <path/to/ontology-area.yaml> --source-id SRC-1 --new-revision v2
    python3 workspace.py check-freshness --manifest <path/to/ontology-area.yaml> --repo-root <path/to/repo> [--update-state]

Index:
    DEFAULT_SEARCH_ROOTS               repo-relative folders scanned for manifests
    MANIFEST_FILENAME                  standard manifest filename
    EMPTY_COMPANIONS                   empty sources/assertions files seeded by init
    POINTER_REL_PATH                   local pointer map for out-of-root areas
    is_git_ignored                     verify whether a path is gitignored
    _load_pointers, _save_pointers     read/write local out-of-root area pointers
    _normalize_name                    case/separator-insensitive area matching
    init_workspace                     create or preserve manifest and pointer
    _preserve_existing_manifest        keep a matching manifest, refuse a conflict
    locate_workspace                   find area manifest (exact ID > title; error on ambiguity)
    _match_manifests                   match candidates by id, then title
    workspace_status                   summarize ontology, sources and assertions
    _find_source_revision              read recorded revision for one source id
    _find_affected_assertions          list assertions referencing one source id
    check_source_revision              detect affected assertions on source update
    _md5_file                          compute MD5 hex digest for a file
    _load_file_state                   read a saved file-state snapshot
    _repo_baseline                     choose the baseline for one source repo
    _mtime_may_hide_a_rewrite          detect whether mtime/size matches previous snapshot
    classify_source_files              partition repo files into added/modified/unchanged/removed
    check_repo_freshness               compare repo files against source_hashes.json
    build_parser, main                 command line interface
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from constants import EXIT_ERRORS, EXIT_OK, EXIT_UNREADABLE
from yaml_loader import DuplicateKeyError, load_yaml_file, yaml

MANIFEST_FILENAME = "ontology-area.yaml"
HISTORY_FOLDER = "history"
DEFAULT_SEARCH_ROOTS = (
    "temp", "docs/ontologies", "ontologies", "ontology", "analysis/ontology",
)
POINTER_REL_PATH = Path(".agent") / "ontology-areas.json"
DEFAULT_PATHS = {
    "ontology": "ontology.yaml",
    "sources": "sources.yaml",
    "assertions": "assertions.json",
    "overrides": "overrides.json",
    "review_log": "review-log.md",
    "graph": "report/ontology.graph.json",
    "report": "report/index.html",
    "aliases": "aliases.json",
    "file_state": "source_hashes.json",
}


# Find a file by its manifest key, so a renamed file is never missed.
def area_file(area: Path, key: str) -> Path:
    """Return the path the area's manifest gives for `key`, or the standard one."""
    manifest = area / MANIFEST_FILENAME
    doc = yaml.safe_load(manifest.read_text(encoding="utf-8")) if manifest.is_file() else None
    paths = (doc.get("paths") if isinstance(doc, dict) else None) or {}
    return area / (paths.get(key) or DEFAULT_PATHS[key])


# Keep records of imports and bulk changes out of the way of the files people maintain.
def history_file(area: Path, name: str) -> Path:
    """Return the path for a record in `history/`, or where an older version already saved it."""
    older = area / name
    return older if older.exists() else area / HISTORY_FOLDER / name


# Empty companion files a first `ingest_claims.py merge` or export needs; existing files are kept.
EMPTY_COMPANIONS = {"sources": "sources: []\n", "assertions": '{"assertions": []}\n'}


# Check whether a path is ignored by Git in `repo_root`.
def is_git_ignored(repo_root: Path, target_path: Path) -> bool:
    """Return True if `git check-ignore` reports `target_path` as ignored."""
    try:
        rel = str(target_path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return False
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "check-ignore", "-q", rel],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


# Read the local out-of-root area pointer map if present.
def _load_pointers(repo_root: Path) -> dict[str, dict[str, str]]:
    """Return `{area_id: {title, manifest}}` from the local pointer file."""
    ptr_file = repo_root / POINTER_REL_PATH
    if not ptr_file.exists():
        return {}
    try:
        data = json.loads(ptr_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


# Persist the local out-of-root area pointer map.
def _save_pointers(repo_root: Path, pointers: dict[str, dict[str, str]]) -> None:
    """Write `{area_id: {title, manifest}}` to `.agent/ontology-areas.json`."""
    ptr_file = repo_root / POINTER_REL_PATH
    ptr_file.parent.mkdir(parents=True, exist_ok=True)
    ptr_file.write_text(json.dumps(pointers, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# Normalize an area id or title for case- and separator-insensitive matching.
def _normalize_name(text: str) -> str:
    """Lowercase and collapse hyphens/underscores/whitespace to single spaces."""
    return " ".join(text.strip().lower().replace("-", " ").replace("_", " ").split())


# Create a knowledge-area manifest without clobbering an existing one.
def init_workspace(
    repo_root: Path,
    area_id: str,
    title: str,
    root: Path,
    expect_ignored: bool = False,
) -> dict[str, Any]:
    """Initialize a knowledge area, or preserve an existing matching manifest."""
    resolved_repo = repo_root.resolve()
    target_dir = (resolved_repo / root).resolve() if not root.is_absolute() else root.resolve()
    ignored = is_git_ignored(resolved_repo, target_dir)
    if expect_ignored and not ignored:
        raise ValueError(f"path '{root}' is not Git-ignored; add it to .gitignore before writing")
    manifest_path = target_dir / MANIFEST_FILENAME
    if manifest_path.exists():
        return _preserve_existing_manifest(manifest_path, area_id, title, ignored)
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "report").mkdir(parents=True, exist_ok=True)
    try:
        rel_root: str | None = target_dir.relative_to(resolved_repo).as_posix()
    except ValueError:
        rel_root = None
    manifest_data: dict[str, Any] = {
        "schema_version": 1,
        "id": area_id,
        "title": title,
        "git_ignored": ignored,
        "paths": dict(DEFAULT_PATHS),
    }
    if rel_root is not None:
        manifest_data["repo_relative_root"] = rel_root
    manifest_path.write_text(yaml.safe_dump(manifest_data, sort_keys=False), encoding="utf-8")
    for key, empty in EMPTY_COMPANIONS.items():
        companion = target_dir / DEFAULT_PATHS[key]
        if not companion.exists():
            companion.write_text(empty, encoding="utf-8")
    in_default_root = rel_root is not None and any(
        rel_root == r or rel_root.startswith(f"{r}/") for r in DEFAULT_SEARCH_ROOTS
    )
    if not in_default_root:
        pointers = _load_pointers(resolved_repo)
        pointers[area_id] = {"title": title, "manifest": str(manifest_path)}
        _save_pointers(resolved_repo, pointers)
    return {
        "manifest": str(manifest_path),
        "git_ignored": ignored,
        "pointer_registered": not in_default_root,
        "preserved": False,
    }


# Return an existing manifest when id/title match, or raise on conflict.
def _preserve_existing_manifest(
    manifest_path: Path,
    area_id: str,
    title: str,
    ignored: bool,
) -> dict[str, Any]:
    """Preserve existing manifest paths when matching; fail on id/title conflict."""
    existing = load_yaml_file(manifest_path)
    if not isinstance(existing, dict):
        raise ValueError(f"existing manifest at '{manifest_path}' is not a mapping")
    ex_id, ex_title = str(existing.get("id", "")), str(existing.get("title", ""))
    if ex_id != area_id or ex_title != title:
        raise ValueError(
            f"manifest already exists at '{manifest_path}' for id={ex_id!r}, title={ex_title!r}; "
            f"refusing to overwrite with id={area_id!r}, title={title!r}"
        )
    return {
        "manifest": str(manifest_path),
        "git_ignored": bool(existing.get("git_ignored", ignored)),
        "pointer_registered": False,
        "preserved": True,
        "paths": existing.get("paths", {}),
    }


# Locate a knowledge-area manifest preferring exact ID over title, failing on ambiguity.
def locate_workspace(repo_root: Path, query: str) -> dict[str, Any]:
    """Find a knowledge area by id or title; return ambiguity list on multiple hits."""
    resolved_repo = repo_root.resolve()
    needle = _normalize_name(query)
    candidates: list[Path] = []
    for rel_root in DEFAULT_SEARCH_ROOTS:
        base = resolved_repo / rel_root
        if base.exists():
            candidates.extend(sorted(base.rglob(MANIFEST_FILENAME)))
    for entry in _load_pointers(resolved_repo).values():
        ptr_path = Path(entry.get("manifest", ""))
        if ptr_path.exists() and ptr_path.resolve() not in {c.resolve() for c in candidates}:
            candidates.append(ptr_path)
    id_matches, title_matches = _match_manifests(candidates, needle)
    winning = id_matches if id_matches else title_matches
    if not winning:
        return {"found": False, "ambiguous": False, "query": query}
    if len(winning) > 1:
        return {
            "found": False,
            "ambiguous": True,
            "query": query,
            "candidates": [m["manifest"] for m in winning],
        }
    hit = dict(winning[0])
    hit["found"] = True
    return hit


# Partition candidate manifests into exact-ID matches and title matches.
def _match_manifests(
    candidates: list[Path],
    needle: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (id_matches, title_matches) for `needle` across candidate paths."""
    id_matches: list[dict[str, Any]] = []
    title_matches: list[dict[str, Any]] = []
    for manifest_path in candidates:
        try:
            doc = load_yaml_file(manifest_path)
        except (OSError, DuplicateKeyError, yaml.YAMLError):
            continue
        if not isinstance(doc, dict):
            continue
        area_id = str(doc.get("id", ""))
        title = str(doc.get("title", ""))
        rec = {"id": area_id, "title": title, "manifest": str(manifest_path), "paths": doc.get("paths", {})}
        if _normalize_name(area_id) == needle:
            id_matches.append(rec)
        elif _normalize_name(title) == needle:
            title_matches.append(rec)
    return id_matches, title_matches


# Summarize what files exist and what review work is pending in a workspace.
def workspace_status(manifest_path: Path) -> dict[str, Any]:
    """Load a manifest and report existing artifacts, sources, and pending items."""
    doc = load_yaml_file(manifest_path)
    if not isinstance(doc, dict):
        raise ValueError("manifest top level must be a mapping")
    base_dir = manifest_path.parent
    paths = doc.get("paths") if isinstance(doc.get("paths"), dict) else {}
    resolved = {k: str((base_dir / v).resolve()) for k, v in paths.items() if isinstance(v, str)}
    present = {k: Path(p).exists() for k, p in resolved.items()}
    sources_count = 0
    if present.get("sources"):
        src_doc = load_yaml_file(Path(resolved["sources"]))
        if isinstance(src_doc, dict) and isinstance(src_doc.get("sources"), list):
            sources_count = len(src_doc["sources"])
    assertions_count = 0
    if present.get("assertions"):
        raw = json.loads(Path(resolved["assertions"]).read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("assertions"), list):
            assertions_count = len(raw["assertions"])
    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "manifest": str(manifest_path.resolve()),
        "paths": resolved,
        "present": present,
        "sources_count": sources_count,
        "assertions_count": assertions_count,
    }


# Look up the recorded revision for one source id from sources.yaml.
def _find_source_revision(status: dict[str, Any], source_id: str) -> str | None:
    """Return the recorded revision string for `source_id`, or None if absent."""
    if not status["present"].get("sources"):
        return None
    src_doc = load_yaml_file(Path(status["paths"]["sources"]))
    sources = src_doc.get("sources") if isinstance(src_doc, dict) else None
    for src in sources or []:
        if isinstance(src, dict) and src.get("id") == source_id:
            rev = src.get("revision")
            return str(rev) if rev is not None else None
    return None


# Return assertions referencing `source_id` along with their prior review state.
def _find_affected_assertions(
    status: dict[str, Any],
    source_id: str,
    changed: bool,
) -> list[dict[str, Any]]:
    """List assertions citing `source_id` without modifying prior review records."""
    if not status["present"].get("assertions"):
        return []
    raw = json.loads(Path(status["paths"]["assertions"]).read_text(encoding="utf-8"))
    assertions = raw.get("assertions") if isinstance(raw, dict) else None
    affected: list[dict[str, Any]] = []
    for asn in assertions or []:
        refs = asn.get("evidence_refs") if isinstance(asn, dict) else None
        if not isinstance(refs, list):
            continue
        matched = [r for r in refs if isinstance(r, dict) and r.get("source_id") == source_id]
        if matched:
            rev_cited = matched[0].get("revision")
            affected.append({
                "id": asn.get("id"),
                "subject": asn.get("subject"),
                "relationship": asn.get("relationship"),
                "reviewed_revision": rev_cited,
                "prior_review": asn.get("review"),
                "needs_re_review": changed or (rev_cited is not None and str(rev_cited) != str(asn.get("current_revision", rev_cited))),
            })
    return affected


# Identify assertions affected when a registered source moves to a new revision.
def check_source_revision(
    manifest_path: Path,
    source_id: str,
    new_revision: str,
) -> dict[str, Any]:
    """Compare `new_revision` against recorded source and list affected assertions."""
    status = workspace_status(manifest_path)
    prev_revision = _find_source_revision(status, source_id)
    changed = prev_revision != new_revision
    return {
        "area_id": status["id"],
        "source_id": source_id,
        "previous_revision": prev_revision,
        "new_revision": new_revision,
        "changed": changed,
        "affected_assertions": _find_affected_assertions(status, source_id, changed),
    }


# Compute the MD5 hex digest for a file without loading it all at once.
def _md5_file(path: Path) -> str:
    """Return the lowercase MD5 hex digest of `path`."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Return True when cached stat metadata cannot prove the file bytes are unchanged.
def _mtime_may_hide_a_rewrite(prev: dict[str, Any] | None, stat_res: os.stat_result) -> bool:
    """Return True if size, nanosecond mtime, or prior MD5 is missing or changed."""
    if not isinstance(prev, dict) or not prev.get("md5"):
        return True
    if prev.get("size") != stat_res.st_size:
        return True
    return prev.get("mtime_ns") != stat_res.st_mtime_ns


# Read a saved file-state snapshot, normalising Windows path separators.
def _load_file_state(state_path: Path | None) -> dict[str, Any]:
    """Return the snapshot at `state_path` keyed by forward-slash paths, or an empty dict."""
    if not state_path or not state_path.exists():
        return {}
    loaded = json.loads(state_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        return {}
    return {key.replace("\\", "/"): value for key, value in loaded.items()}


# Pick the per-repo baseline, falling back to the older shared file when it describes this repo.
def _repo_baseline(shared_path: Path, root: Path, files: list[Path]) -> tuple[Path, dict[str, Any]]:
    """Return `(state_path, previous_state)` for one source repository."""
    key = re.sub(r"[^A-Za-z0-9_.-]+", "-", root.name) or "repo"
    state_path = shared_path.with_name(f"{shared_path.stem}.{key}{shared_path.suffix}")
    if state_path.exists():
        return state_path, _load_file_state(state_path)
    legacy = _load_file_state(shared_path)
    current = {path.resolve().relative_to(root).as_posix() for path in files if path.resolve().is_relative_to(root)}
    return state_path, legacy if current & legacy.keys() else {}


# Partition repo files into added, modified, unchanged, and removed buckets.
def classify_source_files(
    repo_root: Path,
    files: list[Path],
    state_path: Path | None = None,
    *,
    update_state: bool = False,
    force_hash: bool = False,
    prev_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare `files` under `repo_root` against `state_path` MD5 snapshots."""
    if prev_state is None:
        prev_state = _load_file_state(state_path)

    added: list[str] = []
    modified: list[str] = []
    unchanged: list[str] = []
    new_state: dict[str, Any] = {}
    root_resolved = repo_root.resolve()

    for path in sorted(files):
        resolved = path.resolve()
        try:
            rel = resolved.relative_to(root_resolved).as_posix()
        except ValueError:
            rel = str(resolved)
        stat_res = resolved.stat()
        prev = prev_state.get(rel)
        if not force_hash and not _mtime_may_hide_a_rewrite(prev, stat_res):
            md5 = str(prev["md5"])
            unchanged.append(rel)
        else:
            md5 = _md5_file(resolved)
            if prev is None:
                added.append(rel)
            elif prev.get("md5") != md5:
                modified.append(rel)
            else:
                unchanged.append(rel)
        new_state[rel] = {
            "size": stat_res.st_size,
            "mtime_ns": stat_res.st_mtime_ns,
            "md5": md5,
        }

    removed = sorted(k for k in prev_state if k not in new_state)
    if update_state and state_path is not None:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(new_state, indent=2) + "\n", encoding="utf-8")

    return {
        "added": added,
        "modified": modified,
        "unchanged": unchanged,
        "removed": removed,
        "state_path": str(state_path) if state_path else None,
        "state_updated": bool(update_state and state_path is not None),
    }


# Compare files in a repository against the knowledge area's source_hashes.json.
def check_repo_freshness(
    manifest_path: Path,
    repo_root: Path,
    *,
    update_state: bool = False,
    source_id: str | None = None,
) -> dict[str, Any]:
    """Scan `repo_root` and classify changed files relative to `source_hashes.json`."""
    from discover_repo import SKIP_DIRS

    status = workspace_status(manifest_path)
    shared_state = status["paths"].get("file_state") or str(manifest_path.resolve().parent / "source_hashes.json")
    root = repo_root.resolve()
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            files.append(Path(dirpath) / fname)

    state_path, previous = _repo_baseline(Path(shared_state), root, files)
    diff = classify_source_files(root, files, state_path, update_state=update_state, prev_state=previous)
    changed = bool(diff["added"] or diff["modified"] or diff["removed"])
    result: dict[str, Any] = {
        "area_id": status["id"],
        "repo_root": str(root),
        "changed": changed,
        "baseline_found": bool(previous),
        **diff,
    }
    if source_id:
        result["source_id"] = source_id
        result["affected_assertions"] = _find_affected_assertions(status, source_id, changed)
    return result


# Build the command line parser for workspace management subcommands.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser with init, locate, status, check-revision and check-freshness."""
    parser = argparse.ArgumentParser(description="Manage named ontology knowledge areas.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="initialize a knowledge-area workspace")
    p_init.add_argument("--repo", default=".", help="repository root")
    p_init.add_argument("--id", required=True, help="area identifier")
    p_init.add_argument("--title", required=True, help="human-readable title")
    p_init.add_argument("--root", required=True, help="workspace root directory")
    p_init.add_argument("--expect-ignored", action="store_true", help="fail if root is not Git-ignored")

    p_loc = sub.add_parser("locate", help="find a knowledge area by id or title")
    p_loc.add_argument("--repo", default=".", help="repository root")
    p_loc.add_argument("--name", required=True, help="area id or title")

    p_stat = sub.add_parser("status", help="summarize an existing workspace")
    p_stat.add_argument("--manifest", required=True, help="path to ontology-area.yaml")

    p_rev = sub.add_parser("check-revision", help="find assertions impacted by a source revision")
    p_rev.add_argument("--manifest", required=True, help="path to ontology-area.yaml")
    p_rev.add_argument("--source-id", required=True, help="source id")
    p_rev.add_argument("--new-revision", required=True, help="incoming revision string")

    p_fresh = sub.add_parser("check-freshness", help="classify repo files against recorded MD5 hashes")
    p_fresh.add_argument("--manifest", required=True, help="path to ontology-area.yaml")
    p_fresh.add_argument("--repo-root", required=True, help="path to source repository root")
    p_fresh.add_argument("--source-id", default=None, help="optional source id to list affected assertions")
    p_fresh.add_argument("--update-state", action="store_true", help="persist updated source_hashes.json")
    return parser


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Dispatch workspace subcommands and print JSON results."""
    args = build_parser().parse_args(argv)
    if yaml is None:
        print("PyYAML is required: pip install -r requirements.txt", file=sys.stderr)
        return EXIT_UNREADABLE
    try:
        if args.cmd == "init":
            result = init_workspace(Path(args.repo), args.id, args.title, Path(args.root), args.expect_ignored)
        elif args.cmd == "locate":
            result = locate_workspace(Path(args.repo), args.name)
            if not result.get("found"):
                print(json.dumps(result, indent=2))
                return EXIT_ERRORS
        elif args.cmd == "status":
            result = workspace_status(Path(args.manifest))
        elif args.cmd == "check-revision":
            result = check_source_revision(Path(args.manifest), args.source_id, args.new_revision)
        else:
            result = check_repo_freshness(
                Path(args.manifest),
                Path(args.repo_root),
                update_state=args.update_state,
                source_id=args.source_id,
            )
    except (OSError, ValueError, DuplicateKeyError, yaml.YAMLError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return EXIT_ERRORS
    print(json.dumps(result, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
