# Agent Extension Authoring (`agent-extension-authoring`)

The interactive creation, auditing, and APM packaging suite for the agent ecosystem.

Every skill in this plugin is completely self-contained inside `.apm/skills/` with its own scripts, references, assets, tests, and evals.

---

## What's in the Box

| Skill | Purpose | Key capabilities |
|---|---|---|
| [`authoring-skills`](.apm/skills/authoring-skills/SKILL.md) | Scaffolds, evaluates, and audits agent skills | Instructional & executable skills, stateful skills, benchmark loop, 64-pattern catalog |
| [`authoring-plugins`](.apm/skills/authoring-plugins/SKILL.md) | Scaffolds, audits, names and merges whole plugins | Plugin skeleton, file map for a merge, manifest compliance, structure verification, ecosystem indexing |
| [`authoring-copilot-studio-agents`](.apm/skills/authoring-copilot-studio-agents/SKILL.md) | Designs, builds and validates Microsoft Copilot Studio agents as YAML | Interview and Mermaid design, schema validation, local copy, owner-run create/push/download via `pac` (dry run first) |
| [`authoring-subagents`](.apm/skills/authoring-subagents/SKILL.md) | Scaffolds and audits sub-agents | Sub-agent markdown specs, sandboxing, permission gates, adversarial personas |
| [`authoring-instructions`](.apm/skills/authoring-instructions/SKILL.md) | Scaffolds and audits governance instructions | AGENTS.md, CLAUDE.md, rules, lifecycle hooks (PreToolUse, PostToolUse) |
| [`authoring-github-workflows`](.apm/skills/authoring-github-workflows/SKILL.md) | Scaffolds GitHub workflows and Copilot agents | GitHub Agentic Workflows (gh-aw), CI/CD actions, Copilot custom agents |
| [`authoring-skills-cowork`](.apm/skills/authoring-skills-cowork/SKILL.md) | Creates, audits and packages Microsoft 365 Copilot Cowork skills | Template scaffolding, Cowork limit audit, upload `.zip` build |
| [`converting-marketplace-skills`](.apm/skills/converting-marketplace-skills/SKILL.md) | Converts local skills into `bcgov/agent-marketplace` packages | Overrides file, upstream validation before copy, output parity comparison, publish to a local clone |
| [`packaging-with-apm`](.apm/skills/packaging-with-apm/SKILL.md) | Packages, builds, and distributes via APM | APM manifest compilation, package distribution, migration, rollback |
| [`packaging-copilot-cowork-plugins`](.apm/skills/packaging-copilot-cowork-plugins/SKILL.md) | Packages skills as Microsoft 365 Copilot Cowork app packages | WIQD lifecycle, Claude-plugin conversion, local app-package ZIP builder, safe tenant sharing |

---

## Directory Structure

```
agent-extension-authoring/
├── .apm/
│   └── skills/
│       ├── authoring-copilot-studio-agents/
│       ├── authoring-github-workflows/
│       ├── authoring-instructions/
│       ├── authoring-plugins/
│       ├── authoring-skills/
│       ├── authoring-skills-cowork/
│       ├── authoring-subagents/
│       ├── converting-marketplace-skills/
│       ├── packaging-copilot-cowork-plugins/
│       └── packaging-with-apm/
├── .claude-plugin/
│   └── plugin.json
├── apm.yml
├── README.md
└── rules/
    └── plugin-architecture-policy.md
```

---

## Architecture & Constraints

- **Self-Contained Skills**: Each skill owns its dependencies, tests, references, and scripts directly inside `.apm/skills/<skill>/`. No shared plugin-root scripts or symlinks.
- **Portability**: No machine-specific paths; scripts run in source and installed APM layouts.
- **Verification**: Run deterministic audits (`audit_skill.py`, `audit_plugin_structure.py`, `audit.py`) before pushing changes.
