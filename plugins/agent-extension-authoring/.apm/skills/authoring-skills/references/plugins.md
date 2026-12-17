# Plugins Reference

What a plugin holds, where each component goes, and which loader finds it. Checked 2026-12-17 against Claude Code `2.1.351`, APM `0.40.1` and the sources below.

## Contents

- [Two layouts](#two-layouts) • [Components](#components) • [Manifest](#manifest) • [Paths and data](#paths-and-data) • [Portability](#portability) • [Local development](#local-development) • [Sources](#sources)

## Two layouts

| | APM source (this repository) | Claude Code native |
|---|---|---|
| Components live in | `.apm/skills/`, `.apm/agents/`, `.apm/hooks/` | `skills/`, `agents/`, `hooks/hooks.json` at the plugin root |
| Found by | `apm install` | Claude Code's plugin loader (`/plugin install`, `--plugin-dir`) |
| Manifest | `apm.yml` | `.claude-plugin/plugin.json` (optional) |

**Claude Code does not look inside `.apm/`.** In a test, an `.apm/`-only plugin passed `claude plugin validate` and loaded, with 0 skills and 0 agents. Install such a plugin with APM. To offer it through a Claude Code marketplace, publish a build in the native layout, and check the count with `claude plugin details <name>`.

## Components

Native locations; under APM the same folders sit inside `.apm/` unless noted.

- **Skills**: `skills/<name>/SKILL.md`, run as `/<plugin>:<name>`.
- **Agents**: `agents/<name>.md`, beside `skills/`. An `agents/` folder inside a skill holds prompt files and registers nothing. Use the `authoring-subagents` skill to decide between the two.
- **Commands**: `commands/<name>.md` is the older format. Write new ones as skills, with `disable-model-invocation: true` when only the user should start them.
- **Hooks**: `hooks/hooks.json`, with a top-level `hooks` key.
- **MCP servers**: `.mcp.json`. **LSP servers**: `.lsp.json`, a flat map of server name to config. Both at the plugin root.
- **Not loaded**: a `CLAUDE.md` at the plugin root. Put instructions in a skill.

Agents loaded from a plugin ignore `permissionMode`, `hooks`, `mcpServers` and `initialPrompt`. Ship hooks and servers as plugin components instead.

## Manifest

Only `name` is required: kebab-case, not starting with `claude-` or `anthropic-`.

```json
{
  "name": "plugin-name",
  "version": "0.1.0",
  "description": "What the plugin does",
  "author": { "name": "Author Name" }
}
```

- `author` is an object: `name`, with optional `email` and `url`.
- Other metadata: `homepage`, `repository`, `license`, `keywords`.
- `dependencies` lists plugins that must be enabled for this one. Skills still never import code from another plugin.
- Component keys hold **paths starting with `./`**, not lists of names. `skills` adds to the default scan; `agents` (files only, not folders) and `commands` replace it; `hooks` and `mcpServers` merge.
- **Repository rule, stricter than Claude Code:** do not declare `skills`, `agents`, `hooks` or `commands` at all. The plugin auditors report them as errors.

## Paths and data

- `${CLAUDE_PLUGIN_ROOT}`: install folder; changes with each update, so never store state there.
- `${CLAUDE_PLUGIN_DATA}`: survives updates; use it for caches and installed dependencies.
- Both are Claude Code only. For skills that run on several harnesses, use paths relative to the skill.

## Portability

| Component | Claude Code | Copilot | Codex | Antigravity |
|---|---|---|---|---|
| Skills | yes | yes | yes | yes |
| Agents (through APM) | yes | yes | yes, as TOML without `tools` | no |

If something must work everywhere, make it a skill that does not depend on an agent being installed.

## Local development

- Load a native-layout plugin with `claude --plugin-dir ./my-plugin`; run `/reload-plugins` after a change.
- Check it with `claude plugin validate ./my-plugin`, then `claude plugin details <name>` for the component count. A pass from `validate` alone does not show that anything loads.

## Sources

- [Plugin components](https://code.claude.com/docs/en/plugins/components) and [manifest reference](https://code.claude.com/docs/en/plugins-reference)
- [APM: create a package](https://microsoft.github.io/apm/producer/create-a-package/)
