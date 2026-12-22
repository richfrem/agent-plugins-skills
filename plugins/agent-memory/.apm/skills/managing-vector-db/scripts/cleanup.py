"""Purpose: Remove index entries whose input no longer exists. Previews unless --apply is given.

The profile decides which backend runs; this command does not know or care.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 cleanup.py --profile NAME [--apply]

Script/Function Index:
    main    command line
"""
import argparse
import sys

from backend import open_backend, report_errors


def main() -> int:
    """Preview or delete."""
    parser = argparse.ArgumentParser(description="Remove index entries whose input is gone")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--apply", action="store_true", help="Delete. Without it, only list what would go")
    args = parser.parse_args()
    with report_errors():
        result = open_backend(args.profile).cleanup(args.apply)
    for source in result["sources"]:
        print(f"   [{'REMOVED' if result['applied'] else 'WOULD REMOVE'}] {source}")
    print(f"{result['removed']} stale sources" + ("" if result["applied"] or not result["removed"] else ". Use --apply to delete."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
