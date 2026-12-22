"""Purpose: Load a named profile from the consumer project, whichever backend it uses.

Settings that belong to one backend are read by that backend, not here.

Key Input Dependencies: the consumer's .agent/learning/vector_profiles.json, constants.

Script/Function Index:
    Profile          one profile with its project root and sibling profiles
    load_profile     read and check a profile by name, or the default one
"""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from constants import COLLECTION, PROFILE_PATH, consumer_project_root


@dataclass(frozen=True)
class Profile:
    """A profile and where it came from."""

    name: str
    settings: dict[str, Any]
    root: Path
    siblings: dict[str, dict[str, Any]]

    @property
    def backend(self) -> str:
        """Return the backend name. Profiles written before the setting existed use a collection store."""
        return self.settings.get("backend", COLLECTION)


def load_profile(name: str | None = None, root: Path | None = None) -> Profile:
    """Return the named profile, or `default_profile` when no name is given."""
    root = root or consumer_project_root()
    path = root / PROFILE_PATH
    if not path.is_file():
        raise ValueError(f"Vector profiles not found at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    profiles = data.get("profiles") or {}
    chosen = name or data.get("default_profile")
    if chosen not in profiles:
        raise ValueError(f"Profile '{chosen}' not found. Available: {sorted(profiles) or 'none'}")
    return Profile(chosen, profiles[chosen], root, {k: v for k, v in profiles.items() if k != chosen})
