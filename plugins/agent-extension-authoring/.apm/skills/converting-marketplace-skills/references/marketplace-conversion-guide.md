# Converting Skills to `bcgov/agent-marketplace` Format

Reference for converting local `authoring-skills` / APM skills into the portable format enforced by `bcgov/agent-marketplace/spec/SKILL_SPEC.md`.

## Contents

- [Spec Differences at a Glance](#spec-differences-at-a-glance)
- [Naming Conventions & Recommendations](#naming-conventions--recommendations)
- [Frontmatter Mapping](#frontmatter-mapping)
- [Body Section Mapping](#body-section-mapping)
- [Bundled Resource Flattening](#bundled-resource-flattening)
- [Output Location & Post-Conversion Checklist](#output-location--post-conversion-checklist)

---

## Spec Differences at a Glance

| Dimension | Local `authoring-skills` | `bcgov/agent-marketplace` (`SKILL_SPEC.md`) |
|---|---|---|
| Frontmatter allowed keys | `name`, `description`, `plugin`, `argument-hint`, `allowed-tools`, etc. | **Only**: `name`, `description`, `owner`, `tags`, `license`, `allowed-tools`, `compatibility`, `metadata` |
| `name` format | Gerund preferred, matches dir | `^[a-z0-9]+(-[a-z0-9]+)*$`, `<= 64` chars, **exact match** to directory name |
| `description` rules | Third-person what + when | `<= 1024` chars, **no `<` or `>`**, quote if containing `: ` |
| Required `##` sections | Flexible (`Contents`, `Constraints`, `Quick start`, `Workflow`, `Verification`, `References`) | **All 7 in order, non-empty**: `Use When`, `Don't Use When`, `Workflow`, `Rules`, `Examples`, `Edge Cases`, `References` |
| Apostrophe in `Don't Use When` | Any | Straight ASCII `'` (`U+0027`) |
| Line budget | `<= 100` lines (`SKILL.md` router) | `<= 500` lines (whole `SKILL.md` including frontmatter) |
| Resource directories | Nested allowed (e.g., nested subfolders inside `references/`) | **Strictly 1 level deep** in `scripts/`, `references/`, `assets/` (no subdirectories) |
| Cross-skill uniqueness | Checked by `audit_skill.py` | Fails CI if `name`, `description`, or normalised body duplicates another skill |

---

## Naming Conventions & Recommendations

`bcgov/agent-marketplace` requires:
- Kebab-case lowercase ASCII letters and digits: `^[a-z0-9]+(-[a-z0-9]+)*$`
- Maximum 64 characters
- **Directory name must equal frontmatter `name`**

When recommending target names for a source skill:
1. **Preserve** the source `name` if it already matches `^[a-z0-9]+(-[a-z0-9]+)*$` and `<= 64` chars (e.g., `authoring-skills` -> `authoring-skills`).
2. **Normalize** underscores, uppercase, or spaces to single hyphens and strip leading/trailing hyphens.
3. **Recommend** 2-3 clear alternatives if the source name is overly generic, exceeds 64 chars, or is a plugin-internal name (e.g., `os-control-intake` -> `control-plane-intake` or `task-intake-workflow`).

---

## Frontmatter Mapping

- **Keep**: `name`, `description`, `allowed-tools`, `license`, `compatibility`, `metadata`.
- **Add / prompt**: `owner` (recommended, e.g., team or GitHub handle) and `tags` (recommended list, e.g., `[authoring, skills]`).
- **Strip**: `plugin`, `argument-hint`, and any other key not in the 8 allowed keys.
- **Sanitize `description`**:
  - Replace `<` and `>` (e.g. `<name>` -> `name` or backticked/bracketless wording).
  - Truncate cleanly to `<= 1024` chars if needed, or warn for manual tightening.
  - Quote/JSON-encode strings containing `: ` so PyYAML parses them as strings, not mappings.

---

## Body Section Mapping

The converter maps common `authoring-skills` headings into the 7 required `bcgov/agent-marketplace` sections:

| Source Heading(s) | Target Section |
|---|---|
| `Use When`, `Overview`, `When to Use`, `Purpose` | `## Use When` |
| `Don't Use When`, `Do Not Use When`, `Out of Scope` | `## Don't Use When` |
| `Workflow`, `Modes`, `Quick start`, `Procedure`, `Steps` | `## Workflow` |
| `Rules`, `Constraints`, `Guardrails`, `Invariants` | `## Rules` |
| `Examples`, `Usage`, `Sample Prompts` | `## Examples` |
| `Edge Cases`, `Troubleshooting`, `Fallback`, `Verification` | `## Edge Cases` |
| `References`, `See Also` | `## References` |

- Any unmapped source sections are preserved inside the closest matching section (or `## Workflow`) or moved to `references/` if `SKILL.md` approaches 500 lines.
- Any of the 7 required sections with no source content receives a clear `TODO:` placeholder so the file is structurally valid while flagging what the author should refine.

---

## Bundled Resource Flattening

`bcgov/agent-marketplace` rejects nested subdirectories inside `scripts/`, `references/`, or `assets/` (for example, placing `modes/create-skill.md` inside `references` fails validation).

When copying bundled resources:
1. Flatten nested paths under `scripts/`, `references/`, and `assets/` to the plain filename; use `--` joined names only when two would collide. Root `requirements.in`/`.txt` move to `assets/`.
2. Rewrite moved paths in Markdown and scripts, strip the source repo path prefix, and lowercase shell variables a Markdown file assigns itself. Broken relative links block publication.
3. Non-script files with a disallowed suffix (for example `.tmpl`) get `.txt` appended.
4. A script that names a moved or renamed file blocks publication: flatten the resource in the source skill and update the script.
5. Omit `evals/` and `__pycache__/` unless explicitly requested, as `SKILL_SPEC.md` only specifies `scripts/`, `references/`, and `assets/`.

---

## Output Location & Post-Conversion Checklist

Keep per-skill choices in `temp/converted-skills/<new-skillname>.overrides.yaml` (outside the package folder; the source skill is never edited), so reconversion is repeatable:

```yaml
owner: team-or-handle
tags: [azure]
maintainers: ["@handle"]
prerequisites: [Azure CLI]
environment_variables: []
exclude: [scripts/wrapper.ps1]        # confirm the capability exists elsewhere first
sections:                             # use_when, dont_use_when, examples, edge_cases, ...
  use_when: "- ..."
replacements:                         # redact private IDs; a rule that matches nothing fails
  - {old: internal-id, new: placeholder}
```

Start from `assets/templates/overrides.yaml.template`. The default location is under `temp/`, which is usually git-ignored: keep the file somewhere durable and pass `--overrides` if you will republish. Never commit redaction rules (they name the internal values) to a public repository.

### Renaming is not sanitizing

Swapping identifiers leaves real topology, dates, incident history, application names, repo and workflow names and security design in prose. Read every packaged document; where it narrates a real environment, write a generic version and list it under `replace_files` (paths relative to the overrides file). Keep sizing math and procedures; invent the example.

### Parity checklist

1. Packaged tests pass.
2. Compare outputs (exit `0` means every file matches); give input files as absolute paths:

   ```bash
   python scripts/compare_outputs.py --source <source-skill> --converted temp/converted-skills/<name>      --workdir temp/converted-skills/outputs --      python {skill}/scripts/<script>.py --input <abs-path> --out-dir {out}
   ```

3. Every source line missing from the package is a deliberate rewrite, redaction or exclusion.
4. Anything needing a sibling skill, private workflow or unsupported file type is stated in the package.

After converting, run the packaged tests and compare script outputs with the source skill's.

Scanner findings and their fixes (in the source skill):

| Finding | Fix |
|---|---|
| `unsupported-file-type` on a script (for example `.ps1`) | Remove it or provide a `.py`/`.sh` equivalent |
| `undeclared-environment-variable` | Any `$UPPERCASE` name of 3+ characters counts, including shell locals in docs; use lowercase or placeholders, or declare real variables in the manifest |
| `undeclared-script` | The converter lists script filenames in `capabilities.commands`; check them if hand-editing |

Default output directory:
```
<repo-root>/temp/converted-skills/<new-skillname>/
```

After running `convert_skill.py`:
1. Run `audit_marketplace_skill.py <output-dir>` to verify full compliance with `SKILL_SPEC.md`.
2. Replace any `TODO:` stubs in `Use When`, `Don't Use When`, `Examples`, or `Edge Cases`.
3. If targeting the `bcgov/agent-marketplace` repo, copy `<output-dir>` into `skills/community/<new-skillname>/` and run `uv run python scripts/validate_skill.py --all` there.
