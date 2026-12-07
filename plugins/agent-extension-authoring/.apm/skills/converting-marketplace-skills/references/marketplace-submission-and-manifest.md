# `bcgov/agent-marketplace` Manifest & PR Submission Guide

Reference for packaging, manifesting, verifying, and submitting skills (and other assets) to `bcgov/agent-marketplace`.

## Contents

- [Hosted Package Layout](#hosted-package-layout)
- [`bcgov-extension.yaml` Contract](#bcgov-extensionyaml-contract)
- [Pre-Authoring & Public-Content Rules](#pre-authoring--public-content-rules)
- [Verify and Submit (`make generate` / `make verify`)](#verify-and-submit-make-generate--make-verify)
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

## Verify and Submit (`make generate` / `make verify`)

Run in the `bcgov/agent-marketplace` clone before opening a PR:

```bash
make generate
make verify
```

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
