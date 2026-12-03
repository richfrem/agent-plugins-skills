# Platform Differences: Cowork vs. Other Agent Harnesses

Why a skill authored for GitHub Copilot, Claude Code, or Antigravity often fails Cowork upload or publish validation.

## Contents

- [Comparison table](#comparison-table)
- [Portability rules](#portability-rules)

## Comparison table

| Dimension | Copilot Cowork (M365) | GitHub Copilot / Claude Code / Antigravity |
|---|---|---|
| Companion files per skill | **Max 20 files** (5 MB/file, 10 MB total) | **No 20-file limit** (hundreds of files allowed) |
| File extensions | **Allowlist enforced** at publish (`.mmd`, `.jinja` rejected) | Any file type allowed |
| Package format | M365 App Package ZIP (`manifest.json`, `color.png`, `outline.png`, `skills/`) | Folder / `.apm` / `.claude-plugin/plugin.json` / `apm.yml` |
| Shell & package installs | Offline Linux x86_64; **no `pip install` / `npm install`** | Full local shell, network, package managers |
| Skill file visibility | Viewer reads skill files; command sandbox may not mount them on disk | Skill directory is directly on local disk |
| Persistence across runs | Ephemeral workspace; outputs must go to task output folder | Persistent local filesystem / git repo |

## Portability rules

To make a skill work **both** in Cowork and in GitHub Copilot / Claude Code / Antigravity:
1. Stay under **20 companion files** (merge small reference guides if needed).
2. Use only **Cowork-safe extensions** (`.md`, `.txt`, `.py`, `.json`, `.yaml`, `.png`, `.csv`).
3. Write Python scripts using **stdlib** or Cowork's pre-installed libraries (`pypdf`, `pdfplumber`, `openpyxl`), with **zero network calls**.
4. Keep `evals/` and `tests/` in source control, and exclude them when zipping for Cowork.
