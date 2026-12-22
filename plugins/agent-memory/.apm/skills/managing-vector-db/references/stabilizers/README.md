# Vector consistency check

**Chroma workflow only.** Check [backend selection](../selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](../local-indexes.md).

This check tests whether search still leads back to the right file. It splits Markdown notes into facts, searches for each one, and looks for the note it came from in the first three results.

## Run

```bash
python3 scripts/vector_consistency_check.py --profile wiki --topic docs/
```

`--topic` is a folder, either absolute or relative to the consumer project. Each fact runs one search, so start with a small folder. Nothing in the index is changed.

## Results

| Printed | Meaning | Next step |
|---|---|---|
| `[OK]` | The note is in the first three results | None |
| `[DRIFT]` | Other files ranked higher, or the note is not indexed | [Ingest](../vector-db-ingest.md) the note, then check for duplicates |
| `[ERROR]` | The search failed or returned nothing | Check the profile and [recovery steps](../vector-db-search-fallback-tree.md) |

The last line gives the share of stable facts and the number of errors. The command exits with code 1 if any check could not run. Drift does not change the exit code.

Drift is a prompt to look, not proof of a wrong answer. Short or common sentences can match several files. See the [functions](vector_consistency_check.md) to call the check from Python.
