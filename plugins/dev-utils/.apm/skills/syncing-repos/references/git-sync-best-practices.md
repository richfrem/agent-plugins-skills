# Git Sync Best Practices

1. **Protect local work first**:
   - Run `git status --porcelain`; if non-empty, skip and ask the user before switching branches or pulling.
   - Check `git symbolic-ref --short HEAD`; if in detached `HEAD` state, skip and report.
2. **Fetch with prune**:
   - Run `git fetch --all --prune` to update remote metadata and remove stale tracking branches deleted on origin.
3. **Fast-forward only**:
   - Checkout the target branch (`git checkout main` or configured `branch`), then run `git pull --ff-only origin <branch>`.
   - If the branch has diverged (`! git merge-base --is-ancestor <branch> origin/<branch>`), abort safely and ask the user how to reconcile.
4. **Post-sync tree reconciliation (moved/restructured folders)**:
   - When `origin/<branch>` moves or removes directories, `git pull --ff-only` leaves behind untracked files or cache-only directories (`__pycache__/`, `.DS_Store`).
   - Once synced (`HEAD == origin/<branch>`), preview stale paths safely without touching `.venv`/`.env`/gitignored data using `python3 scripts/reconcile_tree.py --repo-path <path> --format text` (see [cleanup-guide.md](cleanup-guide.md)).
5. **Local branch cleanup (ask first)**:
   - After syncing, check for local branches whose upstream was deleted (`git branch -vv | grep ': gone]'`) or already merged into `main` (`git branch --merged main`).
   - Present the list to the user and **ask before deleting** (`git branch -d <branch>` for merged, or `git branch -D <branch>` only if explicitly confirmed).
6. **Fork syncing (`is_fork: true`)**:
   - Ensure `upstream` remote exists (`git remote add upstream <upstream_url>` if missing).
   - Run `git fetch --all --prune`.
   - On the configured branch, run `git merge --ff-only upstream/<branch>`. If local commits prevent a fast-forward, stop and report the divergence.
   - Push to `origin` only when explicitly requested.
7. **Recommended global git defaults**:
   ```bash
   git config --global fetch.prune true
   git config --global pull.ff only
   ```
