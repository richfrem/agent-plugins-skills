# APM Install Guide for Synced Repos

## Contents

- [Install rules and patterns](#install-rules-and-patterns) • [Refreshing refs with `apm update`](#refreshing-refs-with-apm-update) • [Install one plugin](#install-one-plugin) • [Clean install (global)](#clean-install-global) • [Sync state](#sync-state-per-plugin-install-tracking)

## Install rules and patterns

**Manifest authority:** `~/.config/syncing-repos/repos-manifest.json` controls which repos have `"apm_install": true`, their `"apm_scope"` (`"global"` vs `"local"`), and `"apm_targets"`. Remind the user of this file location when starting an install or cleanup pass.

> **Non-APM repos & users:** Not every repo or user uses APM. If `apm` is not installed on `PATH` or a repo has `"apm_install": false` (no `apm.yml`), skip APM steps cleanly and treat it as a standard git-only repo.

When a repo in `~/.config/syncing-repos/repos-manifest.json` has `"apm_install": true`:

1. **Read `install_doc` (e.g., `INSTALL.md`) first**:
   - Follow any repo-specific `apm install` command if documented.
   - Respect `apm_scope` (`"global"` vs `"local"`):
     - **`"global"`**: Pass `--global` so packages install to `~/.apm/` and are available across all workspaces. Must be set explicitly.
     - **`"local"`** (default when `apm_scope` is missing): Run `apm install` from inside `$REPO_PATH` **without** `--global` so packages install into the project's `.agents/`, `.claude/`, `.codex/`, etc.
     - **One scope only**: Never install the same package both globally and locally in a project.
   - Use `apm_targets` (falling back to `default_apm_targets`, e.g., `claude,copilot,agy,codex`), joined with commas for `--target`.

2. **Common installation patterns**:
   - **Multi-plugin repo** (`plugins/*/apm.yml` exists): **install ONLY plugins whose folder changed since their recorded install**, with `python scripts/install_pending.py`. It passes all pending global plugins that share targets to one `apm install`, because APM repeats its slow end-of-run processing on every run. Manual fallback: list every pending plugin in one command (from `sync_state.py pending`, never one command per plugin), always as **absolute** paths, since a relative `owner/repo/...` path is read as GitHub shorthand and fails:
     ```bash
     apm install "$REPO_PATH/plugins/<a>" "$REPO_PATH/plugins/<b>" --global --target "$TARGETS" --force
     ```
   - **Single-plugin in a multi-plugin repo** (Option `3b`):
     ```bash
     apm install "$REPO_PATH/plugins/<plugin>" --global --target "$TARGETS" --force
     ```
     (Omit `--global` and run inside `$REPO_PATH` when `"apm_scope": "local"`; record only that plugin as installed (`sync_state.py mark-installed REPO PLUGIN`). Always pass an absolute path.)
   - **Single-package repo** (root `apm.yml`, `.apm/`, or `SKILL.md` with no `plugins/*/apm.yml`):
     ```bash
     apm install --global "$REPO_PATH" --target "$TARGETS" --force
     ```
   - **Project-local repo** (`"apm_scope": "local"`):
     ```bash
     (cd "$REPO_PATH" && apm install --target "$TARGETS" --force)
     ```

3. **APM CLI rules** (from `packaging-with-apm`):
   - **Comma-separated `--target`**: Never repeat `--target` (only the last flag is kept).
   - **Windows**: Add `--parallel-downloads 0` to avoid staging rename locks.
   - **Updating existing installs**: Include `--force` to overwrite prior skill files.
   - **Never edit deployed files** in harness folders; always change the source and reinstall.
   - **Reference**: See `packaging-with-apm` for full APM CLI options, `apm compile`, and troubleshooting.

4. **Commit & Reinstall Cycle + Repo Guidance Check**:
   - After editing or adding skills in any `apm_install: true` repo: commit on a branch → PR → merge → `git checkout main && git pull --ff-only` → re-run `apm install` per `apm_scope` and `apm_targets`.
   - If the repo restructured, renamed, or removed skills/hooks, review stale skill/hook entries and confirm any prune operation per [cleanup-guide.md](cleanup-guide.md).
   - When syncing an `apm_install: true` repo, check whether its `AGENTS.md` and `INSTALL.md` document this cycle and the repo's `apm_scope` / `apm_targets`; if missing or outdated, recommend those updates to the user.

## Refreshing refs with `apm update`

`apm update` (vs. `apm install`) re-resolves upstream constraints/refs instead of strictly following the lockfile. It does **not** pull local git clones or sync non-APM repos—keep using `sync_repos.py` for git repos.

| Scenario | Command |
|---|---|
| Preview remote ref changes first | `apm update --global --dry-run` (or omit `--global` for local project scope) |
| Update one package only (lowest risk) | `apm update <package> --global --target "$TARGETS"` |
| Refresh all global deps non-interactively | `apm update --global -y --target "$TARGETS"` |
| Restore an empty `apm_modules/` cache | `apm update` (uses locked refs when `apm.yml` and lockfile match) |
| Deterministic CI / no upstream drift | `apm install --frozen` (never run `apm update` in standard CI builds) |

**Best practices:**
- **Always `--dry-run` first**: inspect the change plan (added/updated/removed) before writing.
- **Scope updates**: pass specific `[PACKAGES]...` when testing a single plugin rather than refreshing everything.
- **Keep `--yes` deliberate**: default consent prompt declines ref changes; pass `-y`/`--yes` only in intentional automation.
- **Pin tags, not floating branches**: prefer annotated tags/refs (e.g., `#stable` or `#v2.0.0`) in `apm.yml`; `apm update` advances pins deliberately and rewrites full-SHA annotations. Always commit both `apm.yml` and `apm.lock.yaml`.
- **Re-compile if needed**: run `apm compile` explicitly when your repo relies on generated aggregate context files.
- **Record local clone installs**: after updating a plugin sourced from a tracked local clone, run `python3 scripts/sync_state.py refresh --repo <repo>` and `mark-installed <repo> <plugin>` so `sync-state.json` stays current.

## Install one plugin

Use this when the user names one plugin. Do not sync or reinstall the rest. If the repo has an `INSTALL.md`, its commands win.

1. Bring the clone up to date: `git checkout main && git pull --ff-only origin main`.
2. Check how it is installed now: `apm deps list --global`, and its exact entry in `~/.apm/apm.yml`. Reuse that source, path style and scope. The same plugin from both GitHub and a clone, or both global and local, is installed twice.
3. Install it:

   | Case | Command |
   |---|---|
   | macOS / Linux, from a clone | `apm install "$REPO_PATH/plugins/<plugin>" --global --target claude,copilot,agy,codex --force` |
   | Windows, from a clone | `apm install "$RepoPath\plugins\<plugin>" --global --target claude,copilot,agy,codex --force --parallel-downloads 0` |
   | No clone, from GitHub | `apm install <owner>/<repo>/plugins/<plugin> --global --target claude,copilot,agy,codex` |
   | From GitHub, pinned | `apm install "<owner>/<repo>/plugins/<plugin>#<tag-or-commit>" --global --target claude,copilot,agy,codex` |
   | One project only | From the project root: `apm install <path-to-clone>/plugins/<plugin> --target claude,copilot,agy,codex` |
   | Several plugins | List every absolute path in **one** command |
   | Only some skills of a plugin | `packaging-with-apm`: `apm_consumer.py install --plugins <plugin> --checkout <clone> --global --skill <skill>` |
   | Preview | Add `--dry-run` |

   A global install from a clone needs an **absolute** path. For GitHub use the `owner/repo/plugins/<plugin>` shorthand, not an `https://` URL with extra path parts.
4. Check it: `apm deps list --global` shows the new version, and the installed skill folder matches the source (`diff -r`).
5. Record it, so the next sync does not repeat it. Repo and plugin are **two separate words**, not `repo/plugin`:

   ```bash
   python3 scripts/sync_state.py refresh --repo <repo>
   python3 scripts/sync_state.py mark-installed <repo> <plugin>
   ```

To remove one plugin: `apm uninstall <entry exactly as in apm.yml> --global`.

## Clean install (global)

`python scripts/install_pending.py --clean` (preview with `--dry-run`) rebuilds **every** package in `~/.apm/apm.yml`, not just the tracked repos. Offer it when the user asks for a clean install, when old skill names remain, when installs have become slow, or when a plugin is reported as `OLD VERSION STILL INSTALLED`. It:

1. Moves APM's lockfile and `apm_modules/` aside and installs everything in one run.
2. Deletes files the old lockfile says APM deployed and the new one does not. It keeps files APM never recorded and files edited since, and lists the edited ones as `KEPT`.
3. Deletes the old state, or puts it back if the install fails. No backup remains.
4. Compares the installed skills with the source and reports any that are still old.

Old versions can appear when a plugin also arrives as another package's GitHub dependency: the lockfile keeps that copy at an older commit. A clean install fetches it again, but only as new as what is pushed to GitHub.

## Sync state: per-plugin install tracking

`~/.config/syncing-repos/sync-state.json` is generated (never hand-edit; deleting it just makes everything pending). For each repo it records `head_commit`, `last_updated_at` (when a sync saw HEAD move), `previous_commit` and `last_synced_at`. For each APM plugin it records `last_changed_commit` / `last_changed_at` (newest commit touching that folder), `installed_content_commit` / `installed_at`, and `needs_install` (true when the two commits differ or it was never installed).

| Command | Does |
|---|---|
| `python scripts/sync_repos.py [--install] [--dry-run]` | Fast-forward all repos (dirty ones too; git refuses only if local edits would be overwritten, and that is reported), refresh state, optionally install what is pending |
| `python scripts/sync_state.py status [--pending-only]` | Table of repos/plugins, last change, last install |
| `python scripts/sync_state.py pending` | Tab-separated pending plugins for scripts |
| `python scripts/install_pending.py [--repo NAME] [--dry-run] [--allow-first-run]` | Install pending plugins together; a plugin whose installed skills match is recorded, a failed or still-old one stays pending. Always `--dry-run` first. Skips repos with no `apm_scope` and plugins with no recorded install unless `--allow-first-run` |
| `python scripts/install_pending.py --clean [--dry-run]` | Clean install of every global package; see above |
| `python scripts/sync_state.py refresh [--remote]` | Recompute state; `--remote` also asks `gh api` for each plugin's newest origin commit |
| `python scripts/sync_state.py mark-installed REPO [PLUGIN ...]` | Record an install done by hand |

**Git history is not proof of "changed".** When the recorded install commit differs from the plugin's last git change, `refresh` also compares the plugin's `.apm/skills/*` files byte for byte (ignoring line endings and installed-only generated files) with the installed skills (global: `~/.claude/skills`; local: the repo's `.claude`/`.github`/`.agents` skills). Identical content clears `needs_install` (`verified_by: content`), so installs done by hand are never repeated. The JSON records `content_matches_installed` and `content_checked_at`. Needs an explicit `apm_scope` to know where to look.

**Units follow what is really installed.** Global scope: units come from `~/.apm/apm.yml` (a plugin folder, the whole repo, or a remote source such as `bcgov/crow#stable`), so a sync never changes how something was installed. Local scope: one `apm install` from the repo root covers all its plugins, and every pending plugin of that repo is recorded together. **First run (no recorded install) no longer installs everything automatically**: `install_pending.py` skips those plugins and says how to proceed. Use `sync_state.py baseline REPO` / `mark-installed` for plugins already installed, or `--allow-first-run` to deliberately install all. Repos with no `apm_scope` are skipped until the scope is set. Always run `install_pending.py --dry-run` first and show the user the list.
