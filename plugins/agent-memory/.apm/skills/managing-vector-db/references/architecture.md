# How the scripts fit together

## Contents

- [Where files go](#where-files-go)
- [Layers](#layers)
- [Settings](#settings)
- [Rules for every index](#rules-for-every-index)
- [Adding a store, model library or input](#adding-a-store-model-library-or-input)

## Where files go

Choose one project folder. Every other path has a default inside it.

```text
<project>/
  vector_profiles.json    settings: what each index holds, its model and its store
  vector_manifest.json    which project files to index
  vector_decision.json    why the store and model were chosen
  search-index/           the indexes: <profile>.npz, <profile>.sqlite or a Chroma folder <profile>/
```

Commit the three JSON files. `search-index/` ignores itself in Git. An index holds the text of its source, so it has the same classification and access limits. Never commit or publish it. An existing `.agent/learning/vector_profiles.json` still works, but a project may have only one settings file.

The project folder is `AGENT_MEMORY_PROJECT_ROOT`, or the nearest parent folder that holds `vector_profiles.json`, `.git`, `.agent` or `apm.yml`.

Each build has a dated file name, and `<index>.active` names the current one. This keeps a failed rebuild from destroying a working index.

## Layers

```text
Commands    vector.py  ingest.py  query.py  audit_vector.py  check_vector.py  cleanup.py  vector_consistency_check.py
Setup       select_vector.py  configure.py  migrate_profiles.py
Rules       index.py       VectorIndex: status, sync, search, audit, rebuild, rollback
              |-- preparers.py   input:  project files, or prepared JSONL records
              |-- embedders.py   model:  fastembed, or sentence-transformers
              `-- stores.py      store:  store_exact.py (NumPy, SQLite), store_chroma.py
Shared      backend.py (joins the parts)  vector_config.py  vector_types.py  constants.py  console.py  project_files.py
```

Any input works with any model library and any store. The commands never name a store.

## Settings

```json
{
  "version": 3,
  "default_profile": "docs",
  "profiles": {
    "docs": {
      "decision": "vector_decision.json",
      "source": {"kind": "files", "manifest": "vector_manifest.json"},
      "embedder": {"provider": "fastembed", "model": "BAAI/bge-small-en-v1.5", "revision": "<commit>"},
      "store": {"kind": "numpy-npz", "path": "search-index/docs.npz"}
    }
  }
}
```

| Part | Setting | Values |
|---|---|---|
| `source` | `kind` | `files` with `manifest`, or `records` with `path` |
| | `parent_size`, `parent_overlap`, `child_size`, `child_overlap` | Optional passage sizes in characters, for files |
| `embedder` | `provider` | `fastembed` or `sentence-transformers` |
| | `model`, `revision` | Model name and exact commit. `configure.py` fills in both |
| `store` | `kind` | `numpy-npz`, `sqlite` or `chroma` |
| | `path` | Index file, or folder for Chroma |
| | `collection`, `host`, `port` | Chroma only. Leave `host` out to run in process |
| | `store_text` | `false` keeps passage text out of the index. Records only |

Environment variables never change what an index is: `AGENT_MEMORY_PROJECT_ROOT` (project folder), `FASTEMBED_CACHE_PATH` and `HF_HOME` (model folders), `VECTOR_DEVICE` (processor).

Files written by older versions are converted when read. Run `migrate_profiles.py --apply` to rewrite them. Their indexes must be built again.

## Rules for every index

- Writes only preview unless `--apply` is given.
- A sync makes the index match its input, including removals. `--only PATH` limits everything to that path.
- A search leaves out sources that changed, disappeared or were excluded since the last sync, and reports them. `query.py --strict` refuses instead, with exit code 3.
- The index records what built it. If the model or settings change, searches return nothing until `--rebuild`. Vectors from two models are never mixed.
- A rebuild makes and checks a new index before switching. `vector.py rollback` returns to the previous one.
- `similarity` is cosine and higher is better, whatever the store.

## Adding a store, model library or input

1. Write a class that implements `VectorStore`, `Embedder` or `Preparer`.
2. Register it in `backend.py`.
3. Add it to `tests/test_backend_contract.py`, which runs one scenario for every combination.
