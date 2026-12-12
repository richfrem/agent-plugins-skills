# Syncing repos architecture

The agent owns the interview, manifest edits, Git and APM commands, and per-repository report. Two Python helpers have narrower responsibilities. The reconciler plans filesystem changes in one checkout. The scanner inventories installations across checkouts and the user profile. Neither helper pulls repositories, installs packages, or writes the manifest. [Workflow diagram](syncing-repos-workflow.mmd)

## Configuration contracts

| Manifest field | Type and meaning |
|---|---|
| `repos`, `default_apm_targets` | Array of repository objects and fallback array of harness names. Replace the template’s example entry with a real clone. |
| `name`, `github_url`, `path`, `branch` | Strings identifying the entry, expected origin, local checkout, and branch. Use a native absolute checkout path. The template uses `main`. |
| `enabled`, `is_fork`, `upstream_url` | Booleans for batch participation and fork handling, plus the upstream URL string for forks. |
| `apm_install`, `apm_scope`, `apm_targets`, `install_doc` | Boolean opt-in, scope (`global` or `local`), optional target array overriding the default, and repository-relative instruction path (normally `INSTALL.md`). |
| `last_synced_at`, `last_apm_installed_commit` | Legacy whole-repo markers; install decisions now come from the per-plugin `~/.config/syncing-repos/sync-state.json` (`installed_content_commit`, `installed_at`, `content_matches_installed`, `remote_*`). A plugin is pending only when its folder changed after its recorded install AND its source files differ from the installed skills. A failed or skipped install stays pending. |
| `notes`, `post_sync_cmd` | Free-text fields in the template. The workflow defines no command runner for `post_sync_cmd`. |

The shared manifest lives at `~/.config/syncing-repos/repos-manifest.json`. The agent initializes it for management. The read-only scanner accepts a missing file as an empty registry. Neither JSON template is a validating schema. [Manifest template](../assets/repos-manifest.template.json)

The reconciler reads the packaged policy or a replacement supplied via `--policy`. The string arrays `protected_paths` and `disposable_caches` match relative paths or path segments using shell-style patterns. Omitted arrays in a custom policy are empty. The boolean `require_synced_branch` defaults to true. Setting it false bypasses branch, commit, and tracked-change checks. The parser reads `dry_run_default`, but only `--execute` enables writes. [Policy template](../assets/cleanup-policy.template.json)

## Interview and execution

On an unspecified sync, report the manifest location, enabled repository count, and APM eligibility. Offer seven choices. Explicit intent selects the corresponding path directly. Destructive actions still require a recap of exact paths and human confirmation. [Interview](sync-interview.md)

| Choice | Execution |
|---|---|
| 1 or 2 | Fast-forward enabled clones. Choice 1 also installs changed eligible packages. Recommend choice 2 when APM is unavailable or no enabled entry opts in. |
| 3 | Target a repo, refresh one plugin, or force eligible installations. A one-plugin refresh leaves the whole-repo checkpoint intact. |
| 4 | Sync, then preview reconciliation on successfully synchronized repos. See the execution limitation below. |
| 5 or 6 | Run the read-only advisor, or inventory a requested cleanup/reset and confirm its scope and paths. Preserve built-ins and tracked files. |
| 7 | Handle another request, including adding, removing, or listing manifest entries. |

For each Git sync, check the path, origin, working tree and attached branch. Skip dirty batch entries. For one explicitly targeted dirty clone, offer stash, sync, and comparison before deciding the stash’s disposition. Fetch with prune, check out the configured branch and fast-forward. Stop on divergence. Forks can fast-forward from upstream. Report ahead-of-origin state separately before reconciliation. [Git workflow](git-sync-best-practices.md)

After Git succeeds, compare HEAD with the last successful full-install commit. Follow the install document or package manifest, select the root package, all plugin packages, or the requested plugin, and apply one scope. Pass targets in one comma-separated flag. The guide specifies serial downloads on Windows. Git-only repos and machines without APM can still sync and use both helpers. [APM workflow](apm-install-guide.md)

## Working-tree reconciliation

The helper uses Git and Python filesystem APIs on the host. By default it requires the configured branch, HEAD equal to its local remote-tracking ref, and a clean index and tracked working tree. The caller refreshes the ref. Git supplies the remote tree and ignored/untracked paths. The planner classifies candidates, then walks the disk for directories that would become empty. JSON exposes the protected and removal lists. Text summarizes counts and removal candidates. Untracked candidates can include user work anywhere in the checkout. [Reconciler](../scripts/reconcile_tree.py)

**Safety guards.** `reconcile_tree.py` uses NUL-delimited (`-z`) Git paths, skips any untracked parent directory containing a protected descendant or nested `.git` repository, and unlinks symlinks without resolving targets. Always preview first and require explicit `"yes"` before `--execute`. [Cleanup guide](cleanup-guide.md)

## Asset inventory and advice

The scanner combines manifest paths with projects discovered one or two levels below an explicit projects folder or conventional home folders. It inventories known global harnesses and project-local harnesses, records the presence of `apm_modules`, and compares local asset paths with the Git index. It recognizes skills, agents, workflows, commands, prompts, instructions, and hook-related files. A settings file is a hook candidate at file granularity. [Scanner](../scripts/scan_installed_assets.py)

JSON contains locations, projects, asset paths, tracking and system flags, and findings. Text reports counts and findings. The advisor compares skill directory names with discoverable sources in enabled global APM repos, flags backup names, and reports potential local shadowing or unregistered projects. An empty expected-name set suppresses unbacked-skill findings. These heuristics establish neither package ownership nor deletion eligibility. Cowork-specific roots are outside the scanner’s configured inventory.

## Simulation and verification

1. The read-only interview simulation exercises seven transcripts, including explicit intent, missing APM, a dirty target, platform discovery, and destructive confirmation. It checks instruction clarity and menu/diagram agreement.
2. Pytest uses temporary homes, local bare remotes and real clones to exercise both helpers. Path scenarios cover Git-only use, a remote folder move, mixed scopes and a dirty repo followed by a stash. They do not invoke APM or exercise a live interview. The structural skill audit runs separately. [Simulation protocol and commands](simulation-test-protocol.md)
