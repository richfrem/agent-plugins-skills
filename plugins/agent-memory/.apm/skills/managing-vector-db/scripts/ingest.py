#!/usr/bin/env python
"""
ingest.py
=====================================

Purpose:
    Command-line interface for the Vector DB ingestion pipeline.
    Parses the project manifest and feeds documentation/code into the Vector backend
    using high-speed batching configured via vector_profiles.json.

Key Input Dependencies:
    - vector_profiles.json      — Customizes the vector store collection names and parameters
    - vector_config.py          — Loads profile configurations
    - operations.py             — Ingestion helper wrapping LangChain/ChromaDB indexing
    - ingest_code_shim.py       — Converts programming source files into formatted markdown (optional)
    - rlm_profiles.json / RLM cache — Consumer-owned file summaries added to each passage (optional)

Layer: Curate / Retrieve

Usage:
    python ingest.py --profile wiki
"""

import sys
import argparse
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Tuple
from langchain_core.documents import Document

def _find_project_root(start_path: Path) -> Path:
    """Resolve consumer data from the caller workspace or explicit override."""
    from constants import consumer_project_root
    return consumer_project_root()

PROJECT_ROOT = _find_project_root(Path(__file__))
SCRIPT_DIR = Path(__file__).resolve().parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from vector_config import VectorConfig
from operations import VectorDBOperations

# Optional RLM context is consumer-owned data, not a skill implementation import.
import json

# Code shim for advanced parsing
try:
    import ingest_code_shim as code_shim
    HAS_CODE_SHIM = True
except ImportError:
    HAS_CODE_SHIM = False


def _load_rlm_cache(profile_name: str) -> Tuple[Dict, bool]:
    """Read optional paired summaries from the consumer's configured cache."""
    profiles_path = PROJECT_ROOT / ".agent" / "learning" / "rlm_profiles.json"
    try:
        profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
        profile = profiles.get("profiles", {}).get(profile_name, {})
        if not profile.get("cache"):
            return {}, False
        cache_path = (PROJECT_ROOT / profile["cache"]).resolve()
        entries = {}
        if cache_path.is_file():
            legacy = json.loads(cache_path.read_text(encoding="utf-8"))
            entries.update({k if k.endswith(".md") else k + ".md": v for k, v in legacy.items()})
        cache_dir = cache_path.with_suffix("")
        if cache_dir.is_dir():
            for note in cache_dir.rglob("*.md"):
                body = note.read_text(encoding="utf-8")
                if not body.startswith("---\n") or "\n---" not in body:
                    continue
                header, summary = body.split("\n---", 1)
                metadata = dict(line.split(":", 1) for line in header.splitlines()[1:] if ":" in line)
                entry = {k.strip(): v.strip().strip('"').strip("'") for k, v in metadata.items()}
                entry["summary"] = summary.strip().removeprefix("# Summary").strip()
                entries[note.relative_to(cache_dir).as_posix()] = entry
        return entries, True
    except (OSError, ValueError, TypeError, KeyError):
        return {}, False


