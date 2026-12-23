# Knowledge Areas: Setup, Continuation & Database Modeling

## Contents

- [First-run interview](#first-run-interview) • [Workspace manifest](#workspace-manifest) • [Discovery and Git-ignored roots](#discovery-and-git-ignored-roots) • [Continuing an existing area](#continuing-an-existing-area) • [Database modeling before live connections](#database-modeling-before-live-connections)

## First-run interview

When starting a new knowledge area, ask these one at a time, each with a recommended default, and skip any the user has already answered. This is the Stage A interview in [guided-ingestion.md](guided-ingestion.md#guiding-the-user):

1. **What decisions should this area support?** Capture the 5–10 competency questions first.
2. **What sources do you have for those questions?** Offer concrete categories: procedures, manuals, training materials, SharePoint pages and PDFs, code, APIs, database schemas or reports, and agent skills. Record what exists, where it lives, and which sources are authoritative. Register sources for later even if the agent cannot read them today.
3. **Where should this area live?** Ask once for the root folder and use it as the default home for ontology YAML, source inventory, assertions, review log, graph JSON, and HTML report (allowing explicit overrides). If the user chooses a Git-ignored path such as `temp/knowledge-area-<id>`, verify it with `git check-ignore` before writing and record the root as repo-relative.
4. **What export classification applies by default?** `public`, `internal` or `restricted`, and whether any source is restricted.
5. **Who reviews and approves assertions?** A person always sets the `review` outcome; you never do.

## Workspace manifest

Each knowledge area stores a small `ontology-area.yaml` manifest at its root with paths relative to the manifest so the folder can move cleanly with the repository ([template](../assets/workspace-manifest-template.yaml)):

```yaml
schema_version: 1
id: document-validation
title: Document validation
repo_relative_root: temp/knowledge-area-document-validation
git_ignored: true
paths:
  ontology: ontology.yaml
  sources: sources.yaml
  assertions: assertions.json
  review_log: review-log.md
  graph: report/ontology.graph.json
  report: report/index.html
```

An optional `design` block adds the knowledge, search, skills, guardrails and test questions: see [area-design.md](area-design.md).

## Discovery and Git-ignored roots

Because an entire knowledge-area directory may be Git-ignored, `git ls-files` will not find it. `scripts/workspace.py` locates areas by ID or title across:

1. Configured knowledge-area roots in the repository (`temp/`, `docs/ontologies/`, `ontologies/`, `ontology/`, `analysis/ontology/`), scanning filesystem paths directly so ignored directories are found.
2. A local pointer file (`.agent/ontology-areas.json`, gitignored/local) mapping `area_id -> manifest_path` for areas stored outside the default roots. The pointer stores only the area ID, title, and path so fresh sessions can resume by name without rescanning the machine.

## Continuing an existing area

When the user says *"continue the ontology for `<name>`"*:

1. Locate and load `ontology-area.yaml` via `scripts/workspace.py locate --repo <root> --name "<name>"`.
2. Summarize current state via `scripts/workspace.py status --manifest <path>`: ontology status, registered sources, review counts, and pending items—do not re-ask for the output folder.
3. To find out whether sources have changed, follow [refreshing-knowledge.md](refreshing-knowledge.md). When a revised or new source arrives, run `scripts/workspace.py check-revision` (or compare `revision` against recorded sources): preserve earlier evidence and human review records, flag only the affected claims/assertions as needing re-review, and regenerate the summary, graph JSON, and HTML report at their recorded manifest paths.

## Database modeling before live connections

Start with the **schema, data dictionary, view definitions, or an approved export**—do not require a live database connection first:

- Schema metadata establishes **where** a value is stored, its type/constraints, and foreign-key relationships (e.g., `approval_status` column exists on `form_submissions`).
- Procedures and domain owners establish **business meaning** (what `Approved` means).
- Application code and APIs establish **runtime transition logic** (when `Approved` may be set).

Model those layers and their source links first; connect live database extraction later only when needed.

## Export classification scope

`export_ontology_graph.py --max-classification <level> --omit-restricted` transitively omits sources above the permitted classification and every assertion referencing them (via `evidence_refs`, `subject`, or `object` across multi-hop chains) before computing summaries and serializing JSON/HTML. Note that **`ontology.yaml` text and validator diagnostics are serialized separately**: never copy restricted details into `ontology.yaml` definitions or messages if you plan to export a shareable HTML report.

