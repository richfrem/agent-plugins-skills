"""Purpose: Remove index entries whose input is gone or no longer selected. Previews unless --apply is given.

This is a sync that only removes, so it needs no model.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 cleanup.py --profile NAME [--only PATH] [--apply]

Script/Function Index:
    main    command line
"""
import argparse
import sys

from backend import open_backend
from console import report_errors


def main() -> int:
    """Preview or delete."""
    parser = argparse.ArgumentParser(description="Remove index entries whose input is gone or excluded")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--only", action="append", default=[], metavar="PATH", help="Limit to this file or folder")
    parser.add_argument("--apply", action="store_true", help="Delete. Without it, only list what would go")
    args = parser.parse_args()
    with report_errors():
        result = open_backend(args.profile).sync(args.apply, args.only, removals_only=True)
    for source in result.removed:
        print(f"   [{'REMOVED' if result.applied else 'WOULD REMOVE'}] {source}")
    print(f"{len(result.removed)} stale sources" + ("" if result.applied or not result.removed else ". Use --apply to delete."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
