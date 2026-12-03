# Cowork Audit Checklist

Checks performed deterministically by `scripts/audit_cowork.py`.

## Contents

- [Skill checks](#skill-checks)
- [Plugin checks](#plugin-checks)
- [Exit codes](#exit-codes)

## Skill checks

1. **Frontmatter**: Valid YAML `---` block with `name` (1-64 chars, `^[a-z0-9]+(-[a-z0-9]+)*$`, matching folder name) and `description` (non-empty, <= 1024 chars).
2. **Lean `SKILL.md`**: Warns if `SKILL.md` exceeds 60 lines (or errors if > 100 lines when `--strict` is set).
3. **Companion file budget**: Errors if companion files (excluding `SKILL.md`, `evals/`, `tests/`, `__pycache__/`) exceed **20 files**, **5 MB** per file, or **10 MB** total.
4. **Supported extensions**: Errors on companion extensions outside the Cowork allowlist (e.g. `.mmd`, `.jinja`).
5. **Relative links**: Errors if any relative Markdown link in `SKILL.md` or `references/*.md` points to a missing file or a directory.
6. **Hygiene & portability**: Errors on symlinks, hidden files, sensitive filenames (`.env`, `*.key`, `*.pem`, `credentials.json`, `secrets.json`), or absolute local paths (`/Users/`, `/home/`, `C:\Users\`).

## Plugin checks

1. **`manifest.json`**: Valid JSON with `manifestVersion`, GUID `id`, semver `version`, `developer` (`name`, HTTPS `websiteUrl`, `privacyUrl`, `termsOfUseUrl`), `name.short` (<= 30), `name.full` (<= 100), `description.short` (<= 80), `description.full` (<= 4000), `accentColor` (`#RRGGBB`), and `agentSkills` pointing to existing `skills/<slug>/` folders.
2. **Icons**: `color.png` is exactly `192x192` PNG and `outline.png` is exactly `32x32` PNG.
3. **Per-skill audit**: Runs all Skill checks above on every registered skill under `skills/`.

## Exit codes

- `0`: Passed (no errors; warnings may still be reported).
- `1`: Failed compliance errors.
- `2`: Invalid input path or unreadable target.
