# Git Sync Best Practices

1. **Protect local work first**:
   - Run `git status --porcelain`; if non-empty, skip and ask the user before switching branches or pulling.
   - Check `git symbolic-ref --short HEAD`; if in detached `HEAD` state, skip and report.
2. **Fetch with prune**:
   - Run `git fetch --all --prune` to update remote metadata and remove stale tracking branches deleted on origin.
3. **Fast-forward only**:
   - Checkout the target branch (`git checkout main` or configured `branch`), then run `git pull --ff-only origin <branch>`.
   - If the branch has diverged (`! git merge-base --is-ancestor <branch> origin/<branch>`), abort safely and ask the user how to reconcile.
4. **Local branch cleanup (ask first)**:
   - After syncing, check for local branches whose upstream was deleted (`git branch -vv | grep ': gone]'`) or already merged into `main` (`git branch --merged main`).
   - Present the list to the user and **ask before deleting** (`git branch -d <branch>` for merged, or `git branch -D <branch>` only if explicitly confirmed).
5. **Fork syncing (`is_fork: true`)**:
   - Ensure `upstream` remote exists (`git remote add upstream <upstream_url>` if missing).
   - Run `git fetch --all --prune`.
   - Fast-forward `main` from `upstream/main` (`git checkout main && git merge --ff-only upstream/main`), or if your custom additions live on `main` / a feature branch, run `git rebase upstream/main` to replay your additions cleanly on top of upstream.
   - If rebase conflicts occur, abort (`git rebase --abort`) or pause and ask the user before resolving.
   - Push to `origin` only when explicitly requested.
6. **Recommended global git defaults**:
   ```bash
   git config --global fetch.prune true
   git config --global pull.ff only
   ```
