# Global vs. Project-Scoped Rules (`global-rules.json`)

APM does **not** deploy a plugin's `rules/` folder automatically (instructions deploy from `.apm/instructions/`). Use [install_global_rules.py](../scripts/install_global_rules.py) to install your global rule set cleanly on macOS, Windows, or Linux.

## Configuration priority

1. `--config <path>` (explicit override)
2. `~/.config/syncing-repos/global-rules.json` (user-level override, sibling to `repos-manifest.json` — survives repo pulls and avoids merge conflicts)
3. [assets/global-rules.template.json](../assets/global-rules.template.json) (repo default)

To customize which rules are global on a machine, copy `assets/global-rules.template.json` to `~/.config/syncing-repos/global-rules.json` and move entries between `"global"` and `"project_scoped"`.

## Default classification

- **Global (10)** — installed once into `<workspace>/.agent/rules/` (default) or `~/.gemini/config/rules/` (`--global`):
  - `dev-utils`: `coding-conventions.md`, `dependency-management.md`, `git-operations.md`
  - `agent-extension-authoring`: `plugin-architecture-policy.md`
  - `agent-agentic-os`: `adversarial-reasoning-before-agreement-rule.md`, `config-driven-constants-over-hardcoding.md`, `destructive-action-guard.md`, `test-driven-development.md`, `worktree-lifecycle-management.md`, `worktree-subagent-leak-detection.md`
- **Project-scoped (5)** — skipped during global install; keep only in `.agent/rules/` of repos that use the Agentic OS / SQLite control plane:
  - `cryptographic-human-gates.md`, `engineering-lifecycle-policy.md`, `github-issue-logging-policy.md`, `self-evolution-policy.md`, `state-transition-guidance-compliance.md`

## Usage

```bash
# Preview changes (macOS / Linux: python3, Windows: python)
python3 scripts/install_global_rules.py --dry-run

# Install to a workspace root (<workspace>/.agent/rules)
python3 scripts/install_global_rules.py --dest /path/to/workspace/.agent/rules

# Install machine-globally (~/.gemini/config/rules)
python3 scripts/install_global_rules.py --global
```

If running from an APM-installed copy outside the repo checkout, pass `--repo-root /path/to/agent-plugins-skills`.

## Frontmatter requirement

Every rule copied into `.agent/rules/` or `~/.gemini/config/rules/` must use valid `trigger:` (`always_on`, `glob`, `model_decision`, `manual`) and a **string** `globs:` (e.g., `globs: "**/*"`), never a YAML list (`!!seq`).
