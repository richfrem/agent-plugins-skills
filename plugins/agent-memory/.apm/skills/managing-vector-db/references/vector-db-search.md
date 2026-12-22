# Vector DB Search (`vector-db-search`)

**Chroma workflow only.** Check [backend selection](selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](local-indexes.md).

Semantic concept-based search against ChromaDB using Parent-Child chunk retrieval for Phase 2 of the 3-phase search protocol (RLM -> Vector -> Grep).

## Contents

- [Critical Constraints](#critical-constraints)
- [Quick start](#quick-start)
- [Workflow](#workflow)
- [Verification](#verification)
- [References](#references)

## Critical Constraints

1. **Profile Sovereignty**: Always pass `--profile`; without it the script uses `default_profile`. This ensures queries target the correct collection and embedding space.
2. **API Integrity**: Never read SQLite or Parquet backing files directly. Queries must execute through `scripts/query.py`.
3. **Search Protocol Placement**: Use as Phase 2 when RLM summaries return insufficient detail, before falling back to raw regex grep.

## Quick start

Execute a natural-language semantic query against the default profile:

```bash
python3 scripts/query.py "how does session memory persist" --profile wiki --limit 5
```

## Workflow

1. **Identify Target Profile**: Verify configured profile collections (`init.py` creates only `wiki`) in `.agent/learning/vector_profiles.json`.
2. **Execute Query**: Run `scripts/query.py` with the natural language query, specifying `--profile` and result limit. `--limit` counts matching chunks; chunks from the same parent are shown once, so fewer results can appear.
3. **Ingest Parent Chunks**: Extract returned high-context parent chunks (up to 2,000 chars) for downstream reasoning.
4. **Transparent Reporting**: If no results match, report the exact profile and query string evaluated before falling back to grep.

## Verification

Verify ChromaDB index responsiveness and consistency:

```bash
python3 scripts/vector_consistency_check.py --profile wiki --topic "$AGENT_MEMORY_PROJECT_ROOT/docs"
```

## References

- [acceptance-criteria.md](vector-db-search-acceptance-criteria.md) — Retrieval accuracy criteria and ranking constraints.
- [fallback-tree.md](vector-db-search-fallback-tree.md) — Fallback protocol when vector collections are unavailable or return zero hits.
