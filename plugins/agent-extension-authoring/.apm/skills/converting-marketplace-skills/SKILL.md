---
name: converting-marketplace-skills
plugin: agent-extension-authoring
description: >-
  Converts local APM or authoring-skills skills into the bcgov/agent-marketplace
  SKILL_SPEC.md format and audits converted skills for compliance. Use when the
  user wants to convert a skill for bcgov/agent-marketplace, recommend
  marketplace-compliant skill names, or audit a converted skill against
  SKILL_SPEC.md. Not for authoring new local skills (use authoring-skills) or
  packaging APM/Cowork bundles (use packaging-with-apm or
  packaging-copilot-cowork-plugins).
argument-hint: "[convert|audit] [source-skill-path]"
allowed-tools: Bash, Read, Write, Edit
---

# Converting Marketplace Skills (`converting-marketplace-skills`)

Converts local skills into `bcgov/agent-marketplace` format (`spec/SKILL_SPEC.md` + `bcgov-extension.yaml`) using Jinja2 templates and audits the result.

## Contents

- [Constraints](#constraints) • [Workflow](#workflow) • [Quick start](#quick-start) • [Verification](#verification) • [References](#references)

## Constraints

1. **Ask before converting**: Always ask the user which source skill they want to convert if not provided, and recommend 2-3 `bcgov/agent-marketplace` kebab-case names (`^[a-z0-9]+(-[a-z0-9]+)*$`, `<= 64` chars) before writing output.
2. **Non-destructive output**: Write converted skills to `<repo-root>/temp/converted-skills/<new-skillname>/` by default (never overwrite the source skill).
3. **Strict spec compliance**: Strip disallowed frontmatter keys, enforce the 7 required `##` sections in order with straight ASCII `'`, keep `SKILL.md <= 500` lines, flatten `scripts/`, `references/`, and `assets/` to 1 level deep, and generate `bcgov-extension.yaml` (`Apache-2.0`, `bcgov-public/<name>`).
4. **Public-only & signed PR gate**: Before submitting to `bcgov/agent-marketplace`, search `config/marketplace.yaml`, strip any private IDs/endpoints/secrets, and run the publish script, which runs every marketplace CI check, on a signed branch (see [marketplace-submission-and-manifest.md](references/marketplace-submission-and-manifest.md)).

## Workflow

A conversion is three kinds of work. All three are required; a script run alone is not a finished conversion.

| Kind | Done by | Steps |
|---|---|---|
| Deterministic | Scripts: restructure, flatten, format, run the checks | 4, and the gate in 5 |
| Judgement | The agent: read the source, write sections and capabilities, fix what the scripts cannot, such as long lines | 3 and 5 |
| Parity audit | `compare_outputs.py`: original and converted skill on the same input | 6, repeated after every script change |

1. **Identify source skill**: Ask the user which skill path to convert (e.g., `plugins/<plugin>/.apm/skills/<name>`).
2. **Recommend names**: Run `scripts/convert_skill.py --source <path> --recommend-names` and present recommended `bcgov/agent-marketplace` names plus optional `owner` and `tags`.
3. **Inventory and author (judgement step)**: Read every source file. List each capability (scripts, flags, templates, links, cross-skill and repo dependencies) and anything the target format drops. Write the missing sections, redactions and exclusions to `temp/converted-skills/<new-skillname>.overrides.yaml`; add an equivalent before excluding anything, and tell the user what cannot be preserved. For every file a script accepts, check the skill documents the format and ships a fictional example and a validator; if not, offer to add them to the source. Renaming identifiers is not enough: rewrite documents that describe a real environment (`replace_files`).
4. **Convert**: Run `scripts/convert_skill.py --source <path> --name <new-skillname> [--owner <team>] [--tags <t1,t2>]`, writing to `temp/converted-skills/<new-skillname>/` (or `--output <dir>`).
5. **Refine & audit before copy**: Review any `TODO:` stubs or private IDs, then validate in `temp/converted-skills/<new-skillname>/` (`audit_marketplace_skill.py --require-manifest`, upstream `validate_skill.py --no-duplicates` and the upstream package scanner) then wrap or rewrite whatever lint cannot fix, **before** copying into `skills/community/<new-skillname>/` (`publish_to_marketplace.py --dry-run` runs this gate; `--replace` overwrites an earlier uncommitted copy). Fix findings in the source skill or the overrides file (see the conversion guide), since conversion regenerates the temp folder; then run the packaged tests and compare script outputs with the source. A passing gate does not prove parity.

6. **Prove parity before publishing**: Run `scripts/compare_outputs.py` for each script that writes output, using the same input for source and converted copies. Ask the user for representative input, keep real outputs under `temp/`, and report what was not exercised. Any `DIFF` must be fixed or explained. Repeat this after every change to a converted script, including formatting; see [Judgement and Output Parity](references/marketplace-submission-and-manifest.md#judgement-and-output-parity).
7. **Draft the pull request**: Fill [pull-request.md.template](assets/templates/pull-request.md.template) after publishing, keeping every checklist box and ticking only those with evidence (see [PR checklist evidence](references/marketplace-submission-and-manifest.md#pr-checklist-evidence)).

## Quick start

Needs Python 3.10+, the packages in [requirements.txt](requirements.txt) (`pip install -r requirements.txt`), `git`, `uv` and a local `bcgov/agent-marketplace` clone (`AGENT_MARKETPLACE_REPO` or `--marketplace-repo`).

```bash
python scripts/convert_skill.py --source plugins/dev-utils/.apm/skills/syncing-repos --recommend-names
python scripts/convert_skill.py --source plugins/dev-utils/.apm/skills/syncing-repos --name syncing-repos --owner platform --tags git,apm
python scripts/audit_marketplace_skill.py --require-manifest temp/converted-skills/syncing-repos
python scripts/publish_to_marketplace.py --source <source-skill-path> --branch feat/<new-skillname> --dry-run
```

## Verification

- One step after copying: `python scripts/verify_skill.py --marketplace-repo <clone> --name <new-skillname> --overrides <overrides>` (add `--with <package>` for example runs) must end with `ALL CHECKS PASSED`; give the user the commit commands and PR description it prints. For checks specific to one skill, write a scratch script under `temp/` ([guidance](references/marketplace-submission-and-manifest.md#skill-specific-checks)).
- `python -m pytest scripts/test_convert_skill.py` passes after changing the converter.
- Resolve or justify every `REVIEW:` line (possible internal identifiers) before publishing.
- `python scripts/audit_marketplace_skill.py --require-manifest temp/converted-skills/<new-skillname>` exits `0` with no errors.
- Publishing must end with every CI step marked `PASS` (or `python scripts/audit_marketplace_skill.py --require-manifest --marketplace-repo <agent-marketplace-path> <skill-path>`). A partial run is not verification; never tick a PR checklist box for a check that did not run.
- Format or lint findings left in converted scripts, and undeclared tools or hosts, block publication. Fix them in the source or through the overrides file (`replace_files`, `capabilities`).
- Commit all generated files; CI rejects drift in `catalog`, `docs` and `.github/CODEOWNERS`.

## References

- [overrides.yaml.template](assets/templates/overrides.yaml.template) — Starting point for per-skill judgement calls (`--overrides`).
- [marketplace-conversion-guide.md](references/marketplace-conversion-guide.md) — Spec diff, naming rules, frontmatter/section mapping, and resource flattening.
- [marketplace-submission-and-manifest.md](references/marketplace-submission-and-manifest.md) — `bcgov-extension.yaml` schema, CI checks, judgement and parity steps, PR evidence, specialty owners, and federated candidates.
- [marketplace-SKILL.md.jinja](assets/templates/marketplace-SKILL.md.jinja) — Jinja2 template matching `bcgov/agent-marketplace/spec/SKILL_SPEC.md`.
- [bcgov-extension.yaml.jinja](assets/templates/bcgov-extension.yaml.jinja) — Jinja2 template matching `schemas/bcgov-extension-v1alpha1.schema.json`.
