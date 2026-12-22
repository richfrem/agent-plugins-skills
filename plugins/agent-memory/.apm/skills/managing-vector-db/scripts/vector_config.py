"""Purpose: Load a named profile from the consumer project, and convert older profiles.

The profiles file is the only record of what an index should be. Nothing here reads a choice from the environment.

Key Input Dependencies: the consumer's .agent/learning/vector_profiles.json, constants.

Script/Function Index:
    Profile          one profile with its project root and siblings
    convert          turn a version 2 profile into version 3
    read_profiles    read the file, converting older profiles in memory
    load_profile     return a profile by name, or the default one
"""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from constants import (
    COLLECTION, FASTEMBED, FILES, LONG, MODEL_OPTIONS, PROFILE_SCHEMA, RECORDS, SENTENCE_TRANSFORMERS,
    PROFILE_PATH, consumer_project_root, profiles_path,
)

PARTS = ("source", "embedder", "store")
# Version 2 name -> version 3 part and name.
RENAMED = {
    "manifest": ("source", "manifest"), "records": ("source", "path"),
    "parent_chunk_size": ("source", "parent_size"), "parent_chunk_overlap": ("source", "parent_overlap"),
    "child_chunk_size": ("source", "child_size"), "child_chunk_overlap": ("source", "child_overlap"),
    "embedding_model": ("embedder", "model"), "device": ("embedder", "device"),
    "index": ("store", "path"), "chroma_data_path": ("store", "path"), "child_collection": ("store", "collection"),
    "chroma_host": ("store", "host"), "chroma_port": ("store", "port"),
}
# These no longer have a meaning: every index is rebuilt, and passages live in the store.
DROPPED = ("backend", "provider", "revision", "parent_collection", "batch_size")


@dataclass(frozen=True)
class Profile:
    """A profile and where it came from."""

    name: str
    settings: dict[str, Any]
    root: Path
    siblings: dict[str, dict[str, Any]]


def convert(old: dict[str, Any]) -> dict[str, Any]:
    """Return a version 3 profile. Unknown settings are kept as they are."""
    if all(part in old for part in PARTS):
        return old
    if any(part in old for part in PARTS):
        raise ValueError(f"A profile needs all of: {', '.join(PARTS)}")
    backend = old.get("backend", COLLECTION)
    chroma = backend == COLLECTION
    new: dict[str, Any] = {
        "source": {"kind": FILES if chroma else RECORDS},
        "embedder": {"provider": SENTENCE_TRANSFORMERS if chroma else old.get("provider", FASTEMBED)},
        "store": {"kind": backend}}
    for name, value in old.items():
        if name in RENAMED:
            part, key = RENAMED[name]
            if value not in (None, ""):
                new[part][key] = value
        elif name not in DROPPED:
            new[name] = value
    if chroma:
        new["embedder"].setdefault("model", MODEL_OPTIONS[LONG][0])
        new["store"].setdefault("path", ".vector_data")
        new["store"].setdefault("collection", "vector_child_v1")
    return new


def read_profiles(root: Path) -> dict[str, Any]:
    """Return the profiles file with every profile in version 3 form."""
    path = profiles_path(root)
    if not path.is_file():
        raise ValueError(f"Vector profiles not found at {path} or {root / PROFILE_PATH}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if int(data.get("version", 0)) > PROFILE_SCHEMA:
        raise ValueError(f"{path} was written by a newer version of this skill")
    return {**data, "profiles": {name: convert(item) for name, item in (data.get("profiles") or {}).items()}}


def load_profile(name: str | None = None, root: Path | None = None) -> Profile:
    """Return the named profile, or `default_profile` when no name is given."""
    root = root or consumer_project_root()
    data = read_profiles(root)
    profiles = data["profiles"]
    chosen = name or data.get("default_profile")
    if chosen not in profiles:
        raise ValueError(f"Profile '{chosen}' not found. Available: {sorted(profiles) or 'none'}")
    return Profile(chosen, profiles[chosen], root, {k: v for k, v in profiles.items() if k != chosen})
