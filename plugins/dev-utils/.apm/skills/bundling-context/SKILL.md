---
name: bundling-context
plugin: dev-utils
description: Interactively creates targeted code and documentation bundles (Markdown or ZIP) for review and sub-agent task delegation.
allowed-tools: Bash, Read, Write, Glob, Grep
---

# Bundling Context (`bundling-context`)

Compiles codebase files, documentation, and persona prompts into portable payloads for AI chat interfaces, sub-agents, or external review.

## Contents

- [Critical Constraints](#critical-constraints)
- [Quick start](#quick-start)
- [Execution Modes](#execution-modes)
- [Workflow](#workflow)
- [Persona Template Library](#persona-template-library)
- [Verification](#verification)
- [References](#references)

## Critical Constraints

1. **Gitignored Storage**: All manifests and bundles MUST be generated inside a gitignored `temp/` subfolder (e.g. `temp/bundles/`). Never write payloads to repo root.
2. **First File Entry**: For persona-driven reviews, `prompt.md` must be listed as the first file entry in the manifest.

## Quick start

1. Stay in the root folder of the project you are bundling. Manifest paths are read from the folder you run in.
2. Create the output folder with `mkdir -p temp/bundles`. This is `temp/` inside the project, never `/tmp`.
3. Write `temp/bundles/file-manifest.json`. Use these exact keys; a folder path includes everything in it:

```json
{
  "title": "Project overview",
  "files": [
    {"path": "README.md", "note": "Start here"},
    {"path": "docs/"}
  ]
}
```

4. Build the bundle. Replace `<skill-folder>` with the full path of the folder holding this `SKILL.md`:

```bash
python3 <skill-folder>/scripts/bundle.py --manifest temp/bundles/file-manifest.json --bundle temp/bundles/payload.md
```

All manifest fields are in [file-manifest-schema.json](assets/resources/file-manifest-schema.json).

### Default Safeguards & CLI Overrides
- **Noise & generated-file exclusions:** Directory walks skip lockfiles (`package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `poetry.lock`), minified/bundle assets (`*.min.js`, `*.min.css`, `*.bundle.*`), and `vendor/` / `third_party/` dirs by default. Override with `--include-generated` (`--no-default-excludes`).
- **Per-file cap:** Files exceeding `--max-file-tokens 25000` or `--max-file-bytes 100000` (pass `0` to disable) are skipped with an index note.
- **Embedded base64 guard:** `data:<mime>;base64,...` payloads (>=500 chars) are stripped inline (`--base64-mode strip`, default) or skipped (`--base64-mode skip`); pass `--base64-mode keep` to retain.
- **High-signal ordering:** Files are ordered by architectural signal (`prompt.md` → `SKILL.md`/`README.md` → `references/` & `docs/` → `evals/` → `scripts/` source → tests → `assets/`/`examples/` → other) so truncation hits low-signal assets last. Disable with `--no-signal-sort`.

## Execution Modes

1. **Standard Bundle**: Custom file/folder selection for general context sharing.
2. **Persona Review**: Injects review persona prompts (`prompt.md`) ahead of codebase files.
3. **Monorepo Segmented**: Domain-partitioned packaging (`/skills`, `/agents`, `/scripts`, `/docs`).
4. **Multi-Persona Fan-Out**: Parallel packaging for the Graph Planning Fan-Out Trio (Architecture, Security, TDD).

## Workflow

1. **Discovery**: Select mode (Standard, Persona, Fan-Out), format (`.md` or `.zip`), and targets.
2. **Manifest Generation**: Write `file-manifest.json` in `temp/context-bundle-[name]/`.
3. **Execute Compiler**: Run `scripts/bundle.py` or `scripts/bundle_zip.py` to compile the payload.
4. **Handoff**: Present generated payload path to user or dispatch to sub-agents.

## Persona Template Library

Templates in `assets/templates/`:
- `structural-architecture-reviewer.md` — C4 model, SOLID, interface abstraction.
- `adversarial-security-auditor.md` — OWASP, injection vectors, exploit scenarios.
- `tdd-contract-reviewer.md` — Test fixtures, assertion contracts, testability.
- `agent-task-delegator.md` — Turnkey sub-agent handoffs with tool gates.
- `refactoring-quality-specialist.md` — Complexity reduction and clean diffs.

## Verification

Confirm generated bundle exists and contains valid aggregated content:

```bash
test -f temp/bundles/payload.md && wc -l temp/bundles/payload.md
```

## References

- [acceptance-criteria.md](references/acceptance-criteria.md) — Acceptance criteria for context bundling and schema validation.
- [fallback-tree.md](references/fallback-tree.md) — Fallback protocol when files or bundle paths are missing.