# Repository Installation & Lifecycle — Central Authority

This document defines how to install, update, select and remove the plugins and skills in the Universal Agent Plugins & Skills repository.

Plugins are installed with APM (Agent Package Manager). APM copies each plugin's skills and agents into the agent harness folders, keeps a manifest and lockfile, and handles updates and uninstall. Background and status: APM migration plan.

Each plugin keeps its skills and agents in `plugins/<plugin>/.apm/`, with a `plugins/<plugin>/apm.yml`. Everything APM installs is committed to git, so there is no build or copy step: install directly from GitHub or clone the repository and run `apm install`. This works the same on Windows, macOS and Linux.

## Dependencies and install order

The six plugins here are **level 1** packages: none of their `apm.yml` files declares dependencies, so nothing needs installing first.

- **Needed by:** `sharepoint-workbench` (level 2) and the `sp-migration` plugin in CSB-Intranet (level 3). Install these plugins before them.
- **Scope:** install them **globally** (Option 1, section 3). A global install is recorded in `~/.apm/apm.yml`, not in this repo, while the repo's root `apm.yml` is the collection manifest for all six plugins.
- **One scope only:** if a plugin is installed globally, don't also list it in a project's `apm.yml`, or it is installed twice. Check what is already global first:

```bash
apm deps list --global
```

- **One source only:** install the repo root **or** the individual plugin folders, never both. Each path you install becomes a separate entry in `~/.apm/apm.yml`.
- **One path style:** APM appears to match entries by the text you typed. `C:\...`, `C:/...` and `c:\...` for the same folder can become three separate entries. On Windows, always install from PowerShell using `$PWD`.

---

## Option 1: APM Package (Recommended)

### 1. Install APM

Use APM 0.35.0 or newer; the `agy` (Antigravity) target needs it.

On Windows:

```powershell
irm https://aka.ms/apm-windows | iex
```

On macOS / Linux:

```bash
curl -sSL https://aka.ms/apm-unix | sh -s -- @v0.35.0
```

Verify:

```bash
apm --version
```

### 2. Install directly from GitHub or get a pinned clone

A clone is optional. Install all six plugins from the repository's root collection manifest:

```bash
apm install https://github.com/richfrem/agent-plugins-skills --global --target claude,copilot,codex,agy
```

Run from a consuming project's root and omit `--global` for a project-local installation:

```bash
apm install https://github.com/richfrem/agent-plugins-skills --target codex,copilot
```

Select one plugin with APM's `owner/repo/subdirectory` shorthand:

```bash
apm install richfrem/agent-plugins-skills/plugins/dev-utils --global --target claude,copilot,codex,agy
```

For plugin subdirectories, use the shorthand above: APM 0.33.0 interprets an HTTPS URL with extra path segments as a repository URL rather than a plugin path.

These unpinned commands select the default branch when initially resolved. For reproducible installs, append an existing tag or commit SHA after the full package path (replace the placeholder):

```bash
apm install "https://github.com/richfrem/agent-plugins-skills#<tag-or-commit>" --global --target claude,copilot,codex,agy
apm install "richfrem/agent-plugins-skills/plugins/dev-utils#<tag-or-commit>" --global --target codex,copilot
```

Use a comma-separated `--target` list; repeating the flag keeps only its last value. Other targets include `gemini`, `cursor`, `opencode` and `windsurf`; see `apm install --help` for supported targets. On Windows, add `--parallel-downloads 0`. If GitHub cache paths exceed Windows' path limit, use a short local clone as described in Troubleshooting on Windows. Do not install the same plugins from both GitHub and a local clone in the same scope.

#### Clone-based alternative

Clone the repository and check out the release tag or commit you want; that commit is the pinned version of everything you install from this clone.

```bash
git clone https://github.com/richfrem/agent-plugins-skills.git
cd agent-plugins-skills
git checkout <tag-or-commit>
```

### 3. Install globally (available in every project)

Global installs need the **absolute path** to each plugin folder; a relative path such as `./plugins/<plugin-name>` is rejected. Plugins are the folders under `plugins/` (for example `agent-agentic-os`, `agent-memory`, `dev-utils`).

