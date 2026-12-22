"""Purpose: Route named consumer profiles to local exact search or existing Chroma tools.

Only import a backend after selecting it. Local input is a complete, prefiltered
JSONL collection. Legacy Chroma flags remain available on the original scripts.

Key Input Dependencies: Standard library, constants, selected local or Chroma adapter.
"""
import argparse
import json
import sqlite3
import subprocess
import zipfile
import sys
from pathlib import Path

from constants import (
    COLLECTION, DEFAULT_LIMIT, LEGACY_COMMANDS, LOCAL_PROVIDER, LOCAL_SUFFIX, PROFILE_PATH,
    RELATIONAL, SNAPSHOT, consumer_project_root,
)


def arguments() -> argparse.Namespace:
    """Validate operation-specific options without importing storage packages."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=LEGACY_COMMANDS)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--text")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--group")
    parser.add_argument("--include-text", action="store_true", help="Include approved source passages for local hits")
    parser.add_argument("--since", type=int, help="Chroma incremental hours")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--download-model", action="store_true")
    args = parser.parse_args()
    if args.mode == "query":
        if not (args.text or "").strip() or args.limit < 1:
            parser.error("query needs --text and a positive limit")
    elif args.text or args.group or args.include_text:
        parser.error("--text and --group are query options")
    if args.apply and args.mode not in ("ingest", "cleanup"):
        parser.error("--apply is only for ingestion or cleanup")
    if args.download_model and (args.mode != "ingest" or not args.apply):
        parser.error("downloads require ingest --apply")
    return args


def chroma(args: argparse.Namespace) -> None:
    """Forward supported flags to the original profile-aware CLI."""
    if args.group or args.download_model or args.include_text:
        raise ValueError("Use Chroma's own profile and model settings")
    if args.mode == "ingest" and (not args.apply or not args.since or args.since < 1):
        raise ValueError("Use --since HOURS --apply for incremental Chroma ingestion")
    command = [sys.executable, str(Path(__file__).with_name(LEGACY_COMMANDS[args.mode])),
               "--profile", args.profile]
    if args.mode == "query":
        command.extend(["--limit", str(args.limit), "--", args.text])
    if args.mode == "ingest":
        command.extend(["--since", str(args.since)])
    elif args.apply:
        command.append("--apply")
    raise SystemExit(subprocess.call(command))


def local(args: argparse.Namespace, profile: dict, root: Path) -> dict:
    """Constrain input/output to the consumer root and preview all local writes."""
    from local_store import LocalIndex, SQLiteStore, Snapshot

    backend = profile["backend"]
    if profile["provider"] != LOCAL_PROVIDER:
        raise ValueError("Unsupported local embedding provider")
    source = (root / profile["records"]).resolve()
    target = (root / profile["index"]).resolve()
    if not all(p.is_relative_to(root) for p in (source, target)) or source == target:
        raise ValueError("Choose distinct input and index paths inside the consumer root")
    if target.suffix != LOCAL_SUFFIX[backend] or not profile["revision"].strip():
        raise ValueError("Check index extension and embedding revision")
    store = {SNAPSHOT: Snapshot, RELATIONAL: SQLiteStore}[backend](target)
    index = LocalIndex(store, source, profile["embedding_model"], profile["revision"])
    result = dict(profile=args.profile, backend=backend, source=str(source), index=str(target),
                  records=len(index.records),
                  changed=len(index.changed), removed=len(index.removed), applied=False)
    if args.mode == "query":
        result["hits"] = index.search(args.text, args.limit, args.group)
        if getattr(args, "include_text", False):
            for hit in result["hits"]:
                hit["text"], hit["group"] = index.records[hit["id"]]
    elif args.apply:
        if args.mode == "cleanup" and index.changed:
            raise ValueError("Ingest pending changes before cleanup")
        if index.removed:
            result["pruned"] = len(index.removed)
        if index.changed or index.removed:
            target.parent.mkdir(parents=True, exist_ok=True)
            store.sync(index.updates(args.download_model), index.removed)
            result["applied"] = True
    return result


def main() -> None:
    """Refuse unknown backend names and retain untagged Chroma profiles."""
    args = arguments()
    root = consumer_project_root()
    try:
        config = json.loads((root / PROFILE_PATH).read_text(encoding="utf-8"))
        profile = config["profiles"][args.profile]
        backend = profile.get("backend", COLLECTION)
        if args.since is not None and (backend != COLLECTION or args.mode != "ingest"):
            raise ValueError("--since requires Chroma ingest")
        if backend == COLLECTION:
            chroma(args)
        elif backend in LOCAL_SUFFIX:
            target = (root / profile["index"]).resolve()
            for name, other in config["profiles"].items():
                if name != args.profile and other.get("index") and (root / other["index"]).resolve() == target:
                    raise ValueError("Index destination is shared by multiple profiles")
            print(json.dumps(local(args, profile, root), indent=2))
        else:
            raise ValueError("Unsupported backend")
    except (KeyError, ValueError, OSError, ImportError, TypeError, AttributeError,
            sqlite3.Error, zipfile.BadZipFile, EOFError) as exc:
        raise SystemExit(f"Vector operation refused: {exc}") from exc


if __name__ == "__main__":
    main()
