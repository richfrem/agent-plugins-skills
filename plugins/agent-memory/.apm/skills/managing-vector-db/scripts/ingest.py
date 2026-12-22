"""Purpose: Make a profile's index match its input. Previews unless --apply is given.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 ingest.py --profile NAME [--only PATH] [--rebuild] [--apply]

Script/Function Index:
    refuse_removed_flags    name the replacement for an old option
    add_sync_options        options shared with vector.py
    sync                    run a sync from parsed arguments
    main                    command line
"""
import argparse
import sys
from collections.abc import Sequence

from backend import open_backend
from console import log, report_errors, show
from vector_types import SyncResult

REPLACED = {
    "--full": "--rebuild", "--file": "--only PATH", "--folder": "--only PATH", "--topic": "--only PATH",
    "--since": "a plain sync, which skips unchanged files, or --only PATH", "--preview": "no option; previewing is the default"}


def refuse_removed_flags(parser: argparse.ArgumentParser, arguments: Sequence[str]) -> None:
    """Stop with the replacement when an old option is used."""
    for item in arguments:
        name = item.split("=", 1)[0]
        if name in REPLACED:
            parser.error(f"{name} was removed. Use {REPLACED[name]}")


def add_sync_options(parser: argparse.ArgumentParser) -> None:
    """Add what a sync accepts."""
    parser.add_argument("--apply", action="store_true", help="Write. Without it, only show what would change")
    parser.add_argument("--only", action="append", default=[], metavar="PATH",
                        help="Limit everything, including removals, to this file or folder. Can be repeated")
    parser.add_argument("--rebuild", action="store_true", help="Build a new index, check it, then switch to it")
    parser.add_argument("--download-model", action="store_true", help="Allow the first download of the model")


def sync(args: argparse.Namespace) -> SyncResult:
    """Sync the chosen profile."""
    if args.download_model and not args.apply:
        raise ValueError("--download-model needs --apply")
    result = open_backend(args.profile).sync(args.apply, args.only, args.rebuild, download_model=args.download_model)
    if not args.apply and (result.added or result.changed or result.removed or result.rebuilt):
        log("Preview only. Nothing was written. Use --apply to write.")
    return result


def main() -> int:
    """Sync, or preview. Return 1 if any source failed."""
    parser = argparse.ArgumentParser(description="Make a vector index match its input")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    add_sync_options(parser)
    refuse_removed_flags(parser, sys.argv[1:])
    args = parser.parse_args()
    with report_errors():
        result = sync(args)
    show(result)
    return int(bool(result.failed))


if __name__ == "__main__":
    sys.exit(main())
