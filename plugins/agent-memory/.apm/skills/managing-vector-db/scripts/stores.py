"""Purpose: Keep passages and vectors, and find the nearest ones. Knows nothing about files or models.

This module holds the interface and what every store shares: each build has its own versioned name, and one small
marker file says which build is active. Replacing an index means writing a new build and switching the marker last.

Key Input Dependencies: NumPy.

Script/Function Index:
    VectorStore    the interface, versions and rollback
"""
import copy
import json
import os
from abc import ABC, abstractmethod
from collections.abc import Collection, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np

from console import log
from vector_types import Capabilities, Passage, SourceState, StoreHit

MARKER_SUFFIX = ".active"


class VectorStore(ABC):
    """One index location, open at its active version."""

    kind = ""
    # Raise when the stored layout changes; older indexes then need a rebuild.
    format = 1
    capabilities: Capabilities

    def __init__(self, settings: dict[str, Any], root: Path) -> None:
        """Resolve the location and read which version is active."""
        self.settings = settings
        self.location = (root / settings["path"]).resolve()
        if not self.location.is_relative_to(root) or self.location == root:
            raise ValueError("store.path must be a location inside the project")
        self.keep_text = bool(settings.get("store_text", True))
        self.version: str | None = self.pointer().get("active")

    def fingerprint(self) -> dict[str, Any]:
        """Return what decides how the index is laid out."""
        return {"kind": self.kind, "format": self.format, "store_text": self.keep_text}

    def marker(self) -> Path:
        """Return the file that names the active version."""
        return self.location.with_name(self.location.name + MARKER_SUFFIX)

    def pointer(self) -> dict[str, str]:
        """Return the active and previous versions, or nothing if the index was never built."""
        return json.loads(self.marker().read_text(encoding="utf-8")) if self.marker().is_file() else {}

    def label(self, version: str | None) -> str | None:
        """Return a version's full name, for people."""
        return None if version is None else str(self.path_of(version))

    def staged(self) -> "VectorStore":
        """Return this store at a new, unused version."""
        store = copy.copy(self)
        store.version = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid4().hex[:6]}"
        return store

    def _point_to(self, active: str, previous: str | None) -> None:
        """Replace the marker in one step."""
        temporary = self.marker().with_name(self.marker().name + ".tmp")
        temporary.write_text(json.dumps({"active": active, "previous": previous}), encoding="utf-8")
        try:
            os.replace(temporary, self.marker())
        finally:
            temporary.unlink(missing_ok=True)

    def activate(self) -> str | None:
        """Make this version active. Keep the one it replaces, and delete only the one before that."""
        before = self.pointer()
        self._point_to(self.version, before.get("active"))
        if before.get("previous"):
            older = copy.copy(self)
            older.version = before["previous"]
            try:
                older.discard()
            except Exception as exc:
                log(f"[WARN] Could not delete the older index {older.label(older.version)}: {exc}")
        return before.get("active")

    def rollback(self) -> tuple[str, str]:
        """Swap the active and previous versions. Return both, new active first."""
        now = self.pointer()
        if not now.get("previous"):
            raise ValueError("There is no previous index to return to")
        self._point_to(now["previous"], now["active"])
        self.version = now["previous"]
        return now["previous"], now["active"]

    def discard(self) -> None:
        """Delete this version, unless it is the active one."""
        if self.version and self.version != self.pointer().get("active"):
            self.delete_version()

    @abstractmethod
    def path_of(self, version: str) -> Any:
        """Return where a version lives."""

    @abstractmethod
    def delete_version(self) -> None:
        """Delete everything belonging to this version."""

    @abstractmethod
    def create(self, meta: dict[str, Any]) -> None:
        """Create this version, empty, with its description."""

    @abstractmethod
    def meta(self) -> dict[str, Any]:
        """Return the stored description, including the fingerprint."""

    @abstractmethod
    def state(self) -> dict[str, SourceState]:
        """Return what is indexed for each source."""

    @abstractmethod
    def count(self) -> int:
        """Return the number of passages."""

    @abstractmethod
    def write(self, passages: Sequence[Passage], vectors: np.ndarray, states: dict[str, SourceState],
              remove: Collection[str], meta: dict[str, Any]) -> None:
        """Replace the sources in `states` with these passages, delete `remove`, and save the description.

        A source in `states` without passages keeps its passages and only gets a new stamp.
        """

    @abstractmethod
    def search(self, vector: np.ndarray, limit: int, group: str | None, exclude: Collection[str]) -> list[StoreHit]:
        """Return the nearest passages, best first, skipping excluded sources."""
