# vector_consistency_check.py functions

**Chroma workflow only.** Start with the [usage guide](README.md). The [script](../../scripts/vector_consistency_check.py) is the source of truth.

| Name | Purpose |
|---|---|
| `extract_fact_atoms(markdown_file)` | Return a `FactAtom` for each paragraph or list item longer than 20 characters. Headings are skipped |
| `run_consistency_check(fact_atom, cortex, max_results=5)` | Search for one fact and return a `StabilizerResult` |
| `StabilizerStatus` | `STABLE`, `DRIFT_DETECTED` or `ERROR` |

`cortex` is a `VectorDBOperations` object built from the profile. The source matches only when the whole path is the same, so a `README.md` in another folder does not count.
