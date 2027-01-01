# Install APM Package (`install-apm-package`)

Installs APM packages, including this repository's plugins, globally or into a project, pinned to a ref. Behaviour below was verified with APM `0.33.0`.

## Contents

- [Critical Constraints](#critical-constraints)
- [Quick start](#quick-start)
- [Workflow](#workflow)
- [A Project That Installs Its Own Plugin](#a-project-that-installs-its-own-plugin)
- [Where Files Land](#where-files-land)
- [Verification](#verification)
- [References](#references)

## Critical Constraints

1. **Pin every install** to `#<tag>` or `#<commit-sha>`. `scripts/apm_consumer.py` refuses unpinned installs.
2. **Never edit deployed files** in harness folders; change the source package and reinstall.
3. **Commit `apm.yml` and `apm.lock.yaml` together** for project installs; use `apm install --frozen` in CI. The exception is [a project that installs its own plugin](#a-project-that-installs-its-own-plugin).
4. **One installer per plugin**: do not install the same plugin with APM and the legacy `plugin-add` installer (duplicate skill names).
5. **Scope Discipline (Global vs. Local)**:
   - **Global (`--global`)**: Install only universal developer and agent OS infrastructure (`agent-plugins-skills`). Never install domain-specific plugins globally, or non-domain projects will suffer context window pollution and false-positive tool routing.
   - **Project-Local**: Install domain-specific packages (e.g. `@sharepoint/sharepoint-workbench`) locally inside the specific consuming project via `apm.yml`.
6. **APM CLI Absolute Path Invariant**: When installing local directory packages globally (`--global`), APM `0.33.0` rejects relative paths (e.g., `./plugins/...`). Always supply the full absolute filesystem path.
7. **Consuming Project Git Hygiene**: Projects using local APM installs must exclude deployed harness folders in `.gitignore` (`.agents/`, `.claude/skills/`, `.codex/`, `.github/agents/`, `apm_modules/`).

## Quick start

```bash
python3 scripts/apm_consumer.py install --plugins dev-utils --ref <tag-or-sha> --global
```

To install several plugins, pass them together (`--plugins dev-utils,agent-memory`). The script puts them all in one `apm install`; APM repeats its slow end-of-run processing on every run, so never loop over plugins.

Default targets are `claude,copilot,agy,codex`. Add `--skill <name>` (repeatable, one plugin) to install only some skills.

## Workflow

1. **Preview**: `apm install <package>#<ref> --target claude --dry-run`.
2. **Install**: `scripts/apm_consumer.py install ...`, or `apm install <package>#<ref> --target <targets>` in a project.
3. **Move to a new release**: `scripts/apm_consumer.py set-ref --ref <new-ref>` rewrites every global install from this repository and reinstalls.
4. **Undo**: no backups are kept. Run `set-ref` with the previous ref, or check out the previous commit in the clone and install again; `apm uninstall` anything you added.
5. **Slow installs or old content**: the `syncing-repos` skill has a clean install (`install_pending.py --clean`) that rebuilds the global APM state and removes old files APM deployed.
6. **Remove**: `apm uninstall <package> [--global]`. It keeps untracked files and stops (keeping its records) if a user file sits inside a package's skill folder.

## A Project That Installs Its Own Plugin

A repository can hold a plugin in `plugins/<name>/` and install it for the assistants that work there. Checked with APM `0.40.1`.

1. Add a root `apm.yml` with `targets:` and a relative path under `dependencies.apm`:

   ```yaml
   dependencies:
     apm:
     - ./plugins/<name>
   ```
2. Add the deployed folders and `apm_modules/` to `.gitignore`.
3. **Consider leaving `apm.lock.yaml` out of Git, and say why in `.gitignore`.** It holds a hash of every deployed file, so each skill edit changes it, and a path in the same commit needs no pin. Commit it if the project also installs packages from elsewhere, or if CI runs `apm install --frozen`.
4. Run `apm install`, and compare each installed skill with its source (`diff -r`).
5. **Load every script from the installed copy.** A script that counts parent folders works in `plugins/<name>/.apm/skills/<skill>/` and fails in `.claude/skills/<skill>/`.
6. Tell people in `AGENTS.md` to run `apm install` after a clone, a pull or a skill change, and to run tests, timers and services from the source, never from a copy.

## Where Files Land

| | Project install | Global install |
|---|---|---|
| Skills | `.claude/skills/`; `.agents/skills/` (copilot, codex, agy) | `~/.claude/skills/`; `~/.agents/skills/`; `~/.gemini/antigravity-cli/skills/` |
| Agents | `.claude/agents/`, `.github/agents/`, `.codex/agents/` | `~/.claude/agents/`, `~/.copilot/agents/`, `~/.codex/agents/` |
| Manifest, lockfile, cache | `apm.yml`, `apm.lock.yaml`, `apm_modules/` | `~/.apm/` (Windows: `%USERPROFILE%\.apm\`) |

A global install writes nothing into any repository; every repository uses the same user-level copies. Global installs give agy no hooks or agents; a project install gave agy no agents either (checked with `0.40.1`). Plugins whose shared files come from a copy manifest are installed from their packed bundle (`apm install <bundle>.zip`), not the raw git path.

### How agents deploy

Checked 2026-12-17 with a fixture install on APM `0.40.1`:

- `.apm/agents/<name>.md` and `<name>.agent.md` both deploy: `.claude/agents/<name>.md`, `.github/agents/<name>.agent.md`, `.codex/agents/<name>.toml`.
- `.apm/skills/<skill>/agents/*.md` travels inside the skill folder and is not registered as an agent for any target.
- The Codex TOML loses `tools` (APM warns), so the agent has no tool limit there, and keeps `model` as written, including the literal `inherit`. Read the "lossy agent compilation" warnings after each install.
- APM skips symlinked agent files when installing from Git, so commit real files.

To decide between an agent and a role prompt inside a skill, use the `authoring-subagents` skill.

## Verification

```bash
apm install --frozen          # project: reproduce exactly from the lockfile
apm deps list --global        # global: what is installed
```

In Claude Code the installed skills appear in the skills list; in Copilot CLI use `/skills list`. Tests: `tests/test_apm_consumer.py` in this skill.

## References

- [legacy-plugin-conversion-guide.md](../legacy-plugin-conversion-guide.md) — End-to-end migration guide covering scope discipline, git hygiene, and consumer refactoring.
- [acceptance-criteria.md](../acceptance-criteria.md) — Acceptance gates and target verification criteria.
- [fallback-tree.md](../fallback-tree.md) — Fallback resolution for installation failures and target collisions.
