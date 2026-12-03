# Discovery Interview Protocol

Ask these questions **one at a time** (with a sensible default) before scaffolding any skill or plugin. Skip any question the user already answered in their prompt.

## Contents

- [Questions](#questions)
- [Decision mapping](#decision-mapping)
- [Plan confirmation](#plan-confirmation)

## Questions

1. **Deliverable shape**: Is this a **single Cowork skill** (folder with `SKILL.md`) or a **Cowork plugin** (`appPackage/` with `manifest.json`, icons, and one or more skills)?
2. **Skill name & purpose**: What kebab-case slug (1-64 chars, e.g. `invoice-extractor`) and one-sentence description ("Does X. Use when Y.") should it use?
3. **Execution model**:
   - *Instructional*: Markdown guidance and references only (works in both Cowork and M365 Copilot Chat).
   - *Deterministic Python*: Python 3.12 script using Cowork's built-in packages (`pdfplumber`, `pypdf`, `openpyxl`, `pandoc`, `soffice`, `tesseract`) for repeatable parsing/formatting/validation.
   - *Hybrid*: Script extracts/validates deterministically; agent only makes judgment calls and writes natural-language summaries.
4. **Target runtime**: **Cowork only** (Linux x86_64 sandbox available) or **Cowork + M365 Copilot Chat** (no local Linux sandbox; must degrade gracefully or use a remote MCP connector)?
5. **External data / connectors** (plugin only): Does it need a remote MCP connector URL, or is it self-contained?

## Decision mapping

| Answer | Scaffold flags |
|---|---|
| Single skill, instructional | `--type skill --variant instructional` |
| Single skill, Python / hybrid | `--type skill --variant executable` |
| Plugin with skills (+ optional connector) | `--type plugin` (and `--mcp-url` if provided) |

## Plan confirmation

Before running `scripts/scaffold_cowork.py`, show the exact file tree (confirming `SKILL.md` <= 60 lines and companion files <= 20) and ask the user to confirm.
