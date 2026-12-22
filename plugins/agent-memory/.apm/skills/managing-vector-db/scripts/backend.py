"""Purpose: The interface every vector backend implements, and the factory that picks one from a profile.

Commands call these methods and never name a backend. To add a backend, implement VectorBackend and register the
class in BACKENDS. Backend packages are imported only when a profile selects them.

Key Input Dependencies: vector_config (profile loading), constants (backend names).

Script/Function Index:
    IngestOptions    what to ingest and whether to write
    VectorBackend    ingest, query, audit, cleanup and probes
    open_backend     return the backend a profile asks for
    report_errors    turn expected failures into a short message and exit code 1
"""
import importlib
import json
import sqlite3
import sys
import zipfile
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from constants import COLLECTION, RELATIONAL, SNAPSHOT
from vector_config import Profile, load_profile

# Backend name in the profile -> module and class.
BACKENDS = {
    SNAPSHOT: ("local_store", "LocalBackend"),
    RELATIONAL: ("local_store", "LocalBackend"),
    COLLECTION: ("chroma_backend", "ChromaBackend"),
}
EXPECTED_ERRORS = (KeyError, ValueError, OSError, ImportError, TypeError, AttributeError, RuntimeError,
                   sqlite3.Error, zipfile.BadZipFile, EOFError)


@dataclass(frozen=True)
class IngestOptions:
    """Choices for one ingestion. A backend refuses the ones it does not support."""

    apply: bool = False
    full: bool = False
    since: int | None = None
    file: str | None = None
    folder: str | None = None
    download_model: bool = False


class VectorBackend(ABC):
    """One configured index. Results use the same keys for every backend."""

    # Option names this backend accepts beyond the common ones.
    supported: frozenset[str] = frozenset()
    # Whether ingest.py writes without --apply. vector.py always previews first.
    ingest_writes_by_default = False

    def __init__(self, profile: Profile) -> None:
        """Keep the profile; subclasses open their own storage."""
        self.profile = profile

    def require_supported(self, **options: Any) -> None:
        """Refuse options that were set but mean nothing to this backend."""
        for name, value in options.items():
            if value and name not in self.supported:
                raise ValueError(f"--{name.replace('_', '-')} is not available for {self.profile.backend} profiles")

    @abstractmethod
    def ingest(self, options: IngestOptions) -> dict[str, Any]:
        """Add new and changed input. Return at least `records`, `changed`, `removed` and `applied`."""

    @abstractmethod
    def query(self, text: str, limit: int, group: str | None = None, include_text: bool = False) -> list[dict[str, Any]]:
        """Return hits, best first, with `id`, `source`, `score`, `metric` and optional `text`."""

    @abstractmethod
    def audit(self) -> dict[str, Any]:
        """Compare input with the index, changing no records.

        Return `records`, `missing` (sources not indexed), `changed` (missing or edited) and `removed` (counts).
        """

    @abstractmethod
    def cleanup(self, apply: bool = False) -> dict[str, Any]:
        """Preview or delete entries whose input is gone. Return `removed`, `sources` and `applied`."""

    @abstractmethod
    def probes(self, topic: str | None = None) -> Iterator[tuple[str, str, str]]:
        """Yield `(label, text, expected_source)` to test that a search leads back to its source."""


def open_backend(name: str | None = None, root: Path | None = None) -> VectorBackend:
    """Return the backend for a named profile, or for the default profile."""
    profile = load_profile(name, root)
    if profile.backend not in BACKENDS:
        raise ValueError(f"Unsupported backend: {profile.backend}")
    module, cls = BACKENDS[profile.backend]
    return getattr(importlib.import_module(module), cls)(profile)


def log(message: str) -> None:
    """Write progress to stderr, so stdout holds only results."""
    print(message, file=sys.stderr)


def show(result: Any) -> None:
    """Print a result as JSON."""
    print(json.dumps(result, indent=2, ensure_ascii=False))


@contextmanager
def report_errors() -> Iterator[None]:
    """Exit with a one-line message on an expected failure."""
    try:
        yield
    except EXPECTED_ERRORS as exc:
        raise SystemExit(f"Vector operation refused: {exc}") from exc
