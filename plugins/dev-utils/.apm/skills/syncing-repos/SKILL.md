---
name: syncing-repos
plugin: dev-utils
description: >-
  Manages a manifest of local git repositories, refreshing them via checkout
  main and fast-forward pull, and optionally running APM installs per each
  repo's INSTALL.md or apm.yml. Use when adding, removing, listing, or syncing
  managed repositories.
argument-hint: "[sync|add|remove|list] [repo-path]"
allowed-tools: Bash, Read, Write, Edit
---

# Syncing Repos (`syncing-repos`)

Keeps a curated manifest of local git repositories up to date (`git checkout main && git pull --ff-only origin main`) and optionally runs `apm install` for repos that distribute agent skills or plugins.

## Constraints

1. **Fast-forward only**: NEVER force-pull, rebase, or merge during sync; use `git pull --ff-only origin <branch>` and stop on dirty working trees or diverged branches.
2. **Manifest-driven**: Store the user's local repo list in `~/.config/syncing-repos/repos-manifest.json` (user-level, outside project repos and APM skill folders so one manifest is shared across all workspaces and harnesses). If missing, create `~/.config/syncing-repos/` and copy `assets/repos-manifest.template.json` to `~/.config/syncing-repos/repos-manifest.json`. Never hardcode repo lists in instructions.
3. **APM-aware**: When `apm_install` is `true`, read the repo's `INSTALL.md` (if present) or `apm.yml` before running `apm install`; refer to `packaging-with-apm` for APM CLI details.

## Modes

| Mode | Use when | Action |
|---|---|---|
| `sync` | Refresh all (or one) managed repos | Checkout `main`, `pull --ff-only`, and run APM install if `apm_install: true` |
| `add` | Register a new local repo | Append entry to `~/.config/syncing-repos/repos-manifest.json` with `name`, `github_url`, `path`, `branch`, `apm_install` |
| `remove` | Stop managing a repo | Remove matching entry from `~/.config/syncing-repos/repos-manifest.json` |
| `list` | Show managed repos | Read and display `~/.config/syncing-repos/repos-manifest.json` |

## Workflow

1. **Read manifest**: Load `~/.config/syncing-repos/repos-manifest.json`. If missing, `mkdir -p ~/.config/syncing-repos`, copy `assets/repos-manifest.template.json` to `~/.config/syncing-repos/repos-manifest.json`, and ask the user which repos to add.
2. **Sync each repo** (in `sync` mode):
   - If `path` is missing on disk, ask the user for the new local path (or remove it) and update `~/.config/syncing-repos/repos-manifest.json`.
   - Check `git remote get-url origin`; if it differs from `github_url` (e.g., moved from `richfrem/` to `bcgov/` or `bcgov-c/`), update `github_url` in the manifest.
   - Verify clean working tree (`git status --porcelain`). If dirty, skip and report.
   - Run `git checkout main && git pull --ff-only origin main` (or configured `branch`).
   - If `apm_install` is `true`, only run [apm-install-guide.md](references/apm-install-guide.md) when `HEAD` changed since `last_apm_installed_commit` (or it is empty), then update `last_synced_at` and `last_apm_installed_commit` in the manifest.
3. **Report & cleanup**: Summarize per-repo status (updated, already up to date, skipped/dirty, APM installed), recommend `AGENTS.md`/`INSTALL.md` updates if an `apm_install: true` repo lacks APM/commit-cycle guidance, and list any merged/`: gone]` local branches (asking before deleting).

## References

- [assets/repos-manifest.template.json](assets/repos-manifest.template.json) — Template for `~/.config/syncing-repos/repos-manifest.json`.
- [references/git-sync-best-practices.md](references/git-sync-best-practices.md) — Safe multi-repo git sync checklist (`fetch --prune`, `--ff-only`, dirty/detached checks).
- [references/apm-install-guide.md](references/apm-install-guide.md) — Reading `INSTALL.md` / `apm.yml` and running `apm install`.
- [references/cleanup-guide.md](references/cleanup-guide.md) — Handling dirty repos and auditing stale global skills.
