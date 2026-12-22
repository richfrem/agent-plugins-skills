# Vector DB Bootstrap Guide

**Chroma workflow only.** Check [backend selection](selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](local-indexes.md).

Step-by-step setup, configuration, and manifest initialization guide for the ChromaDB Vector Database.

## Contents
- [Prerequisites: Dependency Installation](#prerequisites-dependency-installation)
- [Step 0: Setup Mode Selection](#step-0-setup-mode-selection)
- [Step 1: Guided Source Discovery](#step-1-guided-source-discovery)
- [Step 2: Confirm and Write Manifest](#step-2-confirm-and-write-manifest)
- [Step 3: Scaffold Profile](#step-3-scaffold-profile)
- [Step 4: Verification and Next Steps](#step-4-verification-and-next-steps)

---

## Prerequisites: Dependency Installation

Install dependencies from the plugin lockfile using `python -m pip`:
```bash
python -m pip install -r requirements.txt
```

Verify critical packages:
```bash
python -c "import chromadb; print('chromadb: OK')"
python -c "import einops; print('einops: OK')"
python -c "from sentence_transformers import SentenceTransformer; print('sentence-transformers: OK')"
```

---

## Step 0: Setup Mode Selection

Check installed plugins:
```bash
apm list
```

Select a mode:
- **Mode A (Standalone):** Vector DB semantic search over indexed folders.
- **Mode B (Vector DB + RLM):** RLM keyword pre-filter before vector search.
- **Mode C (Vector DB + Wiki):** Semantic search integration with wiki concept graph.
- **Mode D (Super-RAG):** All three layers: RLM keyword -> Vector semantic -> Wiki graph.

---

## Step 1: Guided Source Discovery

Scan the project root for candidate directories:
```bash
find . -maxdepth 1 -type d | grep -v '^\.$' | grep -v -E '\.(git|venv|vscode|windsurf|claude|agents|agent|knowledge_vector_data|wiki|vector_data)$' | sort
```

Present candidate directories to the user to choose indexing targets (e.g. `plugins/`, `docs/`).

---

## Step 2: Confirm and Write Manifest

Format the manifest schema and display before writing:
```json
{
  "description": "Globs tracking project documentation and knowledge records.",
  "include": [
    "docs/",
    "plugins/"
  ],
  "exclude": [
    ".git/",
    "node_modules/",
    ".venv/",
    "__pycache__/",
    "requirements.in",
    "requirements.txt"
  ]
}
```

Each exclude is plain text matched anywhere in the relative path. Wildcards are not supported, and subfolders are always included.

Write to `.agent/learning/vector_wiki_manifest.json`.

---

## Step 3: Scaffold Profile

For a new wiki profile only, run the initialization script to scaffold `.agent/learning/vector_profiles.json`:
```bash
python ./scripts/init.py
```

Verify the wiki profile points at the selected manifest. A fresh setup includes at least these fields, plus the default collection, model and chunk settings. Preserve the existing default when adding a profile.
```json
{
  "version": 2,
  "profiles": {
    "wiki": {
      "backend": "chroma",
      "manifest": ".agent/learning/vector_wiki_manifest.json"
    }
  },
  "default_profile": "wiki"
}
```

---

## Step 4: Verification and Next Steps

Confirm files generated:
1. `.agent/learning/vector_wiki_manifest.json`
2. `.agent/learning/vector_profiles.json`

Next actions:
- Preview matched files. Use [ingestion](vector-db-ingest.md) with the approved scope. A rebuild keeps the existing index until the new one is checked.
- Search content: `vector-db-search` (`python ./scripts/query.py "query" --profile wiki`)
- Audit coverage: `vector-db-audit`
