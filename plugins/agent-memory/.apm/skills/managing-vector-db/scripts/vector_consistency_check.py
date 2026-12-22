"""Purpose: Check that searching for known text still leads back to its source.

The profile decides which backend runs; this command does not know or care.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 vector_consistency_check.py --profile NAME [--topic FOLDER]

Script/Function Index:
    check    search for one probe and return OK, DRIFT or ERROR
    main     command line
"""
import argparse
import sys
from collections import Counter

from backend import VectorBackend, open_backend, report_errors

TOP_RESULTS = 3


def check(backend: VectorBackend, text: str, source: str) -> tuple[str, str]:
    """Return a status and, unless it is OK, what was found instead."""
    try:
        found = [hit["source"] for hit in backend.query(text, TOP_RESULTS)]
    except Exception as exc:
        return "ERROR", str(exc)
    if not found:
        return "ERROR", "no results"
    return ("OK", "") if source in found else ("DRIFT", f"found {', '.join(found)}")


def main() -> int:
    """Check every probe. Return 1 if any search could not run."""
    parser = argparse.ArgumentParser(description="Check that searches lead back to their source")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--topic", help="Project files: folder of Markdown notes to check (required for them)")
    args = parser.parse_args()
    counts: Counter[str] = Counter()
    with report_errors():
        backend = open_backend(args.profile)
        for label, text, source in backend.probes(args.topic):
            status, detail = check(backend, text, source)
            counts[status] += 1
            print(f"  [{status}] {label}" + (f": {detail}" if detail else ""))
    total = counts.total()
    print(f"[DONE] Stable: {counts['OK']}/{total}, drift: {counts['DRIFT']}, errors: {counts['ERROR']}")
    return int(counts["ERROR"] > 0)


if __name__ == "__main__":
    sys.exit(main())
