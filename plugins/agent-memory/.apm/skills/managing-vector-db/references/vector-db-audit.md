# Vector DB Audit (`vector-db-audit`)

**Works with every backend.** The examples use a Chroma profile of project files. See [how backends differ](architecture.md#how-the-backends-differ) and, for NumPy or SQLite, [local workflows](local-indexes.md).

Systematically audit the Vector Database to identify indexing coverage gaps between a profile's input and its index.

## Contents

- [Critical Constraints](#critical-constraints)
- [Capabilities](#capabilities)
- [Quick start](#quick-start)
- [Workflow](#workflow)
- [Verification](#verification)

## Critical Constraints

1. **Read-Only Inspection**: Audit checks evaluate collections and filesystem manifests without writing or deleting index records. The embedding model is not loaded.
2. **Profile Specification**: Always pass `--profile`; without it the script uses `default_profile`. This ensures the target collection and manifest are matched accurately.
3. **No Direct File Access**: Use `scripts/audit_vector.py`; never read index files directly.

## Capabilities

- **Coverage Analysis**: Calculates the percentage of input that is indexed.
- **Gap Identification**: Detects files included in the manifest but missing from the index.
- **Change Detection**: Counts input edited since it was indexed, and entries whose input is gone.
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
2. **Execute Audit**: Run `audit_vector.py` to compare the input with the index.
3. **Review Gaps**: Inspect `vector_audit.txt` and `missing_vector.csv` for missing documents.
4. **Coordinate Ingestion**: Dispatch missing file paths to `vector-db-ingest` for vectorization.

## Verification

Validate report output generation and vector collection connectivity:

```bash
python3 scripts/audit_vector.py --profile wiki
```
