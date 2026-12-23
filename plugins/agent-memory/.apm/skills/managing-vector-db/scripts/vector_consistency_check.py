"""Purpose: Check that searching for known text still leads back to its source.

Key Input Dependencies: backend.py and a profile in the consumer's vector_profiles.json.

Usage:
    python3 vector_consistency_check.py --profile NAME [--only PATH]

Script/Function Index:
    check    search for one probe and return OK, DRIFT or ERROR
    main     command line
"""
import argparse
import sys
from collections import Counter
from typing import TYPE_CHECKING

from backend import open_backend
from console import report_errors
from ingest import refuse_removed_flags

if TYPE_CHECKING:
    from index import VectorIndex  # needs numpy, which --help does not

TOP_RESULTS = 3


def check(backend: "VectorIndex", text: str, source: str) -> tuple[str, str]:
    """Return a status and, unless it is OK, what was found instead."""
    try:
        found = [hit.source for hit in backend.search(text, TOP_RESULTS).hits]
    except Exception as exc:
        return "ERROR", str(exc)
    if not found:
        return "ERROR", "no results"
    return ("OK", "") if source in found else ("DRIFT", f"found {', '.join(found)}")


def main() -> int:
    """Check every probe. Return 1 if any search could not run."""
    parser = argparse.ArgumentParser(description="Check that searches lead back to their source")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--only", action="append", default=[], metavar="PATH",
                        help="Check only this file or folder. Can be repeated. Each check runs one search")
    refuse_removed_flags(parser, sys.argv[1:])
    args = parser.parse_args()
    counts: Counter[str] = Counter()
    with report_errors():
        backend = open_backend(args.profile)
        for probe in backend.probes(args.only):
            status, detail = check(backend, probe.text, probe.source)
            counts[status] += 1
            print(f"  [{status}] {probe.label}" + (f": {detail}" if detail else ""))
    total = counts.total()
    print(f"[DONE] Stable: {counts['OK']}/{total}, drift: {counts['DRIFT']}, errors: {counts['ERROR']}")
    return int(counts["ERROR"] > 0)


if __name__ == "__main__":
    sys.exit(main())
