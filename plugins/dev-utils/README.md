# dev-utils

Developer utilities as 12 self-contained skills. Each skill carries its own scripts, references, assets and tests; there are no plugin-root scripts, no symlinks and no copy-manifest entries.

## Skills

| Skill | Purpose |
|---|---|
| [`managing-github-issues`](.apm/skills/managing-github-issues/SKILL.md) | Log friction and bugs as deduplicated, redacted, taxonomy-validated issues; promote `tasks/*.md` notes; rank P0-P3; draft refactoring proposals; audit closed issues |
| [`resolving-github-issues`](.apm/skills/resolving-github-issues/SKILL.md) | Isolated issue worktrees (`.worktrees/issue-NNN`) and the issue to PR to closure flow |
| [`bundling-context`](.apm/skills/bundling-context/SKILL.md) | Bundle code and docs (Markdown or ZIP) for review and sub-agent delegation |
| [`checking-links`](.apm/skills/checking-links/SKILL.md) | Audit and repair markdown link integrity |
| [`enforcing-coding-conventions`](.apm/skills/enforcing-coding-conventions/SKILL.md) | File headers, type hints, docstrings and naming standards; workspace conventions audit |
| [`managing-adrs`](.apm/skills/managing-adrs/SKILL.md) | Scaffold, number, list and search Architecture Decision Records |
| [`managing-symlinks`](.apm/skills/managing-symlinks/SKILL.md) | Create, audit and repair cross-platform symlinks |
| [`managing-huggingface-assets`](.apm/skills/managing-huggingface-assets/SKILL.md) | Validate HuggingFace credentials; download and upload datasets, models and snapshots |
| [`syncing-repos`](.apm/skills/syncing-repos/SKILL.md) | Keep local repositories and their installs up to date |
| [`colab-gpu-offload`](.apm/skills/colab-gpu-offload/SKILL.md) | Run GPU jobs on Google Colab, with budget approval and teardown |
| [`fine-tuning-language-models`](.apm/skills/fine-tuning-language-models/SKILL.md) | Fine-tune an open model on chat JSONL, compare it with the base model, export GGUF |
| [`managing-keychain-secrets`](.apm/skills/managing-keychain-secrets/SKILL.md) | Move, add, list, update and remove shell keys in macOS Keychain, or Windows encrypted storage for PowerShell and WSL |

| Sub-agent | What it does |
| --- | --- |
| [`coding-conventions-agent`](.apm/agents/coding-conventions-agent.md) | Enforces codebase coding conventions, file headers, type hints, Google docstrings, and naming standards across languages. |
| [`link-checker-agent`](.apm/agents/link-checker-agent.md) | Specialized QA operator for documentation link integrity, auditing, and auto-repair across repository markdown files. |

## Plugin Structure

```
dev-utils/
├── .claude-plugin/plugin.json    # Claude Code plugin manifest
├── apm.yml                       # APM package manifest
├── README.md                     # This file
├── requirements.in / .txt        # Python dependencies (standard library only)
├── .apm/agents/                  # Host sub-agents: coding-conventions-agent, link-checker-agent
├── .apm/skills/<skill>/          # SKILL.md, scripts/, references/, assets/, tests/, evals/
├── rules/                        # Rules: coding-conventions, dependency-management, git-operations
├── references/                   # Plugin governance: evolution-log, map-debt, self-evolution-profile
└── tests/                        # Plugin-level tests
```

## Testing

```bash
python3 -m pytest plugins/dev-utils
```
