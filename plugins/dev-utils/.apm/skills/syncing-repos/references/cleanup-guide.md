# Cleanup Guide (Dirty Repos & Stale Global Skills)

## 1. Dirty Repositories
When `syncing-repos` skips a repo due to uncommitted changes:
1. Inspect with `git -C <path> status -s` and `git -C <path> diff --stat`.
2. **Stash, sync, then compare**:
   - Stash uncommitted changes (`git -C <path> stash push -u -m "syncing-repos-wip"`).
   - Sync `main` (`git -C <path> checkout main && git -C <path> pull --ff-only origin main`).
   - Compare the stashed diff (`git -C <path> stash show -p`) against the updated `main` to check if the stashed changes are still valid/needed, and **ask the user** whether to re-apply (`git stash pop`) or drop (`git stash drop`).

## 2. Stale Skills Cleanup (Global & Project-Local)
When cleaning up old or unbacked skills in global harness folders (`~/.agents/skills/`, `~/.claude/skills/`, `~/.gemini/`, `~/.codex/`) **or** project-local harness folders (`<repo>/.agents/skills/`, `<repo>/.claude/skills/`, `<repo>/.github/`):
1. **APM-managed**:
   - Global: run `apm deps list --global` and `apm prune`.
   - Project-local (`"apm_scope": "local"`): run `(cd "$REPO_PATH" && apm deps list && apm prune)`.
2. **Unbacked skills**: Compare folders in the harness `skills/` directories against `apm_install: true` repos in `~/.config/syncing-repos/repos-manifest.json` and `apm deps list`.
3. **List and ask**: Present any unbacked/stale skill folders to the user and **ask before deleting**—never auto-delete, as some may be built-ins, repo-local custom skills, or external installs.
