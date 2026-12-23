# Sync an index

Makes an index match its input. Works the same for every store.

## Contents

- [Run](#run)
- [What happens](#what-happens)
- [Replaced options](#replaced-options)
- [Check](#check)

## Run

Run `python3 scripts/vector.py status` first.

```bash
python3 scripts/ingest.py --profile wiki                          # preview
python3 scripts/ingest.py --profile wiki --apply                  # write
python3 scripts/ingest.py --profile wiki --only docs/ --apply     # one file or folder
python3 scripts/ingest.py --profile wiki --rebuild --apply        # new index, then switch
```

Add `--download-model` only for an approved first download.

## What happens

- New and changed sources are indexed again. Removed and excluded sources are deleted. With `--only`, nothing outside that path is touched.
- Change is detected from content, not only the modified time.
- A source that fails keeps no old text in results, is named in the output and is retried next time. The command then exits with code 1.
- `--rebuild` checks the new index before switching. The previous one is kept. `python3 scripts/vector.py rollback --profile wiki --apply` returns to it.
- Use one writer at a time, unless the profile uses a Chroma server.

## Replaced options

| Old | Use |
|---|---|
| `--full` | `--rebuild` |
| `--since HOURS` | A plain sync. It finds every change |
| `--file PATH`, `--folder PATH` | `--only PATH` |
| `--topic PATH` (consistency check) | `--only PATH` |

## Check

```bash
python3 scripts/audit_vector.py --profile wiki
python3 scripts/query.py "a question the new text answers" --profile wiki
```

Report the profile, the sources added, changed, removed and failed, and one search that worked.

After `--apply`, run `check_vector.py` to confirm that the index is current and still finds the right files.

A sync reloads only new and changed files and records when each was loaded ([audit](vector-db-audit.md)).
