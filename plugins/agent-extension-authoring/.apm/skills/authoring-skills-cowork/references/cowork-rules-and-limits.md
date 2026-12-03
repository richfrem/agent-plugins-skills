# Cowork Rules and Limits

Hard constraints and sandbox realities for Copilot Cowork skills and plugins.

## Contents

- [Hard package limits](#hard-package-limits)
- [Authoring rules](#authoring-rules)
- [Cowork Linux sandbox realities](#cowork-linux-sandbox-realities)
- [Deterministic vs. generative](#deterministic-vs-generative)

## Hard package limits

| Rule | Limit | Notes |
|---|---|---|
| Companion files per skill | **<= 20 files** | Everything inside the skill folder except `SKILL.md` (`references/`, `assets/`, `scripts/`). `evals/` and `tests/` are source-only and excluded from ZIPs. |
| Max single file size | **<= 5 MB** | Per companion file. |
| Max skill total size | **<= 10 MB** | Total uncompressed size of the skill folder. |
| `SKILL.md` frontmatter | Valid YAML | `name`: lowercase kebab-case, 1-64 chars, matches folder name. `description`: <= 1024 chars, quote strings containing `: ` to avoid YAML parse errors. |
| Supported extensions | Allowlist only | `.md`, `.txt`, `.py`, `.js`, `.ts`, `.json`, `.yaml`, `.yml`, `.csv`, `.html`, `.png`, `.docx`, `.xlsx`, `.pdf`, etc. Unknown extensions (e.g. `.mmd`, `.jinja`) are rejected by M365 publish validation. |
| Plugin manifest & icons | Required for plugins | `appPackage/manifest.json` (v1.29), `color.png` (192x192 PNG), `outline.png` (32x32 PNG). |
| Security & hygiene | Strictly forbidden | No symlinks, hidden dotfiles (`.env`, `.git`), credentials (`*.key`, `*.pem`, `credentials.json`), or local `/Users/` / `C:\Users\` paths. |

## Authoring rules

1. **Keep `SKILL.md` lean (<= 60 lines)**: Put routing, constraints, quick start, and links in `SKILL.md`; move detailed rules, checklists, and examples into `references/`.
2. **Self-contained**: Every relative link must resolve to a file inside the skill folder. Never link to folders or parent directories.
3. **Name new test builds uniquely**: Re-uploading a skill ZIP under the same name in Cowork can leave the previous version cached.

## Cowork Linux sandbox realities

- **Pre-installed tools**: Python 3.12 (`pdfplumber`, `pypdf`, `pypdfium2`, `openpyxl`), `pandoc`, LibreOffice (`soffice`), `pdftotext`, `tesseract` (English), Node/JS.
- **No network / no `pip install`**: Use only pre-installed libraries or stdlib. `PyMuPDF` (`fitz`) is **not** installed.
- **Non-interactive**: Commands must accept CLI arguments and exit cleanly; no interactive prompts inside scripts.
- **Script disk visibility**: Skill scripts are readable via the file viewer, but are not always mounted on disk in the command sandbox. Instruct the agent to read the script and copy it to `/tmp/` (or ask the user to attach it) if not found on disk, and run binaries from `/tmp` after `chmod +x`.
- **Outputs**: Write output files to the working folder so Cowork can sync them to the task output folder in OneDrive.

## Deterministic vs. generative

- **Use Python scripts** for parsing, counting, template rendering, link checking, formatting, and validation.
- **Use the agent** only for judgment (e.g., interviewing the user, proposing topic boundaries, summarizing results).
- Never let the agent invent manifest GUIDs, icon PNGs, or hand-write boilerplate when a template and script can generate them deterministically.
