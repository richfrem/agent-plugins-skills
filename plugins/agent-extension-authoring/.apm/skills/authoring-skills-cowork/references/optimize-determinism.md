# Optimizing Skills for Greater Determinism

Convert prose-heavy, non-deterministic skills into repeatable Python scripts and templates while staying within Cowork's 20-file limit.

## Contents

- [What to move out of prose](#what-to-move-out-of-prose)
- [Refactor workflow](#refactor-workflow)
- [Template extraction pattern](#template-extraction-pattern)
- [Budget and Cowork checks](#budget-and-cowork-checks)

## What to move out of prose

| Task in the skill | Keep in agent prose? | Move to script / template |
|---|---|---|
| Interviewing user, choosing approach, summarizing | Yes (judgment) | — |
| Generating JSON, YAML, HTML, config, or boilerplate `.md` | **No** | `assets/templates/*.txt` + `scripts/render.py` |
| Checking schemas, frontmatter, links, counts, file sizes | **No** | Deterministic Python validator (exit `0`/`1`) |
| Parsing PDFs, Word, Excel (`pdfplumber`, `pypdf`, `openpyxl`) | **No** | Python 3.12 script using pre-installed libs |
| Drawing diagrams or reports from structured data | **No** | Python script generating `.md` / `.html` / `.png` |

## Refactor workflow

1. Run `python3 scripts/audit_cowork.py <skill-dir> --optimize` to list non-deterministic prose signals, missing `scripts/` or `assets/templates/`, and line-budget overages.
2. Group repeated output formats into `assets/templates/*.txt` with `{{ var }}` placeholders (never `.jinja` or `.mmd`, which M365 publish validation rejects).
3. Write one focused Python 3.12 script (stdlib or Cowork pre-installed packages only, CLI args, JSON stdout receipt, no interactive `input()`).
4. Shrink `SKILL.md` to `<= 60` lines pointing to the script and `references/`.
5. Re-run `python3 scripts/audit_cowork.py <skill-dir> --strict` to confirm `<= 20` companion files and `0` errors.

## Template extraction pattern

- Store templates as `.txt`, `.md`, `.py`, or `.json` under `assets/templates/`.
- Reuse `scripts/template_renderer.py` (`jinja2` when available, zero-dependency fallback in Cowork's sandbox).
- Have the script validate inputs first, render templates deterministically, and return a JSON receipt.

## Budget and Cowork checks

- Never exceed **20 companion files**; merge small reference files if refactoring pushes the count near 20.
- Include the `/tmp/` viewer-copy fallback in `SKILL.md` for Cowork sessions where `scripts/` is not mounted on disk.
