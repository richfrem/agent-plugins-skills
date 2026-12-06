# APM Install Guide for Synced Repos

When a repo in `~/.config/syncing-repos/repos-manifest.json` has `"apm_install": true`:

1. **Read `install_doc` (e.g., `INSTALL.md`) first**:
   - Follow any repo-specific `apm install` command if documented.
   - Respect `apm_scope` (`"global"` vs `"local"`):
     - **`"global"`** (default): Pass `--global` so packages install to `~/.apm/` and are available across all workspaces.
     - **`"local"`**: Run `apm install` from inside `$REPO_PATH` **without** `--global` so packages install into the project's `.agents/`, `.claude/`, `.codex/`, etc.
     - **One scope only**: Never install the same package both globally and locally in a project.
   - Use `apm_targets` (falling back to `default_apm_targets`, e.g., `claude,copilot,agy,codex`), joined with commas for `--target`.

2. **Common installation patterns**:
   - **Multi-plugin repo** (`plugins/*/apm.yml` exists):
     Install each plugin folder individually (avoids root `.venv/` symlink-escape errors):
     ```bash
     apm install $(for d in "$REPO_PATH"/plugins/*/; do [ -f "$d/apm.yml" ] && echo "${d%/}"; done) --global --target "$TARGETS" --force
     ```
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
   - When syncing an `apm_install: true` repo, check whether its `AGENTS.md` and `INSTALL.md` document this cycle and the repo's `apm_scope` / `apm_targets`; if missing or outdated, recommend those updates to the user.
