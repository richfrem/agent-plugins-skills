# Vector DB Initialization (`vector-db-init`)

**Chroma workflow only.** Check [backend selection](selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](local-indexes.md).

Prepares the local environment and manifests for ChromaDB vector embeddings and semantic search.

## Contents

- [Critical Constraints](#critical-constraints)
- [Quick start](#quick-start)
- [Operational Parameters](#operational-parameters)
- [Workflow](#workflow)
- [Verification](#verification)
- [References](#references)

## Critical Constraints

1. **In-Process Default**: Operates directly on disk via `chroma_data_path`; no daemon required unless multi-process concurrency is needed.
2. **Dependency Install**: Requires `chromadb` and `sentence-transformers` available in the python environment.
3. **Manifest Sovereignty**: Configuration persists in `.agent/learning/vector_profiles.json`.

## Quick start

Execute automatic profile scaffolding for local vector storage:

```bash
python3 scripts/init.py
```

## Operational Parameters

Settings configured in `.agent/learning/vector_profiles.json`:
- `chroma_host`: Empty string for in-process direct disk mode; 127.0.0.1 for server mode with a separate chroma_port.
- `batch_size`: Files written per batch. `init.py` sets 1,000; a profile without the setting uses 100.
- `chroma_data_path`: Database folder. `init.py` sets `.agent/learning/vector_db`; a profile without the setting uses `.vector_data`.
- `embedding_model`: `nomic-ai/nomic-embed-text-v1.5`.
- `parent_chunk_size`: 2,000 chars; `child_chunk_size`: 400 chars.

## Workflow

1. **Dependency Verification**: Ensure dependencies are installed in virtualenv.
2. **Target Discovery**: Identify project directories to index (e.g. `docs/`, `plugins/`).
3. **Manifest**: Write `.agent/learning/vector_wiki_manifest.json`. If it is missing, `init.py` creates one that covers the whole project.
4. **Scaffold Profile**: Run `python3 scripts/init.py` to add the `wiki` profile. Add `--install-deps` only when installation is approved.
5. **Next Steps**: Guide user to run `vector-db-ingest` to index content.

## Verification

Confirm configuration file generation and validity:

```bash
test -f "$AGENT_MEMORY_PROJECT_ROOT"/.agent/learning/vector_profiles.json && echo "Profile configured"
```

## References

- [acceptance-criteria.md](vector-db-init-acceptance-criteria.md) — Acceptance criteria for vector database bootstrapping.
- [vector-db-bootstrap-guide.md](vector-db-bootstrap-guide.md) — Step-by-step initialization manual.
