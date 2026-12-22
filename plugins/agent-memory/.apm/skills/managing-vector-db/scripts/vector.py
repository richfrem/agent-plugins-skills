"""Purpose: One command for every operation, with JSON results. Run `status` first. Writes preview unless --apply is given.

Key Input Dependencies: backend.py and profiles in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 vector.py status [--profile NAME]
    python3 vector.py sync|query|audit|cleanup|rollback --profile NAME [options]

Script/Function Index:
    parse     check the options for each operation
    status    describe every profile, or one
    run       carry out one operation
    main      command line
"""
import argparse
import sys
from typing import Any

from backend import open_backend
from console import EXPECTED_ERRORS, report_errors, show
from constants import DEFAULT_LIMIT, consumer_project_root, profiles_path
from ingest import add_sync_options, refuse_removed_flags, sync
from vector_config import read_profiles


def parse() -> argparse.Namespace:
    """Give each operation only its own options."""
    parser = argparse.ArgumentParser(description="Operate vector indexes")
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("status", "sync", "query", "audit", "cleanup", "rollback"):
        sub = modes.add_parser(mode, aliases=["ingest"] if mode == "sync" else [])
        sub.add_argument("--profile", required=mode != "status")
        if mode == "sync":
            add_sync_options(sub)
        if mode in ("cleanup", "rollback"):
            sub.add_argument("--apply", action="store_true", help="Write. Without it, only preview")
        if mode == "cleanup":
            sub.add_argument("--only", action="append", default=[], metavar="PATH")
        if mode == "query":
            sub.add_argument("--text", required=True)
            sub.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
            sub.add_argument("--group", help="Search one group of prepared records")
            sub.add_argument("--strict", action="store_true", help="Refuse if any source is out of date")
    refuse_removed_flags(parser, sys.argv[1:])
    args = parser.parse_args()
    if args.mode == "query" and (not args.text.strip() or args.limit < 1):
        parser.error("query needs --text and a positive limit")
    return args


def status(only: str | None) -> dict[str, Any]:
    """Describe each profile. One broken profile does not hide the others."""
    data = read_profiles(consumer_project_root())
    if only and only not in data["profiles"]:
        raise ValueError(f"Profile '{only}' not found. Available: {sorted(data['profiles']) or 'none'}")
    result = {}
    for name, settings in data["profiles"].items():
        if only in (None, name):
            try:
                result[name] = {**open_backend(name).status(), "decision": settings.get("decision")}
            except EXPECTED_ERRORS as exc:
                result[name] = {"state": "error", "error": str(exc)}
    return {"settings_file": str(profiles_path(consumer_project_root())), "default_profile": data.get("default_profile"), "profiles": result}


def run(args: argparse.Namespace) -> Any:
    """Carry out one operation."""
    if args.mode == "status":
        return status(args.profile)
    if args.mode in ("sync", "ingest"):
        return sync(args)
    index = open_backend(args.profile)
    if args.mode == "query":
        return index.search(args.text, args.limit, args.group, args.strict)
    if args.mode == "cleanup":
        return index.sync(args.apply, args.only, removals_only=True)
    return index.rollback(args.apply) if args.mode == "rollback" else index.audit()


def main() -> int:
    """Run one operation. Return 1 if any source failed."""
    args = parse()
    with report_errors():
        result = run(args)
    show(result)
    return int(bool(getattr(result, "failed", None)))


if __name__ == "__main__":
    sys.exit(main())
