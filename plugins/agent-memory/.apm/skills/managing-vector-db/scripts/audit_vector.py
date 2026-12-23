"""Purpose: Report what a profile's index is missing, without changing any records.

Key Input Dependencies: backend.py and a profile in the consumer's vector_profiles.json.

Usage:
    python3 audit_vector.py --profile NAME [--report FILE] [--csv FILE]
    python3 audit_vector.py --profile NAME --files    every file, its state and when it was loaded, as JSON

Script/Function Index:
    format_report    readable summary of an audit
    write_file       save text, creating its folder
    main             command line
"""
import argparse
import csv
import io
import json
import sys
from datetime import datetime
from pathlib import Path

from backend import open_backend
from console import report_errors
from vector_types import AuditResult


def format_report(result: AuditResult) -> str:
    """Return the audit as text."""
    total, missing = result.sources, len(result.missing)
    coverage = (total - missing) / total * 100 if total else 0
    lines = [
        "--- VECTOR INDEX AUDIT ---",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Profile:   {result.profile}",
        f"State:     {result.state}",
        "",
        f"Expected:           {total}",
        f"Indexed:            {total - missing} ({coverage:.2f}%)",
        f"Missing:            {missing}",
        f"Changed since:      {len(result.changed)}",
        f"No longer in input: {len(result.removed)}"]
    return "\n".join(lines + ([f"Built with other:   {', '.join(result.mismatch)}"] if result.mismatch else []))


def write_file(path: str, text: str) -> None:
    """Save text and say where."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"[OK] Saved {target}")


def main() -> int:
    """Audit and print. Exits with an error if the input or index cannot be read."""
    parser = argparse.ArgumentParser(description="Compare a vector index with its input")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--csv", help="Save the missing sources as CSV")
    parser.add_argument("--report", help="Save the report as text")
    parser.add_argument("--files", action="store_true", help="Print each file's state and load date as JSON")
    args = parser.parse_args()
    with report_errors():
        if args.files:
            print(json.dumps({"files": open_backend(args.profile).files()}, indent=1))
            return 0
        result = open_backend(args.profile).audit()
        report = format_report(result)
        print(report)
        if args.report:
            write_file(args.report, report + "\n")
        if args.csv:
            rows = io.StringIO()
            csv.writer(rows, lineterminator="\n").writerows([["Missing"], *([m] for m in result.missing)])
            write_file(args.csv, rows.getvalue())
    return 0


if __name__ == "__main__":
    sys.exit(main())
