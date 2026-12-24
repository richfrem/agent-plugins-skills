#!/usr/bin/env python3
"""
Purpose:
    Write one OpenAI-style chat payload per held-out prompt, so the same questions can be
    sent to the base model and to the fine-tuned adapter. Serving belongs to `colab-gpu-offload`
    or any local OpenAI-compatible server.

Key Input Dependencies:
    - JSONL prompts: {"id": "...", "prompt": "..."} or held-out chat rows {"messages": [...]}.
    - chat_dataset.py in the same folder.

Usage:
    python3 build_eval_payloads.py --prompts eval.jsonl --out-dir out/eval/payloads
    python3 build_eval_payloads.py --prompts prompts.jsonl --system-file system.txt --out-dir out/eval/payloads

Output: <id>.json per prompt. The expected answer of a chat row goes to references.jsonl and is
never part of a payload. Exit codes: 0 done, 1 invalid prompts, 2 a file cannot be read.

Index:
    PromptError        raised for a prompt row that cannot be used
    to_case            turn one row into (id, messages, expected answer)
    build_cases        read all rows and check their ids
    build_parser, main command line interface
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from chat_dataset import check_messages

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
REFERENCES = "references.jsonl"


# Row-level problem; the message names the line, not its text.
class PromptError(Exception):
    """A prompt row is malformed or its id is unusable."""


# Accept both prompt rows and held-out chat rows.
def to_case(row: Any, number: int, system: str | None) -> tuple[str, list[dict[str, str]], str | None]:
    """Return (id, messages without the final answer, expected answer or None)."""
    if not isinstance(row, dict):
        raise PromptError(f"line {number}: row must be a JSON object")
    case_id = row.get("id", f"row-{number:04d}")
    if not isinstance(case_id, str) or not SAFE_ID.fullmatch(case_id):
        raise PromptError(f"line {number}: id must be letters, digits, dot, dash or underscore")
    if "messages" in row:
        problems = check_messages(row["messages"])
        if problems:
            raise PromptError(f"line {number}: {problems[0]}")
        messages, expected = row["messages"][:-1], row["messages"][-1]["content"]
    elif isinstance(row.get("prompt"), str) and row["prompt"].strip():
        messages, expected = [{"role": "user", "content": row["prompt"]}], None
    else:
        raise PromptError(f"line {number}: needs `prompt` or `messages`")
    if system and messages[0]["role"] != "system":
        messages = [{"role": "system", "content": system}, *messages]
    return case_id, messages, expected


# Ids become file names, so they must be unique regardless of case.
def build_cases(path: Path, system: str | None) -> list[tuple[str, list[dict[str, str]], str | None]]:
    """Read every prompt row; raise PromptError on the first unusable one."""
    cases = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise PromptError(f"line {number}: not valid JSON") from exc
        case = to_case(row, number, system)
        if case[0].lower() in seen:
            raise PromptError(f"line {number}: duplicate id")
        seen.add(case[0].lower())
        cases.append(case)
    if not cases:
        raise PromptError("the file has no prompts")
    return cases


# Command line definition.
def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    p = argparse.ArgumentParser(description="Build held-out evaluation payloads.")
    p.add_argument("--prompts", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--system", help="system prompt for rows that have none")
    group.add_argument("--system-file", type=Path)
    p.add_argument("--max-tokens", type=int, default=256)
    p.add_argument("--temperature", type=float, default=0.2)
    return p


# Entry point.
def main(argv: list[str] | None = None) -> int:
    """Write the payloads and return the exit code."""
    a = build_parser().parse_args(argv)
    try:
        system = a.system_file.read_text(encoding="utf-8").strip() if a.system_file else a.system
        cases = build_cases(a.prompts, system)
    except PromptError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except (OSError, UnicodeDecodeError) as exc:
        print(f"ERROR: cannot read input: {exc}", file=sys.stderr)
        return 2
    a.out_dir.mkdir(parents=True, exist_ok=True)
    expected_rows = []
    for case_id, messages, expected in cases:
        payload = {"temperature": a.temperature, "max_tokens": a.max_tokens, "messages": messages}
        (a.out_dir / f"{case_id}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        if expected is not None:
            expected_rows.append(json.dumps({"id": case_id, "expected": expected}) + "\n")
    if expected_rows:
        (a.out_dir / REFERENCES).write_text("".join(expected_rows), encoding="utf-8")
    print(f"Wrote {len(cases)} payloads to {a.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
