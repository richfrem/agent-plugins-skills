# Syncing Repos — Operations Index

All supported Git, APM, non-APM, cleanup, and diagnostic operations in `syncing-repos`, keyed to `~/.config/syncing-repos/repos-manifest.json`.

## 1. Manifest Operations (`list` / `add` / `remove`)

| Operation | Trigger / Command | Behavior |
|---|---|---|
| **List tracked repos table** | `list` or `python scripts/show_manifest.py` | Renders a Markdown table showing `Mode` (`apm`, `git-only`, `fork`, `disabled`), `APM Scope` (`global`, `local`, `—`), `Targets`, `Branch`, `Last Synced`, and `Path`. |
| **Add repo** | `add <repo-path>` | Appends entry to `~/.config/syncing-repos/repos-manifest.json` using `assets/repos-manifest.template.json` fields. |
| **Remove repo (+ optional local delete)** | `remove: <name1>, <name2>` | Removes entries from manifest; asks separately for explicit confirmation before deleting local clone folders on disk. |

## 2. Git Sync Operations

| Sync Type | Applies When | Behavior | Reference |
|---|---|---|---|
| **All enabled repos** | Default `sync` (Option 1 or 2) | `git checkout <branch> && git pull --ff-only origin <branch>` for every `enabled: true` repo. | [git-sync-best-practices.md](git-sync-best-practices.md) |
| **Single named repo** | `sync <repo>` or Option `3a` | Syncs only the named repo; if dirty, pauses and offers stash/compare instead of silently skipping. | [cleanup-guide.md](cleanup-guide.md) |
| **Fork sync** | `is_fork: true` | Fetches `upstream`, fast-forwards `main` from `upstream/main` (or rebases custom branch on `upstream/main`). | [git-sync-best-practices.md](git-sync-best-practices.md) |
| **Dirty tree recovery** | `git status --porcelain` non-empty | Stashes (`stash push -u`), pulls `main`, compares `stash show -p`, asks before `pop` or `drop`. | [cleanup-guide.md](cleanup-guide.md) |

## 3. APM & Non-APM Package Operations

| Package Type | Applies When | Behavior | Reference |
|---|---|---|---|
| **Non-APM repo / user** | `apm_install: false` or `apm` CLI absent | Skips APM steps cleanly; git-only sync + optional `scan_installed_assets.py` audit. | [sync-interview.md](sync-interview.md) |
| **Global APM (`apm_scope: "global"`)** | `apm_install: true` & plugin pending in `sync_state.py` (changed since its install and files differ from installed) | Installs only the pending plugins (or the root package) with `--global --target "$TARGETS" --force`; records the install per plugin. Skipped if `apm_scope` is unset or the plugin has no recorded install (needs `--allow-first-run`). | [apm-install-guide.md](apm-install-guide.md) |
| **Project-local APM (`apm_scope: "local"`)** | `apm_install: true` & `"apm_scope": "local"` | Runs `apm install --target "$TARGETS" --force` inside `$REPO_PATH` (no `--global`). | [apm-install-guide.md](apm-install-guide.md) |
| **Single plugin (`3b`)** | Multi-plugin repo (`plugins/<name>`) | Runs `apm install "$REPO_PATH/plugins/<plugin>" ... --force`; records only that plugin as installed. | [apm-install-guide.md](apm-install-guide.md#install-one-plugin) |
| **Force-reinstall all (`3c`)** | Option `3c` | Re-runs APM install for all `apm_install: true` repos even when nothing changed. Slow (2-3 min per plugin): only on explicit request. | [sync-interview.md](sync-interview.md) |
| **Remove global/local package** | Removing a package | Runs `apm uninstall [--global] <pkg>` + `apm prune [--global]` and verifies `~/.apm/apm.yml` + `apm.lock.yaml` no longer declare it. | [cleanup-guide.md](cleanup-guide.md) |

## 4. Tree Reconciliation, Scanning & Harness Cleanup

| Operation | Tool / Guide | Behavior |
|---|---|---|
| **Moved/restructured folders** | `scripts/reconcile_tree.py` | Dry-run by default (`--execute` after `"yes"`); protects `.venv`, `.env`, `context`, protected descendants, and nested `.git`. |
| **Global + local asset advisor** | `scripts/scan_installed_assets.py` | Read-only Windows/macOS scan of skills, agents, workflows, commands, and hooks; flags backups, unbacked globals, and local shadowing. |
| **Full global/local reset** | [cleanup-guide.md](cleanup-guide.md) Section 4 | Type 6 Recap Confirmation with explicit warnings; preserves `.system` built-ins and `git ls-files` tracked assets. |
| **Two-layer simulation test** | [simulation-test-protocol.md](simulation-test-protocol.md) | `flash_lite` dry-run interview/prose check + `pytest` (`test_sync_paths_simulation.py`). |