**All six plugins, one command (recommended on Windows).** Install the plugin folders, not the repo root. This passes every folder under `plugins/` that has an `apm.yml`:

```powershell
$plugins = Get-ChildItem plugins -Directory | Where-Object { Test-Path "$($_.FullName)\apm.yml" } | ForEach-Object { $_.FullName }
apm install @plugins --global --target claude,copilot,codex,agy --parallel-downloads 0
```

macOS / Linux:

```bash
apm install $(for d in "$PWD"/plugins/*/; do [ -f "$d/apm.yml" ] && echo "${d%/}"; done) --global --target claude,copilot,codex,agy
```

**Repo root (alternative).** The root `apm.yml` lists every plugin under `plugins/`. From the repo root, pass the repo folder (absolute path):

```powershell
apm install --global "$PWD" --target claude,copilot,codex,agy --parallel-downloads 0
```

```bash
apm install --global "$PWD" --target claude,copilot,codex,agy
```

> [!WARNING]
> A repo-root install copies the whole folder, including untracked folders. A WSL virtual environment inside the repo (for example `.venv-control-plane-wsl`) contains Linux symlinks that Windows cannot read, and the install fails with `[WinError 1920]`. Keep virtual environments outside the repo, or use the plugin-folder command above. To change which plugins the root install covers, edit the root `apm.yml`.

**One or a few plugins** (in isolation):

Windows (PowerShell), one plugin:

```powershell
apm install "$PWD\plugins\<plugin-name>" --global --target claude,copilot,agy,codex --parallel-downloads 0
```

macOS / Linux:

```bash
apm install "$PWD/plugins/<plugin-name>" --global --target claude,copilot,agy,codex
```

Pass several absolute paths in one command to install several plugins at once. Windows (PowerShell), two plugins:

```powershell
apm install "$PWD\plugins\agent-memory" "$PWD\plugins\dev-utils" --global --target claude,copilot,agy,codex --parallel-downloads 0
```

`--parallel-downloads 0` avoids an "Access denied" error on Windows when APM renames its staging folder.

To reinstall everything already listed in `~/.apm/apm.yml` without adding entries, run `apm install --global` with no path.

The global installation keeps the package cache separate from the agent folders and writes nothing into your other repositories; every repository uses the same user-level copies:

```text
APM state and cache        ~/.apm/  (Windows: %USERPROFILE%\.apm\)
Claude Code skills         ~/.claude/skills/
Copilot and Codex skills   ~/.agents/skills/  (shared)
Antigravity (agy) skills   ~/.gemini/antigravity-cli/skills/
```

Global (user-scope) support differs by harness (APM 0.35.0): `claude` supports every primitive; `copilot`, `codex` and `agy` support skills but only some other primitives (for `agy`, hooks and agents are not installed globally). Plugins that depend on hooks need a project install for those harnesses. Executables in a plugin's `bin/` are skipped unless you pass `--trust-bin` (or approve the package with `apm approve`). If a skill folder already exists that APM did not create, APM skips it; add `--force` to overwrite.

#### Windows and macOS / Linux

