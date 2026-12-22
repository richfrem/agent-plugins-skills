# Vector runtime dependencies

## Contents

- [Ownership](#ownership)
- [Install and regenerate](#install-and-regenerate)
- [SQLite runtime](#sqlite-runtime)
- [Validation limits](#validation-limits)

## Ownership

Use Python 3.13. Choosing and configuring a store need only the standard library. This skill owns its requirement lists, and no other skill imports them. APM copies the skill but does not install Python packages.

| Purpose | Package |
|---|---|
| Vectors and NumPy store | numpy |
| Splitting project files | langchain-text-splitters |
| Default model library | fastembed |
| Optional model library, adds PyTorch | sentence-transformers |
| Chroma store | chromadb |
| SQLite store | Python's own sqlite3 |

## Install and regenerate

Use the selected consumer Python environment. From this skill folder, install only
the reviewed lockfile within the authorized setup scope:

```bash
python -m pip install -r requirements.txt
```

Three lists share the same pinned versions, so any store can run with any embedding library:

| Install list | Stores | Embedding libraries |
|---|---|---|
| `requirements-local.txt` | NumPy, SQLite | FastEmbed |
| `requirements-chroma.txt` | All | FastEmbed |
| `requirements.txt` | All | FastEmbed and sentence-transformers (adds PyTorch) |

Edit the `.in` files only. Compile the full list first and the others against it, so versions cannot drift apart:

```bash
O="--python-version 3.13 --universal --no-emit-package pip --no-emit-package setuptools"
uv pip compile requirements.in -o requirements.txt $O
uv pip compile requirements-chroma.in -c requirements.txt -o requirements-chroma.txt $O
uv pip compile requirements-local.in -c requirements.txt -o requirements-local.txt $O
```

## SQLite runtime

This section matters only for Chroma, which checks the SQLite version supplied with Python.
Do not add a nonexistent pip sqlite3 dependency or silently swap modules. Inspect
the interpreter and Chroma import before configuring a database:

```bash
python -c "import sqlite3; import chromadb; print('SQLite:', sqlite3.sqlite_version); print('Chroma:', chromadb.__version__)"
```

If the installed Chroma rejects the interpreter's SQLite version, choose a compatible
Python build/environment and recheck it before ingestion. Server mode still binds
only to localhost; collection access uses the supported API, not raw SQLite edits.

## Validation limits

Compare installed package versions with this skill's lockfile before claiming the
locked environment is tested. A working workstation import proves availability in
that environment; it does not prove a fresh lockfile installation. Initial embedding
model downloads and actual ingestion are separate from configuration checks.

## Tests

Run `python -m unittest discover -s tests -v`. In the environment built from `requirements.txt`, no test may be skipped.
