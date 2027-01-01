# Plugin Creation & Scaffolding Guide

Comprehensive reference guide for authoring, configuring, and packaging APM-native and Claude Code-compatible plugins.

## Contents

- [Overview & Workflow](#overview--workflow)
- [Choosing the Plugin Name](#choosing-the-plugin-name)
- [APM Package Manifest (`apm.yml`)](#apm-package-manifest-apmyml)
- [Claude Code Manifest (`.claude-plugin/plugin.json`)](#claude-code-manifest-claude-pluginpluginjson)
- [APM-Native Directory Layout (`.apm/`)](#apm-native-directory-layout-apm)
- [Which Loader Finds What](#which-loader-finds-what)
- [Self-Contained Skill Architecture](#self-contained-skill-architecture)
- [Marketplace Integration](#marketplace-integration)
- [Plugin Architecture Invariants](#plugin-architecture-invariants)

---

## Overview & Workflow

1. **Phase 1: Discovery & Scoping**: Determine plugin purpose, tools needed, and component taxonomy (skills, agents, hooks, MCP servers).
2. **Phase 2: Directory Scaffolding**: Run `scripts/scaffold_plugin.py` to create `apm.yml`, `.claude-plugin/plugin.json`, `.apm/skills/`, and `README.md`.
3. **Phase 3: Component Implementation**: Scaffold individual skills under `.apm/skills/` via `authoring-skills`, sub-agents under `.apm/agents/` via `authoring-subagents`, and hooks under `.apm/hooks/` via `authoring-instructions`.
4. **Phase 4: Validation**: Verify using `scripts/audit_plugin_structure.py`, `scripts/audit.py`, and the `packaging-with-apm` skill (`apm_build_pipeline.py`).

---

## Choosing the Plugin Name

A plugin name says what the group of skills is about. A skill name says what one skill does.

- **Format:** lowercase words joined by hyphens, 64 characters or fewer, the same as the folder, `apm.yml` and `plugin.json`. Avoid reserved and look-alike marketplace names (see `packaging-with-apm`).
- **Use a noun phrase.** The `-ing` style is for skills: `order-fulfilment` is a plugin, and `packing-orders` is a skill in it.
- **Cover every skill, and no more.** If the name fits only some of the skills, it is too narrow, or the plugin should be split.
- **Name the domain, not a product you may replace**, unless the plugin is only about that product.
- **Leave out filler** such as `toolkit`, `utils`, `helpers` or `plugin`.
- **One plugin that serves one project** may share the project's name. Then write "the project" or "the plugin" in the docs, so readers know which you mean.
- **Check it is free:** search the repository and the installed packages (`apm deps list --global`) for the same name.

Offer the owner one recommendation with its reason, and two or three others with why not. To change an existing name, use the [merge mode](modes/merge-plugins.md).

---

## APM Package Manifest (`apm.yml`)

Every plugin root (`plugins/<plugin>/apm.yml`) declares its APM package metadata:

```yaml
name: <plugin-name>
version: 0.1.0
description: "<description>"
author: Richard Fremmerlid
license: MIT
repository: https://github.com/richfrem/agent-plugins-skills
```

To expose the plugin from the root workspace meta-package, add a path dependency entry to the repository root `apm.yml` under `dependencies.apm`:

```yaml
dependencies:
  apm:
    - ./plugins/<plugin-name>
```

---

## Claude Code Manifest (`.claude-plugin/plugin.json`)

Every plugin's `.claude-plugin/plugin.json` must adhere to the minimal metadata schema:

```json
{
  "name": "<plugin-name>",
  "version": "0.1.0",
  "description": "<description>",
  "author": {
    "name": "richfrem",
    "email": "<contact-email>"
  },
  "repository": "https://github.com/richfrem/agent-plugins-skills",
  "license": "MIT",
  "keywords": [
    "<keyword>"
  ]
}
```

### Invariants:
- Never include `skills`, `agents`, `hooks`, or `commands` (repository rule: APM discovers them in `.apm/`).
- `author` must always be an object with `name` and optional `email`, never a string.
- No duplicate top-level keys.
- Legacy manifests (`plugin.yaml`, `__init__.py`, `symlinks.json`, `gemini-extension.json`, `.agents/ownership/`) are retired and prohibited.

---

## APM-Native Directory Layout (`.apm/`)

All deployable primitives reside inside `.apm/`:

```text
plugins/<plugin-name>/
├── .apm/
│   ├── skills/
│   │   └── <skill-name>/
│   │       ├── SKILL.md
│   │       ├── scripts/
│   │       ├── references/
│   │       ├── assets/
│   │       ├── evals/
│   │       └── tests/
│   ├── agents/
│   │   └── <agent-name>.md
│   └── hooks/
│       ├── hooks.json
│       └── <hook-script>.py
├── .claude-plugin/
│   └── plugin.json
├── apm.yml
├── README.md
└── rules/
    └── <rule-name>.md
```

- **Rules (`rules/`)**: Source governance rules are **not** deployed by APM (**SF-9**). Setup copies needed rules into `.agent/rules/`, and `AGENTS.md` lists them there.
- **No Duplicate Primitive Directories**: Never create root `skills/`, `agents/`, or `hooks/` alongside `.apm/`.

---

## Which Loader Finds What

Checked 2026-12-17 with Claude Code `2.1.351` and APM `0.40.1`.

| Loader | Looks in | An `.apm/`-only plugin |
|---|---|---|
| `apm install` | `.apm/skills/`, `.apm/agents/`, `.apm/hooks/` | Installs everything the target harness supports |
| Claude Code (`/plugin install`, `--plugin-dir`) | `skills/`, `agents/`, `hooks/` at the plugin root | Loads and passes `claude plugin validate`, with **0 skills and 0 agents** |

- Install these plugins with APM. Do not list their source folders in a Claude Code marketplace; publish a build in the native layout and check it with `claude plugin details <name>`.
- An `agents/` folder inside a skill is copied with the skill and never registered by either loader.
- Antigravity receives no agents, and Codex receives them without `tools`. A skill must still work when its agent is missing.

---

## Self-Contained Skill Architecture

Every skill in `.apm/skills/<skill-name>/` is 100% self-contained:
- Scripts, references, assets, evals, and tests live directly inside `.apm/skills/<skill-name>/` as real files.
- Do **not** place shared `scripts/`, `references/`, or `assets/` at the plugin root, and do **not** create symlinks or `symlinks.json` copy manifests.
- Never find a project by counting parent folders (`parents[6]`). An installed copy sits at another depth. Look upwards for a file only that project has, then try an environment variable, and stop with a clear message if neither works.
- When one skill needs functionality from another skill, delegate by skill name in natural language rather than importing or calling across skill directories (**SF-8**).

---

## Marketplace Integration

- When distributed via `marketplace.json`, set `"strict": true` explicitly.
- Ensure the plugin path exists in the repository before adding to the catalog.
- Verify using the `packaging-with-apm` skill (`audit_marketplace_sources.py`).

---

## Plugin Architecture Invariants

- **No Cross-Plugin Imports**: Never import Python code from another plugin.
- **Zero Symlinks**: Raw filesystem symlinks are prohibited (**SF-2**).
- **Self-Contained Skills**: Installed skills must run independently of source checkouts across all APM target harnesses (`claude`, `copilot`, `codex`, `antigravity`).
