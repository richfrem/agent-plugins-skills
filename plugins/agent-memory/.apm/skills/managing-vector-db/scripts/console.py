"""Purpose: Print progress and results the same way in every command.

Key Input Dependencies: Python standard library.

Script/Function Index:
    log              progress on stderr
    show             a result as JSON on stdout
    report_errors    turn expected failures into a short message and exit code 1
"""
import dataclasses
import json
import sqlite3
import sys
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

EXPECTED_ERRORS = (KeyError, ValueError, OSError, ImportError, TypeError, AttributeError, RuntimeError,
                   sqlite3.Error, zipfile.BadZipFile, EOFError)


def log(message: str) -> None:
    """Write progress to stderr, so stdout holds only results."""
    print(message, file=sys.stderr)


def show(result: Any) -> None:
    """Print a result as JSON."""
    value = dataclasses.asdict(result) if dataclasses.is_dataclass(result) else result
    print(json.dumps(value, indent=2, ensure_ascii=False))


@contextmanager
def report_errors() -> Iterator[None]:
    """Exit with a one-line message on an expected failure."""
    try:
        yield
    except EXPECTED_ERRORS as exc:
        raise SystemExit(f"Vector operation refused: {exc}") from exc
