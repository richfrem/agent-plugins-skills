# Search an index

Finds passages by meaning. Works the same for every store.

## Contents

- [Run](#run)
- [Read the result](#read-the-result)
- [Check](#check)

## Run

Run `python3 scripts/vector.py status` first.

```bash
python3 scripts/query.py "how does session memory persist" --profile wiki --limit 5
```

`--group NAME` searches one group of prepared records. `--strict` refuses, with exit code 3, if any source is out of date. `python3 scripts/vector.py query --profile wiki --text "..."` gives JSON.

## Read the result

| First line | Meaning |
|---|---|
| `Status: complete` | Every source was up to date and searched |
| `Status: partial (2 stale, 1 missing)` | Those sources were left out. Sync, then search again |
| `Status: empty` | Nothing matched. With counts, some sources were also left out |

An error is never an empty result. Report the error and follow the [recovery steps](vector-db-search-fallback-tree.md).

Open the `Source:` file or record to confirm a fact before using it. Never read index files directly.

## Check

```bash
python3 scripts/vector_consistency_check.py --profile wiki --only docs/
```

See the [search criteria](vector-db-search-acceptance-criteria.md).
