"""Purpose: The registry of input kinds, embedding libraries and stores, and the factory that joins them.

Commands call open_backend and never name a part. To add one, implement its interface and register it here.
A part's packages are imported only when a profile selects it.

Key Input Dependencies: vector_config (profiles), constants (names).

Script/Function Index:
    build           make one part from its settings
    open_backend    return the index a profile describes
"""
import importlib
from pathlib import Path
from typing import Any

from constants import COLLECTION, FASTEMBED, FILES, RECORDS, RELATIONAL, SENTENCE_TRANSFORMERS, SNAPSHOT
from vector_config import Profile, load_profile

# Name in a profile -> module and class.
PREPARERS = {FILES: ("preparers", "FilePreparer"), RECORDS: ("preparers", "RecordPreparer")}
EMBEDDERS = {
    FASTEMBED: ("embedders", "FastEmbedder"), SENTENCE_TRANSFORMERS: ("embedders", "SentenceTransformerEmbedder")}
STORES = {
    SNAPSHOT: ("store_exact", "NpzStore"), RELATIONAL: ("store_exact", "SQLiteStore"),
    COLLECTION: ("store_chroma", "ChromaStore")}


def build(registry: dict[str, tuple[str, str]], name: str, what: str, *args: Any) -> Any:
    """Import a registered class and create it."""
    if name not in registry:
        raise ValueError(f"Unsupported {what}: {name}. Choose one of {', '.join(sorted(registry))}")
    module, cls = registry[name]
    return getattr(importlib.import_module(module), cls)(*args)


def check_ownership(profile: Profile) -> None:
    """Refuse an index location that another profile uses, or that is also the input."""
    settings, root = profile.settings, profile.root

    def place(store: dict[str, Any]) -> tuple[Path, str | None]:
        """Return where a store lives."""
        return (root / store["path"]).resolve(), store.get("collection")

    if any(place(settings["store"]) == place(other["store"]) for other in profile.siblings.values()):
        raise ValueError("The index location is shared by several profiles")
    source = settings["source"]
    if place(settings["store"])[0] == (root / (source.get("path") or source.get("manifest"))).resolve():
        raise ValueError("Choose different paths for the input and the index")
    if source["kind"] == FILES and not settings["store"].get("store_text", True):
        raise ValueError("store_text can be false only for prepared records, whose text can be found by ID")


def open_backend(name: str | None = None, root: Path | None = None) -> Any:
    """Return the VectorIndex for a named profile, or for the default profile."""
    from index import VectorIndex

    profile = load_profile(name, root)
    source, embedder, store = (profile.settings[part] for part in ("source", "embedder", "store"))
    parts = [(PREPARERS, source["kind"], "input kind", source, profile.root, profile.name),
             (EMBEDDERS, embedder["provider"], "embedding library", embedder),
             (STORES, store["kind"], "store", store, profile.root)]
    for registry, kind, what, *_ in parts:
        if kind not in registry:
            build(registry, kind, what)
    check_ownership(profile)
    return VectorIndex(profile, *(build(*part) for part in parts))
