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
  vector_questions.json   questions with a known answer, to check the search
  search-index/           the indexes: <profile>.npz, <profile>.sqlite or a Chroma folder <profile>/
```

Never use an output, cache or temporary folder as the project folder. Set `AGENT_MEMORY_PROJECT_ROOT` to the chosen folder and run `python3 scripts/vector.py status`. If settings exist, use them and stop here unless the user wants a change.

## 2. Choose what to search

- **Project files:** choose them together, as described below.
- **Prepared records:** see [record format](local-indexes.md#record-format).
- **A few short texts:** read them directly. They need no index.

### Choose the project files

Always ask: **"Which folders and files should be searchable, and what should be left out?"** Do not build an index until the user has agreed to the list. It is saved as `vector_manifest.json` in the main folder picked in step 1, beside the settings. Never put it in `search-index/`, which Git ignores and which can be deleted. The [template](examples/vector_manifest.json) shows its structure:

| Field | Holds |
|---|---|
| `include` | Folders, with all their subfolders, or single files |
| `exclude` | Text that marks paths to leave out |
| `extensions` | File types to index |
| `root` | Optional: where the paths start, if the files sit outside the main folder |

If the user already has such a list, use it. Otherwise:

1. **Pick starting folders.** Use what the user names. Otherwise suggest the folders that answer their questions, such as docs, source code, diagrams and agent files. For an ontology area, start from the locators in its `sources.yaml`, and leave out sources marked `restricted`.
2. **Preview.** The result lists the number of files by folder and type, and the types left out:

   ```bash
   python3 scripts/select_files.py --start docs --start src
   ```

3. **Agree.** Show the user the folders, counts and left-out types. Ask what to add or remove, and repeat with `--type .ext` or `--exclude text`.
4. **Save** with `--apply`. This writes `vector_manifest.json`:

   ```json
   {"include": ["docs/", "README.md"], "exclude": ["node_modules/", "search-index/"], "extensions": [".md", ".mmd", ".py"]}
   ```

- List folders, not single files. Subfolders are always included, and the next sync picks up new files.
- Each exclude is plain text matched anywhere in the relative path. Wildcards do not work. Tests, evals and vendored code are left out by default.
- Files may sit outside the main folder if they are in the same Git repository. The manifest then has a `root`, such as `"../.."`, and its paths start there. It can never reach another repository.
- After editing the manifest, run `select_files.py` without options to see what it selects.

## 3. Choose the store and model

The [decision guide](selection.md) recommends. **The user decides.** Do these in order, and build nothing before step 4:

1. **Look first.** List `search-index/`. If search files exist, say what each one holds and which skill made it. Ask whether to add another. Never add one silently, and prefer the format already in use.
2. **Answer from facts.** `select_files.py` prints the number of files and passages; do not guess. "Row updates" means single records change all the time. Files that are edited now and then are `batch`.
3. **Show the result** in this form, in plain words:

   | Store | Fits? | Why |
   |---|---|---|
   | NPZ | | One simple file, rewritten on each update |
   | SQLite | | Single records change constantly, SQL is needed, or the vectors do not fit in memory |
   | Chroma | | Several writers at once, or approximate search over a very large set |

   Name the one you recommend, the answer that led to it, and the embedding model.
4. **Wait for the user's choice.** Save the draft settings first and give their full path, so the user can open what they are asked to approve. Only building the index waits for the answer. If they told you to answer for them, show the same table and say what you picked before you build.
5. Save the result as `vector_decision.json` in the project folder. Install the matching [dependency list](dependencies.md) only when approved.

**Names.** Use the default name `source-files` for project files, in every project. Never name an index after the project, plugin or tool.

**Changing format later.** Tell the user what will change and why, and ask first. Say plainly when something you told them earlier was wrong.

## 4. Preview and apply

```bash
python3 scripts/configure.py                             # preview the settings; add --apply to write
python3 scripts/ingest.py --profile source-files         # preview the files; add --apply to build
```

`other_search_files` in the preview lists what is already there. Records also need `--profile NAME` and `--input FILE`. Existing profiles and index files are never overwritten. Ask before a model download, then add `--download-model`.

## 5. Finish

1. Add [known questions](#known-questions) with the user.
2. Run `python3 scripts/check_vector.py --profile source-files`. Fix every `[ ]` line and ask the user about each `[user]` line.
3. Tell the user the full path of the settings and the index, which `status` prints.
4. Delete any trial copies, backups and reports you made. Ask before deleting anything you did not make.

### Known questions

A built index can still find the wrong files. Keep at least three questions with a known answer in `vector_questions.json`, beside the settings ([example](examples/vector_questions.json)). `finds` is the file or folder that must be in the results.

- Ask the user for real questions, in the words people use. Do not copy the wording of the file, or the check proves nothing.
- Include one that could easily find the wrong file.
- If a question fails, find out why: a file left out, passages that are too long, or an unsuitable model. Do not reword the question to make it pass. When people search, try two wordings: their own words and the words the project uses.

## Working with RLM and wiki skills

| Choice | Optional skill |
|---|---|
| Vector search alone (default) | None |
| Vector search that also uses file summaries | managing-rlm-cache |
| Vector search for a wiki | managing-obsidian-vaults |

Check these skills by name, and never add or drop one silently. Create file summaries before the first sync. For wiki search, set `AGENT_MEMORY_VECTOR_QUERY` to this skill's `scripts/query.py`, and choose the profile with the wiki skill's `--vdb-profile` option.
