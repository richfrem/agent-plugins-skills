# `bcgov/agent-marketplace` Manifest & PR Submission Guide

Reference for packaging, manifesting, verifying, and submitting skills (and other assets) to `bcgov/agent-marketplace`.

## Contents

- [Hosted Package Layout](#hosted-package-layout)
- [`bcgov-extension.yaml` Contract](#bcgov-extensionyaml-contract)
- [Pre-Authoring & Public-Content Rules](#pre-authoring--public-content-rules)
- [Verify and Submit](#verify-and-submit)
- [Judgement and Output Parity](#judgement-and-output-parity)
- [Running the Checks by Hand](#running-the-checks-by-hand)
- [Windows Notes](#windows-notes)
- [Specialty Owners & Federated Candidates](#specialty-owners--federated-candidates)

---

## Hosted Package Layout

Every hosted package has a type-specific content file and a common `bcgov-extension.yaml` manifest:

```text
skills/<bucket>/<name>/SKILL.md
prompts/<bucket>/<name>/prompt.prompt.md
instructions/<bucket>/<name>/instructions.instructions.md
agents/<bucket>/<name>/agent.agent.md
<type>/<bucket>/<name>/bcgov-extension.yaml
```

For skills, `skills/community/<name>/` is the default community bucket, with optional flat (1-level-deep) resource folders:

```text
skills/<bucket>/<name>/
├── SKILL.md
├── bcgov-extension.yaml
├── scripts/       # optional, flat files only
├── references/    # optional, flat files only
└── assets/        # optional, flat files only
```

See `spec/ASSET_SPEC.md` for all asset types and `spec/SKILL_SPEC.md` for the skill contract.

---

## `bcgov-extension.yaml` Contract

All package manifests must follow `schemas/bcgov-extension-v1alpha1.schema.json`:
- `schema-version`: `bcgov-extension/v1alpha1`
- `id`: `bcgov-public/<name>` (kebab-case matching folder `<name>`)
- `display-name`: 1-80 chars
- `summary`: 1-280 chars
- `publisher`: `Province of British Columbia`
- `maintainers`: non-empty list of `@github-handle` (or `@org/team`)
- `support`: `https://...` URL (e.g., `https://github.com/bcgov/agent-marketplace/issues`)
- `license`: `Apache-2.0`
- `lifecycle`: `active` | `quarantined` | `removed`
- `prerequisites`: list of strings (`<= 160` chars each)
- `capabilities`: `filesystem` (`read`, `write`), `network`, `commands`, `environment-variables`, `secret-names`, `data-classes` (`PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `RESTRICTED`)
- **Authors must not add review fields** (human review fields are generated/controlled separately).

---

## Pre-Authoring & Public-Content Rules

1. **Search first**: Search the BC Gov catalog and all approved discovery sources in `config/marketplace.yaml`. Prefer upstream contribution when no BC Gov-specific policy or workflow gap exists.
2. **Public resources only**: Only include explicitly selected public resources. Never publish credentials, personal information, private endpoints, internal subscription/license-plate IDs, or sensitive operational data.
3. **Signed commits on an in-repo branch**: Fork PRs fail closed; the author must be a member of the GitHub `bcgov` organization and push signed commits to a branch in `bcgov/agent-marketplace`.

---

## Verify and Submit

The publish script runs the checks of marketplace CI (`.github/workflows/pr.yml`) and reports each one.
If that workflow changes, update `CI_STEPS` in `scripts/audit_marketplace_skill.py`.

| Check | Command, run in the marketplace clone |
|---|---|
| Catalog generation | `uv run python scripts/marketplace.py generate` |
| Documentation build | `bash docs/build.sh` |
| Format | `uv run ruff format --check .` |
| Lint | `uv run ruff check .` |
| Tests | `uv run pytest -q tests/` |
| Skill spec | `uv run python scripts/validate_skill.py --all` |
| Security policy | `uv run python scripts/marketplace.py check` |
| Marketplace records | `uv run python scripts/marketplace.py validate` |

- CI also rejects uncommitted differences in `catalog`, `docs` and `.github/CODEOWNERS`; commit them.
- `make verify` is not the same: it stops at the first failure and omits the security policy and drift checks.
- Format and lint cover the whole repository, so one contributed script with findings fails the pull request.
  The marketplace uses 2-space indentation and an 88-character line limit.
- Tests that already fail before the package is copied are reported and do not fail the local run.
- Earlier runs of validators alone are not evidence for these checks.

### PR checklist evidence

Draft the pull request from [pull-request.md.template](../assets/templates/pull-request.md.template), a copy of the
marketplace's PR template; if the clone's `.github` template differs, the clone wins. Fill every section, keep
all checklist boxes, and tick only those with the evidence below. Give the user the draft; do not open the PR
unless asked.

| Checklist box | Evidence needed before ticking |
|---|---|
| Followed `SKILL_SPEC.md` | Skill spec check passed |
| Declared every material capability | Commands, network hosts, filesystem and data class match what the scripts do |
| Updated `SKILL.md` | Content matches current behaviour |
| `make verify` passed | The author ran it and it exited 0 |
| No secrets committed | Scanner passed and the author reviewed the diff |
| Reviewed head revision and digest | Only after CI has run on the pull request |

## Judgement and Output Parity

Conversion is not fully deterministic. The scripts move files and detect problems; an agent must resolve them
and show that behaviour is unchanged.

| Finding | Agent's task |
|---|---|
| Lines still too long, or other lint findings | Rewrite them without changing behaviour; ruff cannot fix these |
| Undeclared tool or host | Read the scripts and write the true `capabilities` in the overrides file |
| Missing sections, internal identifiers | Author replacements through the overrides file |

- Make fixes in the overrides file (`replace_files`, `capabilities`) or, with the user's agreement, in the source
  skill. Conversion regenerates the output folder, so direct edits there are lost.
- Every change to a converted script, including automatic formatting, requires a new parity run: run the packaged
  tests, then `scripts/compare_outputs.py` for each script that writes output, with the same input for source and
  converted copies. Fix or explain every `DIFF`.
- Run every script, including each flag the conversion added; an added flag has no source output to compare with.
- A replacement that inserts code needs a `file` key naming the one script it belongs to.
- Prefer fixing a script in the source skill over injecting code through a replacement.
- When wrapping long lines, confirm code and string values are unchanged (compare the parsed syntax trees).
- A whole script saved under `replace_files` hides later source changes. After editing the source, remove the
  entry, convert, redo the wrapping and save the copy again.
- After changing the overrides, search the converted package for the source's own internal names. The
  identifier warnings do not know them.
- Report what was not exercised, such as live commands that need credentials. Passing checks do not prove parity.

The gate validates package shape, metadata, deterministic security policy, generated catalog parity, command contracts, and docs without executing contributed package scripts.

A review-ready PR includes:
- Upstream-search evidence and the BC Gov-specific gap
- Source provenance and license
- Public file inventory and semantic changes
- Structured capabilities and scanner findings
- Generated catalog changes
- The exact signed head revision

`CODEOWNERS` and package maintainers review that exact revision; changed bytes or capabilities invalidate prior evidence. Human reviewers and protected-branch CI alone decide publication.

---

### Commit and push

Stage the package **and** the files `generate` rewrote; a skill committed without its catalog entry is out of step with the generated catalog:

```bash
git diff --stat   # expect only this skill's entries; otherwise check the branch is current
git add skills/community/<name> catalog docs/_generated docs/assets/catalog.json
git commit -S -m "feat(skills): add <name> community skill"
git push -u origin <branch>
```

`-S` signs the commit. If signing is not set up, SSH signing is the shortest route:

```bash
git config gpg.format ssh
git config user.signingkey ~/.ssh/<key>.pub
```

Add that public key on GitHub as a **Signing Key** (separate from an authentication key), and use a commit email verified on the account.

### Before you start and before you push

- **Push access:** `bcgov` membership is not enough. Check `gh api repos/bcgov/agent-marketplace --jq .permissions.push`; if `false`, request access in a repository issue. Fork PRs fail closed.
- **Review:** while `auto-publish` is `false`, a passing community PR is held for a maintainer.
- **Capabilities:** the manifest template is only a starting point. Declare external CLIs, hosts, file access and the data class under `capabilities` in the overrides file; the scanner does not catch omissions.
- **Overlap:** read existing skills on the same topic, refer to them, and flag contradicting guidance.
- **Accuracy:** check technical claims against official documentation, and exercise live paths on the target OS (on Windows, `.cmd` CLIs need `shutil.which`).
- **Signature check:** `git cat-file commit HEAD | grep "BEGIN .* SIGNATURE"`. `%G?` shows `N` for SSH signatures unless `gpg.ssh.allowedSignersFile` is set.

## Specialty Owners & Federated Candidates

- **Specialty owners**: Declared in `config/specialties.yaml` (not `config/marketplace.yaml`). To onboard a specialty, submit an admin-reviewed PR adding its `id`, display name, owner team, description, `owning-team` review rule, and display flair, then run `make generate` to commit `.github/CODEOWNERS`.
- **Single-member teams**: Permitted; if its sole member authors a change to owned paths, an admin may use the PR-only review bypass after recording the author, sole ownership, and merging admin on the PR.
- **Security policy ownership**: Security alone owns `config/security-policy.yaml` and `tests/security-policy/` (blocking-rule additions require blocking and benign tests).
- **Federated candidates**: Third-party candidates use the issue intake path (`federated-candidate.yml`), not a branch, and must specify an approved discovery source, canonical HTTPS GitHub repo, full commit SHA, package path, and capability evidence.

## Running the Checks by Hand

Use `scripts/verify_skill.py` for all of the below in one step; the commands are here to diagnose a failure.

After a full pass it prints the signed-commit commands, the PR title and a filled PR description, also saved as
`<name>.pr.md` beside the overrides file. Give these to the user to paste. Fill the `TODO` sections from your own
evidence first; leave boxes unticked unless confirmed. Never run the signing commands.

### Skill-specific checks

When a skill needs a check the script does not cover (live-output comparison, unusual inputs, a long manual
sequence), write a scratch script for that skill from the commands in this file. Keep it under `temp/` beside the
overrides, never inside the converter or the published package, and give the user one command to run. Move it
into the converter only if it applies to any skill.

Add to the overrides file so the script can run the examples and look for leaked names:

```yaml
internal_names: [<names that must never be published>]
smoke_tests:   # script path in the package, then its arguments; {skill} and {out} are filled in
  - scripts/<script>.py --input {skill}/assets/<fictional-example>.json --out-dir {out}
```

All commands run in the marketplace clone. Run them one at a time so one failure does not hide the next.

The skill only (quick feedback; not enough to tick the `make verify` box):

```powershell
$S = "skills/community/<name>"
uv run python scripts/validate_skill.py "$S/SKILL.md"
uv run ruff format --check $S
uv run ruff check $S
uv run python -B -m pytest -q -p no:cacheprovider "$S/scripts"
```

Then run each packaged script on the fictional example in `assets/`, writing outside the repository.
Marketplace CI does not run a package's own tests or scripts, so this is the only check that they work.

The whole repository (what a pull request must pass):

```powershell
uv run ruff format --check .
uv run ruff check .
uv run yamllint .github/workflows
uv run pytest -q tests/
uv run python scripts/validate_skill.py --all
uv run python scripts/marketplace.py validate
uv run python scripts/marketplace.py check
uv run python scripts/marketplace.py generate
bash docs/build.sh
git status --short
```

`yamllint` and `validate` print nothing on success. `check` may list advisory findings for other packages;
only blocking findings fail.

## Windows Notes

- PowerShell resolves `bash` to WSL. For manual runs, first run
  `$env:Path = "C:\Program Files\Git\bin;$env:Path"`; the publish script finds Git's bash itself.
- Set `$env:PYTHONUTF8 = "1"`.
- Some marketplace tests fail on Windows without any change (seen: a path-separator assertion and the
  executable-bit fixture). Confirm they also fail without the package. `make verify` stops at them, so leave
  that box unticked and name the failing tests under "Notes for reviewers".
- The publish script runs the test suite twice and prints a `RUN` line before each step.

