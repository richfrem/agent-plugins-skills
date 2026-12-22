"""Purpose: Add new and changed input to a profile's index.

The profile decides which backend runs; this command does not know or care.

Key Input Dependencies: backend.py and a profile in the consumer's .agent/learning/vector_profiles.json.

Usage:
    python3 ingest.py --profile NAME --preview
    python3 ingest.py --profile NAME [--apply]

Script/Function Index:
    add_ingest_options    options shared with vector.py
    ingest_options        turn parsed arguments into IngestOptions
    main                  command line
"""
import argparse
import sys

from backend import IngestOptions, open_backend, report_errors, show


def add_ingest_options(parser: argparse.ArgumentParser) -> None:
    """Add the ingestion choices. Backends refuse the ones they do not support."""
    parser.add_argument("--rebuild", "--full", dest="full", action="store_true",
                        help="Project files: build a new index, check it, then switch to it")
    parser.add_argument("--since", type=int, metavar="HOURS", help="Project files: only those modified recently")
    parser.add_argument("--file", help="Project files: one file, relative to the project")
    parser.add_argument("--folder", help="Project files: one folder, relative to the project")
    parser.add_argument("--download-model", action="store_true", help="Prepared records: allow the first model download")


def ingest_options(args: argparse.Namespace, apply: bool) -> IngestOptions:
    """Build the options and refuse a window that makes no sense."""
    if args.since is not None and args.since < 1:
        raise ValueError("--since needs at least 1 hour")
    return IngestOptions(apply, args.full, args.since, args.file, args.folder, args.download_model)


def main() -> int:
    """Ingest, or preview. Return 1 if any input failed."""
    parser = argparse.ArgumentParser(description="Add new and changed input to a vector index")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--preview", action="store_true", help="Show what would change and write nothing")
    parser.add_argument("--apply", action="store_true",
                        help="Write. Needed for prepared records; project-file profiles write unless --preview is set")
    add_ingest_options(parser)
    args = parser.parse_args()
    with report_errors():
        backend = open_backend(args.profile)
        apply = not args.preview and (args.apply or backend.ingest_writes_by_default)
        result = backend.ingest(ingest_options(args, apply))
    show(result)
    return int(result["failed"] > 0)


if __name__ == "__main__":
    sys.exit(main())
