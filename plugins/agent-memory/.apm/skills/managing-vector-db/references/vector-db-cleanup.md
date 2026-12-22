# Clean up an index

Deletes entries whose input is gone or excluded, and adds nothing. A normal [sync](vector-db-ingest.md) already does this. Works the same for every store.

```bash
python3 scripts/cleanup.py --profile wiki                         # preview
python3 scripts/cleanup.py --profile wiki --only docs/ --apply    # delete within one folder
```

1. Preview, and show the user the sources to be removed.
2. Apply only what they approved.
3. Report the profile and what was removed, then run the [audit](vector-db-audit.md).

Never edit or delete index files by hand.
