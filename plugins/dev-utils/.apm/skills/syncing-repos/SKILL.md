---
name: syncing-repos
plugin: dev-utils
description: >-
  Manages a local repository manifest (~/.config/syncing-repos/repos-manifest.json)
  to fast-forward sync APM and non-APM git repos, optionally run APM installs,
  reconcile stale moved folders without touching gitignored files, and scan/advise
  on global and project-local skills, agents, workflows, commands, and hooks via a
  guided intake interview. Use when syncing, adding, removing, listing, cleaning
  up, or auditing managed repositories and installed AI harness assets.
argument-hint: "[sync|add|remove|list] [repo-path]"
allowed-tools: Bash, Read, Write, Edit
---

# Syncing Repos (`syncing-repos`)

Keeps a curated manifest of local git repositories up to date (`git checkout main && git pull --ff-only origin main`) and optionally runs `apm install` for repos that distribute agent skills or plugins.

## Contents

[Quick start](#quick-start) · [Constraints](#constraints) · [Modes](#modes) · [Workflow](#workflow) · [Verification](#verification) · [References](#references)

## Quick start

Use `list` to inspect the manifest, `sync` for the guided menu, or name one repository to target its configured branch.

To reinstall one plugin only, follow [Install one plugin](references/apm-install-guide.md#install-one-plugin).

## Constraints

1. **Fast-forward only**: NEVER force-pull, rebase, or merge during sync; use `git pull --ff-only origin <branch>` and stop on dirty working trees or diverged branches.
2. **Manifest-driven**: Store the user's local repo list in `~/.config/syncing-repos/repos-manifest.json` (user-level, outside project repos and APM skill folders so one manifest is shared across all workspaces and harnesses). If missing, create `~/.config/syncing-repos/` and copy `assets/repos-manifest.template.json` to `~/.config/syncing-repos/repos-manifest.json`. Never hardcode repo lists in instructions.
3. **Install only what changed**: After a pull, run `apm install` only for plugins/packages whose folder changed since their recorded install (`scripts/sync_state.py pending` / `scripts/install_pending.py`). Pending global plugins with the same targets go into ONE `apm install`; NEVER loop over plugins. Reinstall everything only when asked, with `install_pending.py --clean`: it also removes old skill names and files APM deployed. Make no APM backups. On Windows use `python`, not `python3`.
4. **APM-aware**: When `apm_install` is `true`, read the repo's `INSTALL.md` (if present) or `apm.yml` before running `apm install`; refer to `packaging-with-apm` for APM CLI details.

## Modes

| Mode | Use when | Action |
|---|---|---|
| `sync` | Refresh all (or one) managed repos | Checkout `main`, `pull --ff-only`, and run APM install if `apm_install: true` |
| `plugin` | Install or reinstall one plugin | Follow [Install one plugin](references/apm-install-guide.md#install-one-plugin); no full sync |
| `add` | Register a new local repo | Append entry to `~/.config/syncing-repos/repos-manifest.json` with `name`, `github_url`, `path`, `branch`, `apm_install` |
| `remove` | Stop managing a repo | Remove matching entries from `~/.config/syncing-repos/repos-manifest.json`, and ask before deleting local clones on disk |
| `list` | Show managed repos | Run `python scripts/show_manifest.py` to render `~/.config/syncing-repos/repos-manifest.json` as a table (sync-only vs APM, global vs local scope, targets) |

## Workflow

1. **Read manifest**: Load `~/.config/syncing-repos/repos-manifest.json`. If missing or empty/template-only, run **Step 0: First-Time Manifest Setup** in [sync-interview.md](references/sync-interview.md) to discover and register the user's repos into `~/.config/syncing-repos/repos-manifest.json`.
2. **Sync interview** (in `sync` mode, unless the user already specified exact scope):
   Follow [sync-interview.md](references/sync-interview.md) (**ask one question per turn**): introduce `syncing-repos` with the manifest summary (`scripts/show_manifest.py`) and confirm **Step 1 Main Intent**, then ask **Step 2 Scope**, **Step 3 APM/Cleanup**, and **Step 4 Recap Gate** one turn at a time.
3. **Sync each repo** (when pulling):
   - If `path` is missing on disk, ask the user for the new local path (or remove it) and update `~/.config/syncing-repos/repos-manifest.json`.
   - Check `git remote get-url origin`; if it differs from `github_url` (e.g., moved from `richfrem/` to `bcgov/` or `bcgov-c/`), update `github_url` in the manifest.
   - Verify clean working tree (`git status --porcelain`). If dirty: in batch sync, skip and report; for an explicitly targeted single repo, pause and offer the stash/compare flow per [cleanup-guide.md](references/cleanup-guide.md).
   - Run `git checkout main && git pull --ff-only origin main` (or configured `branch`).
   - If `apm_install` is `true`, track and install per plugin using `scripts/sync_state.py` (state in `~/.config/syncing-repos/sync-state.json`): `python scripts/sync_repos.py --install` pulls every repo, refreshes state, then installs the changed plugins together and flags any whose installed skills are still old (`OLD VERSION STILL INSTALLED`; offer `--clean`). The first run has no recorded installs: it skips them and asks, so run `scripts/install_pending.py --dry-run` first. See [apm-install-guide.md](references/apm-install-guide.md#sync-state-per-plugin-install-tracking).
4. **Report & cleanup**: Summarize per-repo status (updated, already up to date, skipped/dirty, APM installed), preview stale moved directories on synced repos with `scripts/reconcile_tree.py` if selected, recommend `AGENTS.md`/`INSTALL.md` updates if an `apm_install: true` repo lacks APM/commit-cycle guidance, and list any merged/`: gone]` local branches (asking before deleting).

## Verification

Run the [path simulations and structural audit](references/simulation-test-protocol.md) after changes.

## References

- [Architecture](references/architecture.md) — Configuration contracts, execution paths, helper boundaries, and verification coverage.

- [assets/repos-manifest.template.json](assets/repos-manifest.template.json) — Template for `~/.config/syncing-repos/repos-manifest.json`.
- [assets/global-rules.template.json](assets/global-rules.template.json) — Default `global` vs. `project_scoped` rules template (override at `~/.config/syncing-repos/global-rules.json`).
- [assets/cleanup-policy.template.json](assets/cleanup-policy.template.json) — Default `protected_paths` and `disposable_caches` policy for `scripts/reconcile_tree.py`.
- [scripts/install_global_rules.py](scripts/install_global_rules.py) — Cross-platform (macOS/Windows/Linux) installer for configured global rules (`--dry-run`, `--dest`, `--global`, `--config`).
- [scripts/reconcile_tree.py](scripts/reconcile_tree.py) — Dry-run/execute tree reconciliation against `origin/<branch>` preserving gitignored paths.
- [scripts/scan_installed_assets.py](scripts/scan_installed_assets.py) — Cross-platform (Windows/macOS) read-only scanner & advisor for skills, agents, workflows, commands, and hooks across global and project-local harness folders.
- [scripts/show_manifest.py](scripts/show_manifest.py) — Render `~/.config/syncing-repos/repos-manifest.json` as a Markdown table (`apm-global`, `apm-local`, `git-only`, `disabled`).
- [references/operations-index.md](references/operations-index.md) — Complete index of all supported Git, APM, non-APM, cleanup, and diagnostic operations.
- [references/sync-interview.md](references/sync-interview.md) — Guided HITL intake menu covering full sync, single repo/plugin, tree cleanup, advisor scan, and gated reset.
- [references/git-sync-best-practices.md](references/git-sync-best-practices.md) — Safe multi-repo git sync checklist (`fetch --prune`, `--ff-only`, dirty/detached checks).
- [references/apm-install-guide.md](references/apm-install-guide.md) — Reading `INSTALL.md` / `apm.yml`, running `apm install`, and using `apm update` safely for remote refs.
- [references/global-rules.md](references/global-rules.md) — Canonical `global` vs. `project_scoped` rules config (`~/.config/syncing-repos/global-rules.json`) and cross-platform installation.
- [references/cleanup-guide.md](references/cleanup-guide.md) — Handling dirty repos, moved folders, and stale global/local skills & hooks.
- [references/syncing-repos-workflow.mmd](references/syncing-repos-workflow.mmd) — End-to-end Mermaid workflow diagram covering manifest JSON, sync interview, APM install, tree reconciliation, and harness cleanup.
- [references/simulation-test-protocol.md](references/simulation-test-protocol.md) — Cheap-subagent (`flash_lite`) dry-run simulation protocol for testing interview structure and instruction clarity.
