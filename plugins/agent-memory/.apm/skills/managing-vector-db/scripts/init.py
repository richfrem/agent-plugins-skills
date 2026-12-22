#!/usr/bin/env python
"""
init.py
=====================================

Purpose:
    Chroma setup only. For NumPy or SQLite profiles use configure_local.py.
    Adds a default Chroma `wiki` profile and manifest, without prompts. Existing
    settings are kept. Installs the locked dependencies only with --install-deps.

Key Input Dependencies:
    - requirements.txt          — Lockfile containing package dependencies for pip installation
    - live filesystem           — Creates target configuration directories and scaffolds profile JSONs

Layer: Codify / Retrieve

Usage:
    python init.py
"""

from constants import COLLECTION
import argparse
import sys
import json
import subprocess
from pathlib import Path
from typing import Dict, Any

# Robustly discover the Project Root
def _find_project_root(start_path: Path) -> Path:
    """Resolve consumer data from the caller workspace or explicit override."""
    from constants import consumer_project_root
    return consumer_project_root()

PROJECT_ROOT = _find_project_root(Path(__file__))


def install_dependencies() -> None:
    """Installs required Python packages from the plugin lockfile."""
    print("[INIT] Installing Vector DB Dependencies from lockfile...")
    req_txt = Path(__file__).resolve().parent.parent / "requirements.txt"

    if not req_txt.is_file():
        print("[ERROR] Lockfile not found in this skill folder.")
        return
        
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(req_txt)])
        print("[OK] Dependencies installed successfully.\n")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Failed to install dependencies: {e}")


def _get_default_profile_settings(existing_profile: dict) -> dict:
    """Return the default configuration dictionary merged with the existing settings."""
    if existing_profile.get("backend", COLLECTION) != COLLECTION:
        raise SystemExit("Use guided setup for a non-Chroma profile")
    profile = dict(existing_profile)
    profile["description"] = profile.get("description", "High-performance semantic index for code and documentation.")
    profile["manifest"] = profile.get("manifest", ".agent/learning/vector_wiki_manifest.json")
    profile["child_collection"] = profile.get("child_collection", "vector_child_v1")
    profile["parent_collection"] = profile.get("parent_collection", "vector_parent_v1")
    profile["chroma_data_path"] = profile.get("chroma_data_path", ".agent/learning/vector_db")
    profile.setdefault("backend", COLLECTION)
    profile.setdefault("chroma_host", "")
    profile.setdefault("chroma_port", 8110)
    profile["batch_size"] = profile.get("batch_size", 1000)
    profile["embedding_model"] = profile.get("embedding_model", "nomic-ai/nomic-embed-text-v1.5")
    profile["parent_chunk_size"] = profile.get("parent_chunk_size", 2000)
    profile["parent_chunk_overlap"] = profile.get("parent_chunk_overlap", 200)
    profile["child_chunk_size"] = profile.get("child_chunk_size", 400)
    profile["child_chunk_overlap"] = profile.get("child_chunk_overlap", 50)
    profile["device"] = profile.get("device", "cpu")
    return profile


def _scaffold_default_manifest(manifest_path: Path) -> None:
    """Scaffold a default empty manifest if it doesn't already exist."""
    if not manifest_path.exists():
        manifest_data = {
            "description": "Project analysis manifest",
            "include": ["./"],
            "exclude": [".git/", ".agent/", "__pycache__/", "node_modules/"],
            "extensions": [".md", ".py", ".js", ".ts", ".xml", ".sql", ".json"]
        }
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=4)
        print(f"[OK] Created initial manifest at {manifest_path}.")


def configure_profile() -> None:
    """
    Scaffolds the configurable Vector DB Profile in .agent/learning/vector_profiles.json.
    """
    learning_dir = PROJECT_ROOT / ".agent" / "learning"
    profiles_path = learning_dir / "vector_profiles.json"
    manifest_path = learning_dir / "vector_wiki_manifest.json"
    
    print("\n[CONFIG] Scaffolding High-Performance Vector DB Profile...")
    learning_dir.mkdir(parents=True, exist_ok=True)
    
    profiles_data: Dict[str, Any] = {"version": 2, "profiles": {}}
    if profiles_path.exists():
        try:
            with open(profiles_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if not isinstance(loaded, dict) or not isinstance(loaded.get("profiles"), dict):
                    raise ValueError("Invalid profile map")
                profiles_data = loaded
        except (OSError, ValueError) as exc:
            raise SystemExit(f"Cannot load existing profiles: {exc}") from exc
            
    KNOWLEDGE_PROFILE = "wiki"
    existing_profile = profiles_data.get("profiles", {}).get(KNOWLEDGE_PROFILE, {})
    
    print("[ARCH] Preserving existing settings. New Chroma profiles run in process.")
    profile = _get_default_profile_settings(existing_profile)

    profiles_data["profiles"][KNOWLEDGE_PROFILE] = profile
    profiles_data.setdefault("default_profile", KNOWLEDGE_PROFILE)
        
    with open(profiles_path, "w", encoding="utf-8") as f:
        json.dump(profiles_data, f, indent=4)
        f.write("\n")
        
    print(f"[OK] Dynamic profile '{KNOWLEDGE_PROFILE}' is ready.")
    _scaffold_default_manifest(manifest_path)


def main() -> None:
    """Main execution sequence."""
    parser = argparse.ArgumentParser(description="Add a default Chroma profile. For NumPy or SQLite use configure_local.py")
    parser.add_argument(
        "--install-deps", action="store_true",
        help="Install Python dependencies from requirements.txt before configuring profile."
    )
    args = parser.parse_args()

    print("--- Initializing Dynamic Vector DB Environment ---")
    if args.install_deps:
        install_dependencies()
    configure_profile()
    print("--- Initialization Complete ---")


if __name__ == "__main__":
    main()
