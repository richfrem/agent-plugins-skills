# Vector DB Audit (`vector-db-audit`)

**Chroma workflow only.** Check [backend selection](selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](local-indexes.md).

Systematically audit the Vector Database to identify indexing coverage gaps between the project manifest and document chunks in ChromaDB collections.

## Contents

- [Critical Constraints](#critical-constraints)
- [Capabilities](#capabilities)
- [Quick start](#quick-start)
- [Workflow](#workflow)
- [Verification](#verification)

## Critical Constraints

1. **Read-Only Inspection**: Audit checks evaluate collections and filesystem manifests without writing or deleting index records. It loads the embedding model and creates the database folder if it is missing.
2. **Profile Specification**: Always pass `--profile`; without it the script uses `default_profile`. This ensures the target collection and manifest are matched accurately.
3. **No Direct SQLite Access**: Must execute via `scripts/audit_vector.py`; never query SQLite backing tables directly.

## Capabilities

- **Coverage Analysis**: Calculates the percentage of project documentation vectorized in ChromaDB.
- **Gap Identification**: Detects files included in the manifest but missing from the collection. It does not detect changed files; run ingestion for those.
- **Failure Reporting**: Exits with an error if the profile or collection cannot be read.
- **Batch Exporting**: Generates CSV lists of missing files for targeted ingestion.
- **Dynamic Configuration**: Automatically loads collection settings from selected profile.

## Quick start

Execute a coverage audit against a specific profile:

```bash
python3 scripts/audit_vector.py --profile wiki --report vector_audit.txt --csv missing_vector.csv
```

## Workflow

1. **Select Profile**: Identify target collection profile (e.g. `wiki`; `init.py` creates only this one).
2. **Execute Audit**: Run `audit_vector.py` to compare filesystem manifest against the ChromaDB collection.
3. **Review Gaps**: Inspect `vector_audit.txt` and `missing_vector.csv` for missing documents.
4. **Coordinate Ingestion**: Dispatch missing file paths to `vector-db-ingest` for vectorization.

## Verification

Validate report output generation and vector collection connectivity:

```bash
python3 scripts/audit_vector.py --profile wiki
```
