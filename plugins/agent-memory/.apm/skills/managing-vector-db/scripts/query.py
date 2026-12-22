"""Purpose: Search a profile's index and print readable results.

The profile decides which backend runs; this command does not know or care.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 query.py "search text" --profile NAME

Script/Function Index:
    display    print hits; other skills read the `Source:` lines
    main       command line
"""
import argparse
import sys
from typing import Any

from backend import open_backend, report_errors

EXCERPT = 1000


def display(hits: list[dict[str, Any]]) -> None:
    """Print each hit with its score, source, ID and an excerpt."""
    if not hits:
        print("[WARN] No matching context found.")
    for number, hit in enumerate(hits, 1):
        text = hit["text"]
        print(f"\n{'=' * 60}\n[RESULT {number}] (Score: {hit['score']:.4f}, {hit['metric']})")
        print(f"Source: {hit['source']}\nChunk ID: {hit['id']}")
        if hit.get("has_rlm_context"):
            print("[RLM] Super-RAG Context Applied")
        print("-" * 60)
        print(text if len(text) <= EXCERPT else text[:EXCERPT] + "\n... [TRUNCATED] ...")


def main() -> int:
    """Search and print."""
    parser = argparse.ArgumentParser(description="Search a vector index")
    parser.add_argument("query", help="What to search for")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--limit", type=int, default=5,
                        help="Matches to fetch; matches sharing one parent passage are shown once")
    parser.add_argument("--group", help="Prepared records: search one group")
    args = parser.parse_args()
    if not args.query.strip() or args.limit < 1:
        parser.error("query needs text and a positive --limit")
    with report_errors():
        hits = open_backend(args.profile).query(args.query, args.limit, args.group, include_text=True)
    display(hits)
    return 0


if __name__ == "__main__":
    sys.exit(main())
