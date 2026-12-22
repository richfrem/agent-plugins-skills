# Audit an index

Compares an index with its input. Changes nothing and loads no model. Works the same for every store.

```bash
python3 scripts/audit_vector.py --profile wiki
python3 scripts/audit_vector.py --profile wiki --csv "$AGENT_MEMORY_PROJECT_ROOT/temp/missing.csv"
```

It counts sources that are missing, changed or removed since the last sync. `--csv` lists the missing ones and `--report` saves the text. Write these to a temporary folder and delete them afterwards.

| State | Next step |
|---|---|
| `ready` | None |
| `not built` or `out of date` | [Sync](vector-db-ingest.md) |
| `fingerprint mismatch` | The settings or model changed. Sync with `--rebuild` |
| `missing model` | Sync with `--download-model`, if the download is approved |