def ingest_batch(cortex: VectorDBOperations, docs: List[Document], current: int, total: int) -> int:
    """Ingests a single batch of documents and prints progress."""
    res = cortex.ingest_documents(docs)
    chunks = res.get("chunks", 0)
    print(f"   ... Progress: {current}/{total} (Chunks Created: {chunks})")
    return chunks


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for document ingestion."""
    parser = argparse.ArgumentParser(description="Ingest documentation into Vector DB")
    parser.add_argument("--profile", type=str, help="Vector DB profile to use (e.g., wiki)")
    parser.add_argument("--full", action="store_true", help="Force full re-indexing (wipes database)")
    parser.add_argument("--since", type=int, help="Only ingest files modified in last N hours")
    parser.add_argument("--file", type=str, help="Ingest a specific file relative to root")
    parser.add_argument("--folder", type=str, help="Ingest a specific folder relative to root")
    return parser.parse_args()


def _resolve_targets(args: argparse.Namespace, manifest: Any, cortex: VectorDBOperations) -> List[str]:
    """Determine the list of target file paths to process based on filters."""
    if args.full:
        print("[PURGE] Wipe and Re-index requested.")
        cortex.purge()
        return manifest.get_files()
    if args.file:
        return [args.file]
    if args.folder:
        return manifest.get_files_in_folder(args.folder)
    if args.since:
        cutoff = datetime.now() - timedelta(hours=args.since)
        return manifest.get_files_modified_since(cutoff)
    print("[SYNC] Smart Sync: Checking all files for changes...")
    return manifest.get_files()


def _process_single_file(rel_path: str, full_path: Path, has_rlm: bool, rlm_cache: dict) -> Document:
    """Read a single file content, applying code shims and RLM metadata integration."""
    if HAS_CODE_SHIM and full_path.suffix.lower() in ['.py', '.js', '.ts', '.tsx', '.xml', '.sql']:
        try:
            content = code_shim.convert_code_file(full_path)
        except (ValueError, SyntaxError) as e:
            print(f"[WARN] Indexing {rel_path} as plain text: {e}")
            content = ""
        content = content or full_path.read_text(encoding='utf-8', errors='replace')
    else:
        content = full_path.read_text(encoding='utf-8', errors='replace')
    
    metadata = {
        "source": rel_path.replace("\\", "/"),
        "type": full_path.suffix.lstrip('.'),
        "last_modified": os.path.getmtime(full_path),
        "has_rlm_context": False
    }
    
    if has_rlm:
        rlm_entry = rlm_cache.get(rel_path.replace("\\", "/"))
        if rlm_entry and "summary" in rlm_entry:
            content = f"--- RLM SUPER-RAG CONTEXT ---\n{rlm_entry['summary']}\n---------------------------\n\n{content}"
            metadata["has_rlm_context"] = True
            
    return Document(page_content=content, metadata=metadata)


# A batch is all or nothing, so a failure never leaves a file half indexed or indexed twice.
def _flush(docs: List[Document], old: Dict[str, dict], cortex: VectorDBOperations, stats: dict, progress: tuple) -> None:
    """Write one batch, then remove the chunks it replaces; undo the batch if writing fails."""
    if not docs:
        return
    try:
        chunks = ingest_batch(cortex, docs, *progress)
    except Exception as e:
        print(f"[ERROR] Batch of {len(docs)} files failed: {e}")
        stats["failed"] += len(docs)
        for source, before in old.items():
            now = cortex.source_chunks(source)
            cortex.delete_chunks(
                sorted(set(now["ids"]) - set(before["ids"])), sorted(set(now["parents"]) - set(before["parents"])))
        return
    for before in old.values():
        cortex.delete_chunks(before["ids"], before["parents"])
    stats["chunks"] += chunks
    stats["success"] += len(docs)


def _run_ingest_loop(
    target_files: List[str],
    args: argparse.Namespace,
    cortex: VectorDBOperations,
    vec_config: VectorConfig,
    has_rlm: bool,
    rlm_cache: dict
) -> dict:
    """Index new files, replace changed ones and skip files whose modified time is unchanged."""
    stats = {"success": 0, "failed": 0, "skipped": 0, "chunks": 0}
    docs_batch: List[Document] = []
    old: Dict[str, dict] = {}
    total = len(target_files)

    for i, rel_path in enumerate(target_files, 1):
        full_path = PROJECT_ROOT / rel_path
        if not full_path.exists():
            print(f"[WARN] File not found: {rel_path}")
            stats["skipped"] += 1
            continue
        before = cortex.source_chunks(rel_path)
        if before["ids"] and before["last_modified"] == os.path.getmtime(full_path):
            stats["skipped"] += 1
            continue
        try:
            doc = _process_single_file(rel_path, full_path, has_rlm, rlm_cache)
        except Exception as e:
            print(f"[ERROR] Ingesting {rel_path}: {e}")
            stats["failed"] += 1
            continue
        docs_batch.append(doc)
        old[doc.metadata["source"]] = before
        if len(docs_batch) >= vec_config.batch_size:
            _flush(docs_batch, old, cortex, stats, (i, total))
            docs_batch, old = [], {}
    _flush(docs_batch, old, cortex, stats, (total, total))
    return stats


def main() -> int:
    """Run the ingestion CLI; return 1 if any file failed."""
    args = _parse_args()
    import time
    start_time = time.perf_counter()
    print(f"\n[RUN] Starting Environment Setup at {datetime.now().strftime('%H:%M:%S')}")

    # 1. Configuration Setup
    vec_config = VectorConfig(profile_name=args.profile, project_root=str(PROJECT_ROOT))
    manifest = vec_config.load_manifest()
    rlm_cache, has_rlm = _load_rlm_cache(vec_config.profile_name)

    # 2. Operations Setup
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
    
    target_files = _resolve_targets(args, manifest, cortex)
    if not target_files:
        print("[OK] No files found to ingest.")
        return 0

    print(f"[RUN] Starting Batch Processing (Total Target: {len(target_files)}, Batch Size: {vec_config.batch_size})...")
    stats = _run_ingest_loop(target_files, args, cortex, vec_config, has_rlm, rlm_cache)

    duration = time.perf_counter() - start_time
    print(f"\n[DONE] Ingestion Finished at {datetime.now().strftime('%H:%M:%S')}\n[DONE] Total Duration: {duration:.2f} seconds")
    print(f"[DONE] Success: {stats['success']}, Skipped: {stats['skipped']}, "
          f"Failed: {stats['failed']}, Chunks: {stats['chunks']}")
    return int(stats["failed"] > 0)


if __name__ == "__main__":
    sys.exit(main())
