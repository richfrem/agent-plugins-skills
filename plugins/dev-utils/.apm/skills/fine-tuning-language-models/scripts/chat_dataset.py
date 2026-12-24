#!/usr/bin/env python3
"""
Purpose:
    Read and validate chat-format JSONL training data (contract version 1, see
    references/dataset-contract.md). Standard library only, offline, no GPU.

Key Input Dependencies:
    - A UTF-8 JSONL file with one {"messages": [...]} object per line.
    - Optional sidecar manifest (JSON) with `classification` and `files` SHA-256 values.

Usage:
    python3 chat_dataset.py train.jsonl
    python3 chat_dataset.py train.jsonl --eval-file eval.jsonl --manifest manifest.json

Exit codes: 0 valid, 1 invalid data, 2 a file cannot be read.
Findings name the line and the problem, never the text of a message.

Index:
    DatasetError          raised when a file cannot be read
    row_fingerprint       SHA-256 of the messages in one row
    check_messages        problems in one `messages` value
    load_chat_rows        parse a file into rows and problems
    summarize             validate one file and return a report
    check_overlap         rows or questions shared by train and evaluation data
    check_manifest        compare a sidecar manifest with the data files
    validate_dataset      full report for train, evaluation and manifest
    build_parser, main    command line interface
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

CONTRACT_VERSION = 1
ROLES = ("system", "user", "assistant")
CLASSIFICATIONS = ("public", "internal", "restricted")
MAX_REPORTED_ERRORS = 50


# Raised for unreadable input, as opposed to readable but invalid data.
class DatasetError(Exception):
    """A dataset or manifest file is missing, unreadable or not UTF-8."""


# Identify a row by its messages only, so extra keys do not hide a duplicate.
def row_fingerprint(messages: list[dict[str, str]]) -> str:
    """Return the SHA-256 of the canonical JSON of `messages`."""
    text = json.dumps(messages, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


# Check the shape and the turn order that common chat templates accept.
def check_messages(messages: Any) -> list[str]:
    """Return the problems found in one `messages` value."""
    if not isinstance(messages, list) or not messages:
        return ["`messages` must be a non-empty list"]
    problems: list[str] = []
    for i, message in enumerate(messages):
        if not isinstance(message, dict) or set(message) != {"role", "content"}:
            problems.append(f"messages[{i}] must have exactly `role` and `content`")
            continue
        if message["role"] not in ROLES:
            problems.append(f"messages[{i}].role must be one of {', '.join(ROLES)}")
        if not isinstance(message["content"], str) or not message["content"].strip():
            problems.append(f"messages[{i}].content must be non-empty text")
    if problems:
        return problems
    turns = [m["role"] for m in messages]
    if turns[0] == "system":
        turns = turns[1:]
    expected = ["user", "assistant"] * (len(turns) // 2)
    if not turns or turns != expected:
        problems.append("turns must be an optional system message, then user/assistant pairs ending with assistant")
    return problems


# Split on "\n" only: str.splitlines() also breaks on U+2028, which is legal inside JSON text.
def load_chat_rows(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (valid rows, problems) for a JSONL file; each problem has a line number."""
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise DatasetError(f"cannot read {path}: {type(exc).__name__}") from exc
    rows: list[dict[str, Any]] = []
    problems: list[dict[str, Any]] = []
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            problems.append({"line": number, "problem": "not valid JSON"})
            continue
        found = check_messages(row.get("messages")) if isinstance(row, dict) else ["row must be a JSON object"]
        if found:
            problems.extend({"line": number, "problem": p} for p in found)
        else:
            rows.append(row)
    if not rows and not problems:
        problems.append({"line": 0, "problem": "the file has no rows"})
    return rows, problems


# One file: counts, hash and problems.
def summarize(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return (report, rows) for one dataset file."""
    rows, problems = load_chat_rows(path)
    seen = Counter(row_fingerprint(r["messages"]) for r in rows)
    sizes = [sum(len(m["content"]) for m in r["messages"]) for r in rows]
    report = {
        "path": str(path.resolve()),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "valid": not problems,
        "rows": len(rows),
        "duplicate_rows": sum(n - 1 for n in seen.values()),
        "largest_row_chars": max(sizes, default=0),
        "problem_count": len(problems),
        "problems": problems[:MAX_REPORTED_ERRORS],
    }
    return report, rows


# Leakage check between training and held-out data.
def check_overlap(train: list[dict[str, Any]], held_out: list[dict[str, Any]]) -> dict[str, int]:
    """Count held-out rows whose full text or user turns also appear in training data."""

    def questions(row: dict[str, Any]) -> str:
        """Return the user turns, with case and spacing ignored."""
        return "\n".join(" ".join(m["content"].lower().split()) for m in row["messages"] if m["role"] == "user")

    rows = {row_fingerprint(r["messages"]) for r in train}
    asked = {questions(r) for r in train}
    return {
        "shared_rows": sum(row_fingerprint(r["messages"]) in rows for r in held_out),
        "shared_questions": sum(questions(r) in asked for r in held_out),
    }


# A sidecar manifest pins the files and carries the classification of the data.
def check_manifest(path: Path, files: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the manifest classification and any mismatch with the data files."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DatasetError(f"cannot read {path}: {type(exc).__name__}") from exc
    manifest = manifest if isinstance(manifest, dict) else {}
    problems: list[str] = []
    classification = manifest.get("classification")
    if classification not in CLASSIFICATIONS:
        problems.append(f"`classification` must be one of {', '.join(CLASSIFICATIONS)}")
        classification = None
    pinned = manifest.get("files")
    pinned = pinned if isinstance(pinned, dict) else {}
    for report in files:
        name = Path(report["path"]).name
        if pinned.get(name) != report["sha256"]:
            problems.append(f"{name} is not listed in `files` with its current SHA-256")
    return {
        "path": str(path.resolve()),
        "valid": not problems,
        "classification": classification,
        "problems": problems,
    }


# Everything a caller needs before training.
def validate_dataset(train: Path, held_out: Path | None = None, manifest: Path | None = None) -> dict[str, Any]:
    """Return the combined report; `valid` is False when any check fails."""
    train_report, train_rows = summarize(train)
    report: dict[str, Any] = {"contract_version": CONTRACT_VERSION, "train": train_report}
    files = [train_report]
    valid = train_report["valid"]
    if held_out:
        eval_report, eval_rows = summarize(held_out)
        report["eval"] = eval_report
        report["overlap"] = check_overlap(train_rows, eval_rows)
        files.append(eval_report)
        valid = valid and eval_report["valid"] and not any(report["overlap"].values())
    if manifest:
        report["manifest"] = check_manifest(manifest, files)
        valid = valid and report["manifest"]["valid"]
    return {"valid": valid, **report}


# Command line definition.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    p = argparse.ArgumentParser(description="Validate chat-format JSONL training data (offline).")
    p.add_argument("train_file", type=Path)
    p.add_argument("--eval-file", type=Path, help="held-out chat JSONL; must share no row or question with training data")
    p.add_argument("--manifest", type=Path, help="sidecar JSON with `classification` and `files` hashes")
    return p


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Print the JSON report and return the exit code."""
    a = build_parser().parse_args(argv)
    try:
        report = validate_dataset(a.train_file, a.eval_file, a.manifest)
    except DatasetError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
