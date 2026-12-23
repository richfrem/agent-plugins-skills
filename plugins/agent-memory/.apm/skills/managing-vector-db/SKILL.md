---
name: managing-vector-db
plugin: agent-memory
description: >
  Interview users to choose vector storage and embedding models. Manage NumPy NPZ, SQLite and ChromaDB search.
  Configure input and output profiles, search passages, audit coverage and clean orphaned chunks.
  Use for vector database maintenance, local Chroma servers and semantic retrieval.
allowed-tools: Bash, Read, Write
---

# Managing Vector DB

Read the matching workflow. Run commands from this skill's folder with
`AGENT_MEMORY_PROJECT_ROOT` set to the consumer project for global installations.

## Contents

[Interaction](#interaction) · [Constraints](#constraints) · [Workflow](#workflow) · [Quick start](#quick-start) · [Verification](#verification)

## Interaction

Treat slash-invocation arguments as supplied requirements; do not ask for them again.

For setup or layer upgrades, use the [selection interview](references/selection.md) and [guided setup](references/interactive-setup.md).
Stay in the main conversation, reuse supplied answers and ask one unresolved question per turn.
Recommend standalone/in-process defaults; confirm only missing scope and conflicting or destructive changes.
Preview merged profiles and dependency needs, then perform the authorized work and validate actual results.
Continue selected modes in this session. Do not restart the interview or delegate it unless explicitly requested.
For an explicit ingest/query/audit request, use its mode directly.

## Constraints

- Recommend a store and model, show the alternatives, and wait for the user's choice before building. Never add a second index silently.
- Always select the intended profile; preserve existing manifests and collection settings.
- For Chroma, default to in-process storage. Use server mode only for concurrent writers.
- Bind Chroma servers to `127.0.0.1`; never expose the service on public interfaces.
- Use the selected adapter. Never edit backing files directly or substitute one NPZ format for another.
- Audits are read-only. Preview cleanup and confirm deletion scope before applying changes.
- Never put settings in an output or cache folder. Remove your own trial copies, backups and setup notes before finishing.
- Report profile, affected files/chunks, failures and retrieval evidence.
- Install this skill's locked dependencies only when requested. RLM and wiki skills are optional.

## Workflow

| Request | Read first |
|---|---|
| Choose storage, embedding model and inputs | [Decision trees](references/selection.md) and [retrieval design](references/rag_design_choices.md) |
| Prepared JSONL records, or files another skill owns | [Prepared records](references/local-indexes.md) |
| Where files go, settings and how the scripts fit together | [Architecture](references/architecture.md) |
| Set up a project or install dependencies | [Guided setup](references/interactive-setup.md), [dependencies](references/dependencies.md) |
| Choose which files to index, or check what is selected | [Choose the project files](references/interactive-setup.md#choose-the-project-files) (`select_files.py`) |
| Index new or changed input, or rebuild | [Ingest](references/vector-db-ingest.md) |
| Search | [Search](references/vector-db-search.md) |
| Compare input with the index | [Audit](references/vector-db-audit.md) |
| Remove entries whose input is gone | [Cleanup](references/vector-db-cleanup.md) |
| Chroma — launch/inspect localhost service | [Server lifecycle](references/vector-db-launch.md) |

## Quick start

Always run `status` first. It prints the settings file, the index location, the model, the store and whether the index is ready.

```bash
python3 scripts/vector.py status
python3 scripts/ingest.py --profile wiki            # preview; add --apply to write
python3 scripts/query.py "how does session memory persist" --profile wiki --limit 5
python3 scripts/audit_vector.py --profile wiki
python3 scripts/audit_vector.py --profile wiki --files   # per file: current, changed or missing, and when loaded
```

**Where files go.** Ask the user for the main project folder and which files to index. Inside that folder, `vector_profiles.json` (settings), `vector_manifest.json` (files to index) and `vector_decision.json` (reasons) belong in Git. Indexes of every kind go in `search-index/`, which ignores itself.
An existing `.agent/learning/vector_profiles.json` still works. For a new profile, run `select_vector.py`, then `configure.py`, and tell the user the full paths.
RLM enrichment reads consumer cache data without importing another skill.
For source discovery, use managing-rlm-cache first if it is installed and configured.

## Verification

Run `python3 scripts/check_vector.py --profile NAME` after every setup or sync. It is the one checklist: the index is current, and known questions find the right files ([known questions](references/interactive-setup.md#known-questions)). Never report an index as working because it was built.
Read [retrieval criteria](references/vector-db-search-acceptance-criteria.md) and
[recovery](references/vector-db-search-fallback-tree.md) before diagnosing missing results.

[vector-db-launch criteria](references/vector-db-launch-acceptance-criteria.md)

Follow the [acceptance contract](references/acceptance-criteria.md); browse the [resource index](references/resource-index.md). Supplemental: [rag design choices](references/rag_design_choices.md) · [README](references/stabilizers/README.md) · [vector consistency check](references/stabilizers/vector_consistency_check.md). [Dependency setup](references/dependencies.md).
