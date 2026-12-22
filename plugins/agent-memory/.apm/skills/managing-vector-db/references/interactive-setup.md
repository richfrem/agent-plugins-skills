# Set up vector search

Interview the user in the main conversation. Keep answers already given. Ask one open question at a time.

## Contents

- [1. Pick the project folder](#1-pick-the-project-folder)
- [2. Choose what to search](#2-choose-what-to-search)
- [3. Choose the store and model](#3-choose-the-store-and-model)
- [4. Preview and apply](#4-preview-and-apply)
- [5. Finish](#5-finish)
- [Working with RLM and wiki skills](#working-with-rlm-and-wiki-skills)

## 1. Pick the project folder

Ask only for the main folder. Suggest the folder the user already works in, usually the top of the repository. Everything else has a default inside it:

```text
<project>/
  vector_profiles.json    settings: what each index holds, its model and its store
  vector_manifest.json    which project files to index
  vector_decision.json    why the store and model were chosen
  search-index/           the indexes: <profile>.npz, <profile>.sqlite or a Chroma folder <profile>/
```

Never use an output, cache or temporary folder as the project folder. Set `AGENT_MEMORY_PROJECT_ROOT` to the chosen folder and run `python3 scripts/vector.py status`. If settings exist, use them and stop here unless the user wants a change.

## 2. Choose what to search

- **Project files:** agree which folders and file types to include. Setup creates `vector_manifest.json`; edit it before the first sync.
- **Prepared records:** see [record format](local-indexes.md#record-format).
- **A few short texts:** read them directly. They need no index.

```json
{"include": ["docs/", "README.md"], "exclude": ["node_modules/", "search-index/"], "extensions": [".md", ".py"]}
```

Each exclude is plain text matched anywhere in the relative path. Wildcards do not work. Subfolders are always included.

## 3. Choose the store and model

Use the [decision guide](selection.md) and save the result as `vector_decision.json` in the project folder. Install the matching [dependency list](dependencies.md) only when approved.

## 4. Preview and apply

```bash
python3 scripts/configure.py --profile docs              # preview the settings; add --apply to write
python3 scripts/ingest.py --profile docs                 # preview the files; add --apply to build
```

Records also need `--input FILE`. Existing profiles and index files are never overwritten. Ask before a model download, then add `--download-model`.

## 5. Finish

1. Run `python3 scripts/vector.py status` and expect `ready`.
2. Search for something you know is there.
3. Tell the user the full path of the settings and the index, which `status` prints.
4. Delete any trial copies, backups and reports you made. Ask before deleting anything you did not make.

## Working with RLM and wiki skills

| Choice | Optional skill |
|---|---|
| Vector search alone (default) | None |
| Vector search that also uses file summaries | managing-rlm-cache |
| Vector search for a wiki | managing-obsidian-vaults |

Check these skills by name, and never add or drop one silently. Create file summaries before the first sync. For wiki search, set `AGENT_MEMORY_VECTOR_QUERY` to this skill's `scripts/query.py`, and choose the profile with the wiki skill's `--vdb-profile` option.
