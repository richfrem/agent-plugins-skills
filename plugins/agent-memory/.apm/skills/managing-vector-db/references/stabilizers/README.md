# Vector consistency check

**Works with every backend.** See [the rules for every index](../architecture.md#rules-for-every-index).

This check tests whether search still leads back to the right file. It searches for text you already have and looks for its source in the first three results. It uses the indexed input itself.

## Run

```bash
python3 scripts/vector_consistency_check.py --profile wiki --only docs/    # one folder
python3 scripts/vector_consistency_check.py --profile handbook              # everything
```

`--only` limits the check to a file or folder in the project. Each check runs one search, so start small. Nothing in the index is changed.

## Results

| Printed | Meaning | Next step |
|---|---|---|
| `[OK]` | The source is in the first three results | None |
| `[DRIFT]` | Other files ranked higher, or the source is not indexed | [Ingest](../vector-db-ingest.md) the source, then check for duplicates |
| `[ERROR]` | The search failed or returned nothing | Check the profile and [recovery steps](../vector-db-search-fallback-tree.md) |

The last line gives the share of stable checks and the number of errors. The command exits with code 1 if any check could not run. Drift does not change the exit code.

Drift is a prompt to look, not proof of a wrong answer. Short or common sentences can match several files.
