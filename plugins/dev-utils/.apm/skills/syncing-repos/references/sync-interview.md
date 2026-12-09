# Guided Sync & APM Intake Interview

Use this flow when the user runs `syncing-repos` without specifying exact flags. **UX rules:**
- **One question per turn:** Never bundle scope and APM/cleanup options into the same prompt.
- **Plain language + brief explanations:** Phrase questions in everyday terms and add a short explanation of what each choice does (keep technical script/flag names for internal execution, not the user prompt).
- Skip already-answered turns if the user already stated their exact goal (e.g., `"sync only agent-plugins-skills"` or `"just scan installed skills"`).

## Step 0: First-Time Manifest Setup (Only if Manifest Is Missing or Empty)
If `~/.config/syncing-repos/repos-manifest.json` does not exist (or has 0 real repos / only the `<repo-name>` template placeholder):
- **Turn 0a (Explain & Auto-Discover):** Introduce yourself as **`syncing-repos`**, explain that you store tracked repositories in `~/.config/syncing-repos/repos-manifest.json`, and ask:
  *"I don't see your tracked repo list yet. Would you like me to scan common project folders on your machine (like `~/Projects` or `~/Documents/GitHub`) to suggest repositories to add? (Recommended: yes — or paste a folder path)"*
- **Turn 0b (Select Repos):** Run `python3 scripts/scan_installed_assets.py --format json` (or inspect the folder they gave) to list discovered git repos, noting which ones look like AI skill/plugin repos (`apm.yml` / `SKILL.md`). Ask:
  *"Which of these repositories should I add to your list? (all / numbers like 1, 3, 5 / or other paths)"*
- **Turn 0c (APM Default — only if `apm` CLI is installed and selected repos contain skills/plugins):** Ask:
  *"Some selected repos include AI skills/plugins. Should I mark them to install globally across all workspaces (Recommended), or only locally inside each project?"*
- **Save:** Create `~/.config/syncing-repos/repos-manifest.json` from `assets/repos-manifest.template.json` (populating `name`, `path`, `github_url` from `git remote get-url origin`, `branch`, `apm_install`, `apm_scope`) and continue to Step 1 (or finish if they only wanted setup).

## Step 1: Introduce Skill & Confirm Main Intent (Turn 1)
Introduce yourself as **`syncing-repos`** and share a quick summary from `python3 scripts/show_manifest.py` (how many repos are tracked, whether you are currently inside one, and whether APM skill/plugin management is available).

Ask **one** plain-language question:
> **What would you like to do today?**
> 1. **Update your repositories (Recommended)** — download the latest changes from GitHub for one, several, or all tracked repos (and optionally refresh their installed AI skills/plugins).
> 2. **Update or remove a single AI skill plugin** — refresh or uninstall just one plugin inside a repo without syncing everything else.
> 3. **Clean up old folders or reset installed skills** — remove leftover empty/moved folders after a repo reorganization, clean up old skills/hooks, or do a clean-slate reset.
> 4. **Check what is currently installed (read-only)** — scan your computer and project folders to see which skills, agents, workflows, and hooks are installed and whether anything looks stale or duplicated.
> 5. **View or edit your tracked repo list** — show the full repo table, add a new repo, or stop tracking repos (with an option to delete their local folders).

## Step 2: Scope Question (One Question, Turn 2)
Ask **only** the plain-language scope question matching Step 1, then wait for the reply:
- **If `1. Update your repositories`**:
  *"Which repositories would you like to update?"*
  - **(a) Just this current repository** *(Recommended if `cwd` is tracked — fastest, leaves other repos untouched)*
  - **(b) All active repositories** *(updates every enabled repo in your list)*
  - **(c) Only specific ones I pick** *(reply with repo names or row numbers from the table)*
- **If `2. Update or remove a single AI skill plugin`**:
  *"Which repository and plugin name would you like to update, reinstall, or remove? (I'll leave the rest of that repo's plugins as they are.)"*
- **If `3. Clean up old folders or reset installed skills`**:
  *"What kind of cleanup would you like to run? (Nothing will be deleted until you review the list first.)"*
  - **(a) Clean up old moved folders** — removes leftover cache/empty folders after GitHub reorganized a repo, while keeping `.env`, `.venv`, and local files safe.
  - **(b) Remove stale/unused skills & hooks** — finds old global or project skills/hooks that are no longer in your tracked repos.
  - **(c) Full clean-slate reset** — clears user-installed skills and hooks (keeping built-in system skills and git-tracked files) so you can reinstall cleanly.
- **If `5. View or edit your tracked repo list` (`remove`)**:
  *"Which repository names should I remove from your tracked list?"*

## Step 3: Follow-Up Option (One Question, Turn 3 — if applicable)
- **After `1. Update your repositories` scope**: If `apm` is installed and at least one selected repo uses APM, ask **only**:
  *"After pulling the latest code, how should I handle AI skills/plugins (APM)?"*
  1. **Refresh only repos that received new commits (Recommended)** — saves time by skipping repos that didn't change.
  2. **Just update the git code (skip APM)** — fastest if you only want the latest files.
  3. **Force-reinstall skills/plugins for all selected APM repos** — useful if your local skill files got out of sync.
  4. **Update code + APM, and check for leftover moved folders** — also runs a safe dry-run check for old reorganized directories (`scripts/reconcile_tree.py`).
  *(If `apm` is not installed or none of the selected repos use APM, skip APM and just ask whether to also check for leftover moved folders.)*
- **After `5. View or edit` (`remove`)**:
  *"I've removed those from your tracked list. Would you also like me to delete their local folders from disk to free up space? (Default: keep folders on disk.)"*

## Step 4: Safety Confirmation Before Any Deletion (Turn 4)
Before deleting local repo folders, running `reconcile_tree.py --execute`, uninstalling APM packages, or deleting skill/hook folders, show a plain-language **Recap** of what will be deleted vs. kept safe (`.env`, `.venv`, built-in system skills, and git-tracked files) and ask: *"Does this look right? Proceed? (yes / adjust / cancel)"*.

*(Agent execution references: [apm-install-guide.md](apm-install-guide.md), [cleanup-guide.md](cleanup-guide.md), `scripts/show_manifest.py`, `scripts/reconcile_tree.py`, `scripts/scan_installed_assets.py`.)*
