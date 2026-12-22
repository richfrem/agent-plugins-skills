# How the scripts fit together

## Contents

- [Layers](#layers)
- [Choosing the backend](#choosing-the-backend)
- [How the backends differ](#how-the-backends-differ)
- [Adding a backend](#adding-a-backend)

## Layers

```text
Commands     ingest.py  query.py  audit_vector.py  cleanup.py  vector_consistency_check.py  vector.py
                 |  call the interface only; no backend names
Interface    backend.py         VectorBackend: ingest, query, audit, cleanup, probes
                 |  open_backend(profile) picks the class
Backends     local_store.py     LocalBackend: NumPy archive or SQLite rows
             chroma_backend.py  ChromaBackend: project files -> chroma_store.py
Shared       vector_config.py   load a profile      constants.py      names and defaults
             project_files.py   find and read files ingest_code_shim.py  outline source code
Setup        select_vector.py   recommend a backend configure_local.py  add a NumPy or SQLite profile
             init.py            add a default Chroma profile
```

Every backend returns the same result keys. `vector.py` prints them as JSON; the other commands print text or JSON for people. A backend's packages load only when a profile selects it.

## Choosing the backend

The `backend` setting in the consumer's `.agent/learning/vector_profiles.json` decides. Commands take `--profile NAME`, or use `default_profile`. There is no backend flag, because an index only works with the settings that built it.

| `backend` | Class | Other required settings |
|---|---|---|
| `numpy-npz` | `LocalBackend` with `Snapshot` | `provider`, `records`, `index` (`.npz`), `embedding_model`, `revision` |
| `sqlite` | `LocalBackend` with `SQLiteStore` | The same, with a `.sqlite` index |
| `chroma`, or not set | `ChromaBackend` | `manifest`; the rest have defaults in `ChromaSettings` |

`embedding_model` is set separately from the backend. NumPy and SQLite accept the three models in [selection](selection.md). Chroma accepts a sentence-transformers model name. After changing the model, rebuild the index.

| Environment variable | Purpose |
|---|---|
| `AGENT_MEMORY_PROJECT_ROOT` | Consumer project that holds the profiles |
| `FASTEMBED_CACHE_PATH` | Model folder for NumPy and SQLite; default `~/.cache/fastembed` |

## How the backends differ

| | NumPy | SQLite | Chroma |
|---|---|---|---|
| Input | Prepared JSONL records | Prepared JSONL records | Project files from a manifest, split automatically |
| Source shown | Record ID | Record ID | File path |
| Detects a change by | Hash of text, group, model and revision | Same | File modified time |
| Write | Replaces the whole archive | Changes rows in one transaction | Adds new passages, then deletes old ones |
| Search | Exact, matrix in memory | Exact, one row at a time | Approximate |
| Score | Cosine, higher is better | Cosine, higher is better | Distance, lower is better |
| Ingest removes missing input | Yes | Yes | No, use cleanup |
| `ingest.py` without `--apply` | Preview | Preview | Writes; use `--preview` to check first |
| Only here | `--group`, `--download-model` | Same | `--full`, `--since`, `--file`, `--folder`, `--topic` |

`vector.py` always previews unless `--apply` is given. A backend refuses options it does not support. Each hit has a `metric`, so never compare scores from different backends.

## Adding a backend

1. Write a class that implements `VectorBackend`.
2. Register it in `BACKENDS` in `backend.py`, with its name in `constants.py`.
3. Add it to `tests/test_backend_contract.py`, which runs one scenario through every command.
