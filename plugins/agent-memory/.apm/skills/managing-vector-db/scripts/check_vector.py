"""Purpose: The one checklist for a vector index. Checks what a script can settle and lists what only a person can confirm.

An index that is built can still find the wrong files, so a project keeps a few questions whose answer is known in
`vector_questions.json`. The check fails if a search does not return the expected file. Changes nothing.

Key Input Dependencies: backend.py, a profile in the consumer's vector_profiles.json, and vector_questions.json beside it.

Usage:
    python3 check_vector.py [--profile NAME] [--limit 5]

Script/Function Index:
    row               one checklist line
    read_questions    the known questions for a profile
    check_index       settings, freshness and the recorded decision
    check_questions   search for each known question
    main              command line
"""
import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from backend import open_backend
from console import report_errors
from constants import DEFAULT_LIMIT, QUESTIONS_NAME, consumer_project_root
from vector_config import read_profiles

if TYPE_CHECKING:
    from index import VectorIndex  # needs numpy, which --help does not

READY = "ready"
MIN_QUESTIONS = 3
ASK_USER = ("The user chose the store and model", "The user agreed which files are searchable, and which are left out",
            "Trial copies, backups and old indexes were removed")


def row(passed: bool, text: str, fix: str = "") -> dict[str, Any]:
    """Return one line. `fix` says what to do when it fails."""
    return {"passed": passed, "text": text, "fix": fix}


def read_questions(root: Path, profile: str) -> list[dict[str, str]]:
    """Return the known questions. An unknown field is refused, so a typing mistake cannot hide a question."""
    path = root / QUESTIONS_NAME
    questions = json.loads(path.read_text(encoding="utf-8")).get(profile, []) if path.is_file() else []
    for item in questions:
        if not isinstance(item, dict) or set(item) != {"question", "finds"} or not all(isinstance(v, str) and v.strip() for v in item.values()):
            raise ValueError(f"{QUESTIONS_NAME}: each entry needs only `question` and `finds`, both with text: {item}")
    return questions


def check_index(index: "VectorIndex", root: Path, decision: str | None) -> list[dict[str, Any]]:
    """Compare the index with its files and settings."""
    audit = index.audit()
    gaps = {"missing": audit.missing, "changed": audit.changed, "removed": audit.removed}
    count = ", ".join(f"{len(items)} {name}" for name, items in gaps.items() if items)
    return [
        row(audit.state == READY, f"The index state is: {audit.state}", "See references/vector-db-audit.md"),
        row(not count, f"All {audit.sources} files are up to date in the index" if not count else f"Files differ from the index: {count}",
            "Run ingest.py, preview, then --apply"),
        row(bool(decision) and (root / str(decision)).is_file(), "The reasons for the store and model are saved", "references/selection.md, Record and verify"),
    ]


def check_questions(index: "VectorIndex", questions: list[dict[str, str]], limit: int) -> list[dict[str, Any]]:
    """Search for each known question and look for the expected file or folder."""
    enough = row(len(questions) >= MIN_QUESTIONS, f"{len(questions)} known questions (at least {MIN_QUESTIONS})",
                 f"Agree them with the user and add them to {QUESTIONS_NAME}")
    rows = [enough]
    for item in questions:
        wanted = item["finds"].rstrip("/")
        found = [hit.source for hit in index.search(item["question"], limit).hits]
        passed = any(source == wanted or source.startswith(f"{wanted}/") for source in found)
        rows.append(row(passed, f"\"{item['question']}\" finds {item['finds']}", f"Found instead: {', '.join(dict.fromkeys(found)) or 'nothing'}"))
    return rows


def main() -> int:
    """Print the checklist. Return 1 if a check failed."""
    parser = argparse.ArgumentParser(description="Check that a vector index is current and finds the right files")
    parser.add_argument("--profile", help="Profile name; default: default_profile")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="How many results may hold the expected file")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    with report_errors():
        root, index = consumer_project_root(), open_backend(args.profile)
        settings = read_profiles(root)
        name = args.profile or settings["default_profile"]
        rows = check_index(index, root, settings["profiles"][name].get("decision"))
        questions = read_questions(root, name)
        rows += check_questions(index, questions, args.limit) if index.store.version else [
            row(False, "The index is not built, so no question was tried", "Run ingest.py, preview, then --apply")]
    for item in rows:
        print(f"[{'x' if item['passed'] else ' '}] {item['text']}" + ("" if item["passed"] else f"\n      {item['fix']}"))
    print(*(f"[user] {text}" for text in ASK_USER), sep="\n")
    return int(not all(item["passed"] for item in rows))


if __name__ == "__main__":
    sys.exit(main())
