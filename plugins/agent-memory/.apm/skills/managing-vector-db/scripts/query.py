"""Purpose: Search a profile's index and print readable results.

Key Input Dependencies: backend.py and a profile in the consumer's vector_profiles.json.

Usage:
    python3 query.py "search text" --profile NAME [--strict]

Script/Function Index:
    status_line    say whether the results are complete
    display        print hits; other skills read the `Status:` and `Source:` lines
    main           command line
"""
import argparse
import sys

from backend import open_backend
from console import report_errors
from constants import DEFAULT_LIMIT
from vector_types import SearchResult

EXCERPT = 1000
REFUSED_STRICT = 3
SUMMARY_HEADER = "--- RLM SUPER-RAG CONTEXT ---"


def status_line(result: SearchResult) -> str:
    """Return `complete`, `partial` or `empty`, with the reason if sources are left out."""
    word = "empty" if not result.hits else "complete" if result.complete else "partial"
    gaps = "" if result.complete else f" ({len(result.stale_sources)} stale, {len(result.missing_sources)} missing)"
    return f"Status: {word}{gaps}"


def display(result: SearchResult) -> None:
    """Print the status, then each hit with its similarity, source, ID and an excerpt."""
    print(status_line(result))
    if not result.hits:
        print("[WARN] No matching context found.")
    for number, hit in enumerate(result.hits, 1):
        print(f"\n{'=' * 60}\n[RESULT {number}] (Similarity: {hit.similarity:.4f})")
        print(f"Source: {hit.source}\nChunk ID: {hit.id}")
        if hit.text.startswith(SUMMARY_HEADER):
            print("[RLM] Super-RAG Context Applied")
        print("-" * 60)
        print(hit.text if len(hit.text) <= EXCERPT else hit.text[:EXCERPT] + "\n... [TRUNCATED] ...")


def main() -> int:
    """Search and print."""
    parser = argparse.ArgumentParser(description="Search a vector index")
    parser.add_argument("query", help="What to search for")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="How many distinct passages to return")
    parser.add_argument("--group", help="Search one group of prepared records")
    parser.add_argument("--strict", action="store_true", help="Refuse, with exit code 3, if any source is out of date")
    args = parser.parse_args()
    if not args.query.strip() or args.limit < 1:
        parser.error("query needs text and a positive --limit")
    try:
        with report_errors():
            result = open_backend(args.profile).search(args.query, args.limit, args.group, args.strict)
    except SystemExit as exc:
        from index import Incomplete  # needs numpy, which --help does not

        if isinstance(exc.__cause__, Incomplete):
            print(exc, file=sys.stderr)
            return REFUSED_STRICT
        raise
    display(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
