# Global vs. Project-Scoped Rules

Canonical classification for rule files maintained in `plugins/*/rules/*.md` inside `agent-plugins-skills`.

APM does **not** deploy a plugin's `rules/` folder automatically (instructions deploy from `.apm/instructions/`). Use [install_global_rules.py](../scripts/install_global_rules.py) to install the global set cleanly on macOS, Windows, or Linux.

## Global rules (10) — install once

Install into **either** the workspace root (`<workspace>/.agent/rules/`) **or** machine-global (`~/.gemini/config/rules/`). Never duplicate these into child repositories.

| Rule | Source | Scope rationale |
|---|---|---|
| `coding-conventions.md` | `plugins/dev-utils/rules/coding-conventions.md` | Universal headers, types, docstrings, naming |
| `dependency-management.md` | `plugins/dev-utils/rules/dependency-management.md` | Universal Python/Dockerfile/APM dependency hygiene |
| `git-operations.md` | `plugins/dev-utils/rules/git-operations.md` | Safe git operations, no blind force-push, lockfile handling |
| `plugin-architecture-policy.md` | `plugins/agent-extension-authoring/rules/plugin-architecture-policy.md` | APM plugin packaging across all plugin repos |
| `adversarial-reasoning-before-agreement-rule.md` | `plugins/agent-agentic-os/rules/adversarial-reasoning-before-agreement-rule.md` | Anti-sycophancy, risk/assumption checks |
| `config-driven-constants-over-hardcoding.md` | `plugins/agent-agentic-os/rules/config-driven-constants-over-hardcoding.md` | Single source of truth for constants/contracts |
| `destructive-action-guard.md` | `plugins/agent-agentic-os/rules/destructive-action-guard.md` | Pre-deletion git-history check & no autonomous skill deletion |
| `test-driven-development.md` | `plugins/agent-agentic-os/rules/test-driven-development.md` | Contract-first / red-green-refactor engineering |
| `worktree-lifecycle-management.md` | `plugins/agent-agentic-os/rules/worktree-lifecycle-management.md` | Consistent git worktree lifecycle status vocabulary |
| `worktree-subagent-leak-detection.md` | `plugins/agent-agentic-os/rules/worktree-subagent-leak-detection.md` | Post-subagent main-checkout leak check |

## Project-scoped rules (5) — do NOT install globally

These are coupled to the Agentic OS / SQLite control plane and belong only in `.agent/rules/` of repositories that use them (e.g., `agent-plugins-skills/.agent/rules/` alongside `domain-neutral-skills.md`).

| Rule | Source |
|---|---|
| `cryptographic-human-gates.md` | `plugins/agent-agentic-os/rules/cryptographic-human-gates.md` |
| `engineering-lifecycle-policy.md` | `plugins/agent-agentic-os/rules/engineering-lifecycle-policy.md` |
| `github-issue-logging-policy.md` | `plugins/agent-agentic-os/rules/github-issue-logging-policy.md` |
| `self-evolution-policy.md` | `plugins/agent-agentic-os/rules/self-evolution-policy.md` |
| `state-transition-guidance-compliance.md` | `plugins/agent-agentic-os/rules/state-transition-guidance-compliance.md` |

## Cross-platform install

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