| | Windows | macOS / Linux |
| :--- | :--- | :--- |
| Install APM | `irm https://aka.ms/apm-windows \| iex` | `curl -sSL https://aka.ms/apm-unix \| sh -s -- @v0.35.0` |
| Plugin path | Absolute, `"$PWD\plugins\<plugin-name>"` | Absolute, `"$PWD/plugins/<plugin-name>"` |
| Extra flag | `--parallel-downloads 0` (avoids "Access denied" on the staging rename) | not needed |
| State folder | `%USERPROFILE%\.apm\` | `~/.apm/` |
| Python in examples | `python` | `python3` |

### 4. Install only the skills you need

Keep context small by installing named skills from one plugin. `--skill` is repeatable, and the selection is saved in the manifest. This uses the consumer script, which also backs up your global APM state first:

```bash
python3 plugins/agent-extension-authoring/.apm/skills/packaging-with-apm/scripts/apm_consumer.py install --plugins dev-utils --checkout . --global --skill managing-adrs --skill bundling-context
```

A later `--skill` adds to the selection. To drop a skill, remove it from the `skills:` list in `~/.apm/apm.yml` and run `apm install --global`. To go back to all skills, use `--skill '*'`.

### 5. Install into one project instead

From the project root, point at the clone:

```bash
apm install <path-to-clone>/plugins/<plugin-name> --target claude,copilot,agy,codex
```

APM records the dependency in the project's `apm.yml`, writes `apm.lock.yaml`, deploys skills into `.claude/skills/` (Claude) and the shared `.agents/skills/` (Copilot, Codex and Antigravity), and adds `apm_modules/` to `.gitignore`. Commit `apm.yml` and `apm.lock.yaml` together. In CI, reproduce the exact install with `apm install --frozen`.

### Verify

```bash
apm deps list --global   # what is installed globally
apm install <path-to-clone>/plugins/<plugin-name> --target claude --dry-run   # preview without writing files
```

In Claude Code, installed skills appear in the skills list. In Copilot CLI, check with `/skills list`, or restart VS Code. A successful install does not prove a harness discovers the skills; check in a fresh session.

### Update

Move the clone to the new release and reinstall:

```bash
git fetch --tags && git checkout <new-tag-or-commit>
apm install --global
```

`apm install --global` re-reads every installed plugin from the clone. For a project install, run `apm install` in the project and commit the updated lockfile.

### Roll back

Every `apm_consumer.py install` backs up `~/.apm/apm.yml` and `apm.lock.yaml` first. To return to the previous state (uninstalls packages added since the backup, then restores and reinstalls):

```bash
python3 plugins/agent-extension-authoring/.apm/skills/packaging-with-apm/scripts/apm_consumer.py list-backups
python3 plugins/agent-extension-authoring/.apm/skills/packaging-with-apm/scripts/apm_consumer.py rollback [--backup <id>]
```

### Uninstall

```bash
apm uninstall <path-to-clone>/plugins/<plugin-name> --global   # global install
apm uninstall <path-to-clone>/plugins/<plugin-name>            # project install
```

Use the entry exactly as it appears in `apm.yml`. Uninstall removes only the files APM deployed; it keeps your own files, and stops (keeping its records) if you added a file inside one of the package's skill folders.

### Switching Between Local and Global Installs

To switch a project from a local install (`.agents/`, `.claude/`) to a user-level global install (`~/.agents/`, `~/.claude/`):

1. **Remove the project-level install**:
   ```bash
   apm uninstall <path-to-clone>/plugins/<plugin-name>   # or: rm -rf .agents .claude .codex apm_modules apm.yml apm.lock.yaml
   ```
2. **Install globally from your clone** (absolute path, see section 3):
   ```bash
   apm install <path-to-clone>/plugins/<plugin-name> --global --target claude,copilot,agy,codex
   ```

> [!IMPORTANT]
> **Antigravity (`agy`) Hook Scope**: Global installs deploy skills into `~/.gemini/antigravity-cli/skills/`, but lifecycle hooks (`SessionStart`, `PostToolUse`, `Stop`) are **only supported in project installs** (`.agents/hooks.json`). If your workflow depends on Antigravity runtime hooks, keep the project-local install (`apm install ... --target agy`).

### Troubleshooting on Windows

**`Failed to resolve transitive dep ... [WinError 3] The system cannot find the path specified`**, with paths under `%LOCALAPPDATA%\apm\cache\git\checkouts_v1\...`
- Cause: this happens when APM installs from a GitHub reference instead of a local folder. Its git cache folder plus the plugin's deep skill paths go over Windows' 260-character path limit. In one failing log the source paths were 256 to 315 characters.
- Fix: install from a clone at a short path (for example `C:\src\agent-plugins-skills`) using the absolute-path command in section 3. If you must install from GitHub, enable long paths first: run as administrator `New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`, run `git config --global core.longpaths true`, then restart your terminal. Long paths are not guaranteed to fix it; a short clone path is the reliable option.
- A failed install is safe to retry: APM restores `apm.yml` and commits nothing.

**`[WinError 1920] The file cannot be accessed by the system: ...\.venv-...\bin\python`**
- Cause: a WSL virtual environment inside the repo was included in a repo-root install.
- Fix: delete it from WSL (`wsl rm -rf /mnt/c/<path-to-clone>/.venv-control-plane-wsl`) and install the plugin folders instead of the root (section 3). Keep WSL virtual environments in the WSL home folder, not in the repo.

**`No ...\AppData\Local\Temp\control-plane-tests-...\.apm\apm.yml found`**
- Cause: an environment variable left over from a test run is redirecting APM's user scope to a temp folder.
- Fix:
  ```powershell
  Get-ChildItem env: | Where-Object Value -like '*control-plane-tests*'
  Remove-Item Env:<NAME>   # use the name listed above
  ```
  If it returns in new terminals, it is saved at user level: `[Environment]::SetEnvironmentVariable('<NAME>', $null, 'User')`. Then open a new terminal.

**Duplicate entries in `~/.apm/apm.yml`**
- Cause: the same folder installed with different path styles (`\`, `/`, `c:`), or both the repo root and its plugins.
- Fix: check with `apm deps list --global`, remove extras with `apm uninstall <exact entry> --global`, then run `apm install --global`.

**`Access denied` on `.apm-resolution-staging`:** add `--parallel-downloads 0`. If an earlier install was interrupted, delete `%USERPROFILE%\.apm\apm_modules\.apm-resolution-staging` and `%USERPROFILE%\.apm\.apm-lifecycle.lock` and run it again.

**`N files skipped -- local files exist, not managed by APM`:** a skill folder already exists that APM did not create. Add `--force` to overwrite it.

**Relative path rejected on `--global`:** use the absolute path (section 3).

### Packed bundles

`apm_build_pipeline.py --pack` (see Local Development) produces `build/dist/<plugin>-<version>.zip`, which installs with `apm install <bundle>.zip --global --target ...` without a clone. A bundle installs the whole plugin: `--skill` is not supported for bundles.

### Do not use multiple installations of the same plugin

APM and the older `plugin-add` installer both put skills into agent folders. Installing the same plugin both ways creates duplicate skill names, and which copy wins depends on the client.

If a project was set up with `plugin-add`, it has a `.agents/ownership/` folder and a `plugin-sources.json` file. Remove the old installation of a plugin before installing it with APM:

```bash
uvx --from git+https://github.com/richfrem/agent-plugins-skills plugin-remove --plugins <plugin-name>/ --yes
```

---

## Option 2: Native Marketplace (Claude Code / Copilot CLI)

If using **Claude Code** or **Copilot CLI**, you can add this repository as a native marketplace:

### Claude Code Syntax

```text
/plugin marketplace add richfrem/agent-plugins-skills
/plugin
/plugin install <plugin-name>
```

### Copilot CLI Syntax

```bash
copilot plugin marketplace add richfrem/agent-plugins-skills
copilot plugin
copilot plugin install <plugin-name>@richfrem-agent-plugins-skills
```

---

## Local Development (Contributors & Testing)

Install a plugin straight from the working tree to test changes before they are pushed:

```bash
apm install <path-to-clone>/plugins/<plugin-name> --target claude,copilot,agy,codex
```

```powershell
apm install "$PWD\plugins\agent-agentic-os" "$PWD\plugins\agent-exploration-cycle" "$PWD\plugins\agent-extension-authoring" "$PWD\plugins\agent-memory" "$PWD\plugins\agent-orchestration" "$PWD\plugins\dev-utils" --target claude,copilot,agy,codex
```

To check that a plugin packages cleanly for APM (links valid, test install and uninstall in a throwaway fixture), run the build pipeline; add `--pack` to build the bundle. It writes only to `build/` and never changes the source tree:

```bash
python3 plugins/agent-extension-authoring/.apm/skills/packaging-with-apm/scripts/apm_build_pipeline.py --plugin plugins/<plugin-name>
```

Each finding names its standard fix; see APM alignment standard fixes.
