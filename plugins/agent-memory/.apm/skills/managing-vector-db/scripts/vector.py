"""Purpose: One command for every operation, with JSON results. Ingestion and cleanup preview unless --apply is given.

The profile decides which backend runs; this command does not know or care.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 vector.py ingest|query|audit|cleanup --profile NAME [options]

Script/Function Index:
    parse    check the options for each operation
    run      call the backend
    main     command line
"""
import argparse
import sys
from typing import Any

from backend import open_backend, report_errors, show
from constants import DEFAULT_LIMIT
from ingest import add_ingest_options, ingest_options


def parse() -> argparse.Namespace:
    """Give each operation only its own options."""
    parser = argparse.ArgumentParser(description="Operate a vector index")
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("ingest", "query", "audit", "cleanup"):
        sub = modes.add_parser(mode)
        sub.add_argument("--profile", required=True)
        if mode in ("ingest", "cleanup"):
            sub.add_argument("--apply", action="store_true", help="Write. Without it, only preview")
        if mode == "ingest":
            add_ingest_options(sub)
        if mode == "query":
            sub.add_argument("--text", required=True)
            sub.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
            sub.add_argument("--group", help="Prepared records: search one group")
            sub.add_argument("--include-text", action="store_true", help="Include the matching passages")
    args = parser.parse_args()
    if args.mode == "query" and (not args.text.strip() or args.limit < 1):
        parser.error("query needs --text and a positive limit")
    if args.mode == "ingest" and args.download_model and not args.apply:
        parser.error("downloads require --apply")
    return args


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Call the operation on whichever backend the profile selects."""
    backend = open_backend(args.profile)
    if args.mode == "ingest":
        return backend.ingest(ingest_options(args, args.apply))
    if args.mode == "query":
        return {"profile": args.profile, "backend": backend.profile.backend,
                "hits": backend.query(args.text, args.limit, args.group, args.include_text)}
    return backend.audit() if args.mode == "audit" else backend.cleanup(args.apply)


def main() -> int:
    """Run one operation. Return 1 if any input failed."""
    args = parse()
    with report_errors():
        result = run(args)
    show(result)
    return int(result.get("failed", 0) > 0)


if __name__ == "__main__":
    sys.exit(main())
