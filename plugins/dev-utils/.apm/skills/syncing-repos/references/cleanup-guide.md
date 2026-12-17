# Cleanup Guide (Dirty Repos & Stale Global Skills)

## 1. Dirty Repositories
When `syncing-repos` skips a repo due to uncommitted changes:
1. Inspect with `git -C <path> status -s` and `git -C <path> diff --stat`.
2. **Stash, sync, then compare**:
   - Stash uncommitted changes (`git -C <path> stash push -u -m "syncing-repos-wip"`).
   - Sync `main` (`git -C <path> checkout main && git -C <path> pull --ff-only origin main`).
   - Compare the stashed diff (`git -C <path> stash show -p`) against the updated `main` to check if the stashed changes are still valid/needed, and **ask the user** whether to re-apply (`git stash pop`) or drop (`git stash drop`).

## 2. Restructured `origin/main` (Stale Moved Directories)
When `origin/main` moves or deletes folders, `git pull --ff-only` removes tracked files but leaves old directories behind if they contain untracked files or caches (`__pycache__/`, `.DS_Store`, `.pytest_cache/`).
1. **Verify sync first**: Only run tree reconciliation after `git checkout main && git pull --ff-only origin main` succeeds (`HEAD == origin/main` with no dirty tracked files).
2. **Dry-run first**:
   ```bash
   python scripts/reconcile_tree.py --repo-path <path> --branch <branch> --policy assets/cleanup-policy.template.json --format text
   ```
   - Compares on-disk contents against `git ls-tree -r --name-only origin/<branch>` and `git ls-files --others --ignored --exclude-standard --directory`.
   - Protects gitignored paths (`.venv`, `.env`, `node_modules`, `context`, etc.) defined in [assets/cleanup-policy.template.json](../assets/cleanup-policy.template.json), while flagging untracked remnants and cache-only dead directories.
3. **Confirm before executing**: Present the dry-run plan to the user; only after explicit `"yes"`, run:
   ```bash
   python scripts/reconcile_tree.py --repo-path <path> --branch <branch> --policy assets/cleanup-policy.template.json --execute --format text
   ```

## 3. Stale Skills & Hooks Cleanup (Global & Project-Local)
**Global files APM installed:** use `python scripts/install_pending.py --clean` (preview with `--dry-run`). It removes old skill names and files APM recorded, and keeps everything else. Use the steps below for hooks, project-local files and skills APM never recorded.

When cleaning up old, moved, or unbacked skills/hooks in global harness folders (`~/.agents/skills/`, `~/.claude/skills/`, `~/.claude/settings.json`, `~/.gemini/`, `~/.copilot/`, `~/.codex/skills/`, Cowork) **or** project-local harness folders (`<repo>/.agents/`, `<repo>/.github/`, `<repo>/.claude/`, `<repo>/.codex/`, `<repo>/apm_modules/`):
1. **APM-managed (skip if `apm` is not installed or no repos use APM)**:
   - Global: inventory with `apm deps list --global`.
   - Project-local (`"apm_scope": "local"`): run `(cd "$REPO_PATH" && apm deps list)`.
   - Non-APM repos (`"apm_install": false` or manual `.claude/` / `.agents/` / `.github/` copies): use `scripts/scan_installed_assets.py` to inspect tracked vs. untracked assets without assuming APM.
2. **Moved/renamed skills & hooks**: After a repo restructures, `apm install --force` overwrites matching names but does not delete old skill folders or stale hook entries (e.g., in `.claude/settings.json` / `~/.claude/settings.json` or `.apm/hooks/hooks.json`). Before proposing a prune, compare installed skill/hook entries against `apm_install: true` repos in `~/.config/syncing-repos/repos-manifest.json`.
3. **Why deleted global skills reappear (especially on Windows)**:
   - Deleting folders in `~/.claude/skills/`, `~/.agents/skills/`, or `~/.apm/apm_modules/` does **not** remove the package from **`~/.apm/apm.yml`** or **`~/.apm/apm.lock.yaml`**. The next `apm install --global` re-installs every package still listed in `~/.apm/apm.yml`.
   - If `apm uninstall --global <pkg>` prints `Retained user-edited file ...` or fails on a Windows file lock, it **aborts** updating `~/.apm/apm.yml` and `apm.lock.yaml`, so the skills return on the next install.
   - **Fix:** Close any locking editor/terminal, remove the retained file(s) if safe, re-run `apm uninstall --global <pkg>` **one package at a time** (so a retained-file abort on one package doesn't block removing the rest from `~/.apm/apm.yml`), run `apm prune --global`, and inspect `~/.apm/apm.yml` for stale/non-existent local paths or duplicates so only your manifest's `apm_install: true` packages remain.
4. **List and ask**: Present any unbacked/stale skill folders or hook entries to the user and **ask before deleting**—never auto-delete, as some may be built-ins, repo-local custom skills, or external installs.

## 4. Full Global & Local Harness Reset (Interactive Confirmation Required)
> **WARNING — DESTRUCTIVE OPERATION:** Removing all user-installed skills and hooks wipes active agent capabilities across harnesses until you re-run `apm install`. **NEVER execute this without explicit interactive confirmation from the user.**

1. **Confirm intent & show warnings first**:
   - Explain exactly what will be removed vs. preserved:
     - **Global scope**: User-installed skills and hooks in `~/.claude/`, `~/.agents/`, `~/.gemini/`, `~/.copilot/`, `~/.codex/`, `~/.apm/`, and Cowork — **preserving SYSTEM/built-in skills and hooks** (e.g., `~/.codex/skills/.system`, harness built-in directories).
     - **Project-local scope**: Untracked APM/harness installs inside `<project>/<repo>/.agents/`, `.github/`, `.claude/`, `.codex/`, and `apm_modules/` — **preserving git-tracked files** (`git ls-files`) unless explicitly confirmed.
   - Ask the user to confirm: (a) **global only**, **local only**, or **both**; and (b) which specific paths from the dry-run inventory to delete.
2. **Dry-run inventory before any deletion**:
   - Run `python scripts/scan_installed_assets.py --format json` (cross-platform Windows/macOS; auto-discovers `~/Projects`, `~/repos`, `~/Documents/GitHub`, etc., or pass `--projects-root <dir>`) to inspect all global and project-local skills, agents, workflows, commands, and hooks alongside git-tracked status and shadowing warnings.
   - Present a **Type 6 Recap Confirmation** before deleting anything:
     ```text
     WARNING: This will remove the following non-system skills/hooks/APM packages:
     - Global: <list of non-system paths from scan_installed_assets.py>
     - Local:  <list of untracked .agents/.github/.claude/.codex/apm_modules paths>
     Preserved: SYSTEM skills/hooks (e.g., .system) and all git-tracked files.
     Proceed? (yes / adjust / cancel)
     ```
   - Only after explicit `"yes"`, run `apm prune --global`, `apm uninstall --global <pkg>` (or `(cd "$REPO_PATH" && apm prune)` for local), and remove the confirmed non-system/untracked paths.
3. **Re-install from manifest**:
   - After reset, re-install only the `apm_install: true` repos from `~/.config/syncing-repos/repos-manifest.json` per [apm-install-guide.md](apm-install-guide.md).
