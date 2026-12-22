#!/usr/bin/env python
"""
cleanup.py
=====================================

Purpose:
    Removes stale chunk entries for files that have been deleted or renamed
    on disk, keeping the ChromaDB vector store in sync with the filesystem.

Key Input Dependencies:
    - vector_profiles.json      — Defines database connection settings and collection names
    - vector_config.py          — Configuration profile loader
    - operations.py             — Wraps ChromaDB collection operations
    - live filesystem           — Used to verify existence of indexed source files

Layer: Curate / Retrieve

Usage:
    python cleanup.py --profile wiki
"""

import sys
import argparse
from pathlib import Path
from typing import Any, List

# Robustly discover the Project Root
def _find_project_root(start_path: Path) -> Path:
    """Resolve consumer data from the caller workspace or explicit override."""
    from constants import consumer_project_root
    return consumer_project_root()

PROJECT_ROOT = _find_project_root(Path(__file__))
SCRIPT_DIR = Path(__file__).resolve().parent

# Ensure local imports work correctly
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

try:
    from vector_config import VectorConfig
    from operations import VectorDBOperations
except ImportError as e:
    print(f"[ERROR] Could not import vector dependencies from {SCRIPT_DIR}: {e}")
    sys.exit(1)


def _scan_collection_sources(collection: Any) -> List[str]:
    """Return every source path recorded in the collection."""
    metadatas = collection.get(include=["metadatas"]).get("metadatas") or []
    return sorted({m["source"] for m in metadatas if m and m.get("source")})


def run_cleanup(cortex: VectorDBOperations, dry_run: bool = True) -> int:
    """Remove the chunks and parent passages of files no longer on disk; return the chunk count."""
    print(f"{'[DRY RUN]' if dry_run else '[CLEANUP]'} Scanning for stale database entries...")
    try:
        collection = cortex.chroma_client.get_collection(name=cortex.child_collection_name)
    except Exception as e:
        raise SystemExit(f"[ERROR] Cannot read collection: {e}") from e

    stale = [s for s in _scan_collection_sources(collection) if not (cortex.project_root / s).exists()]
    if not stale:
        print("   [OK] No stale entries found.")
        return 0

    total = 0
    for source in stale:
        chunks = cortex.source_chunks(source)
        total += len(chunks["ids"])
        print(f"   [{'WOULD REMOVE' if dry_run else 'REMOVE'}] {source} ({len(chunks['ids'])} chunks)")
        if not dry_run:
            cortex.delete_chunks(chunks["ids"], chunks["parents"])
    if dry_run:
        print(f"\n   [DRY RUN] {total} chunks would be removed. Re-run with --apply to delete.")
    else:
        print(f"   [DONE] Removed {total} stale chunks.")
    return total


def main() -> None:
    """Main entry point for the cleanup CLI."""
    parser = argparse.ArgumentParser(
        description="Clean up stale chunks in Vector DB. Dry-run by default — use --apply to delete."
    )
    parser.add_argument("--profile", type=str, help="Vector DB profile to use (e.g., wiki)")
    parser.add_argument(
        "--apply", action="store_true",
        help="Perform actual deletion. Without this flag the command reports stale entries without deleting."
    )
    args = parser.parse_args()
    dry_run = not args.apply
    
    # 1. Configuration Setup (Dynamic from profile)
    vec_config = VectorConfig(profile_name=args.profile, project_root=str(PROJECT_ROOT))
    
    # 2. Operations Setup with dynamic parameters
    cortex = VectorDBOperations(
        str(PROJECT_ROOT),
        child_collection=vec_config.child_collection,
        parent_collection=vec_config.parent_collection,
        chroma_host=vec_config.chroma_host,
        chroma_port=vec_config.chroma_port,
        chroma_data_path=vec_config.chroma_data_path,
        embedding_model=vec_config.embedding_model,
        parent_chunk_size=vec_config.parent_chunk_size,
        parent_chunk_overlap=vec_config.parent_chunk_overlap,
        child_chunk_size=vec_config.child_chunk_size,
        child_chunk_overlap=vec_config.child_chunk_overlap,
        device=vec_config.device
    )
        
    run_cleanup(cortex, dry_run=dry_run)


if __name__ == "__main__":
    main()
