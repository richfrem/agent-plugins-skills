# Sub-Agents Research

This document captures our accumulated knowledge and definitive specifications for **Sub-agents**.

**Source:** [Create custom subagents](https://code.claude.com/docs/en/sub-agents), rechecked 2026-12-17. Claude Code behaviour only; for other harnesses see [agent-placement.md](agent-placement.md).

## Definition
Subagents are specialized AI assistants that run in their own context window with customized system prompts, restricted tools, and independent permissions. They prevent the main conversation from drowning in exploratory actions and enforce operational boundaries.

## Creation & Structure
- Subagents are defined in Markdown files with YAML frontmatter.
- The markdown body acts as the *System Prompt* for that agent.
- During execution, the main Claude agent spawns subagents with the `Agent` tool (named `Task` before version 2.1.63; `Task(...)` still works as an alias).
- Subagents can spawn subagents, by default up to three layers below the main conversation (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`; `1` turns nesting off). To stop one agent spawning, leave `Agent` out of its `tools` or add it to `disallowedTools`.

## Core Configuration (YAML Frontmatter)
The frontmatter defines the metadata and bounds of the subagent:
- `name` (required): Unique identifier (e.g., `code-reviewer`). Included in namespace if part of a plugin.
- `description` (required): Tells the main Claude agent *when* and *why* to delegate tasks to this subagent.
- `tools`: An allowlist of specific tools (e.g., `Read, Glob, Grep`).
- `disallowedTools`: A denylist of inherited tools.
- `model`: Defaults to `inherit` from parent, but can be forced (e.g., `sonnet`, `haiku`).
- `permissionMode`: Overrides permission prompts (`default`, `acceptEdits`, `bypassPermissions`, `dontAsk`, `plan`).
- `skills`: An array of Skill names to inject into the subagent's memory pre-load.
- `memory`: Persistent memory scope (`user`, `project`, `local`) forming a `$MEMORY_DIR/MEMORY.md` directory across sessions.
- `hooks`: Component-scoped Hooks (see the hooks mode of the `authoring-instructions` skill) running explicitly for this agent's lifecycle (e.g., `PreToolUse`, `SubagentStop`).

Agents loaded from a plugin ignore `hooks`, `mcpServers`, `permissionMode` and `initialPrompt`.

## Placement: Plugin agents vs local agents

**Plugin agents** (in an installed plugin) live as **flat `.md` files** inside the plugin's `agents/` directory:
```
plugins/<plugin-name>/.apm/agents/<agent-name>.md   ✓ APM source in this repository
plugins/<plugin-name>/agents/<agent-name>.md        ✓ legacy Claude plugin layout
plugins/<plugin-name>/agents/<agent-name>/AGENT.md  ✗ wrong, not the skill layout
```

This is the **opposite** of how skills are structured. Skills require a subdirectory + `SKILL.md` filename (`skills/<name>/SKILL.md`), but agents are flat files.

**Local project agents** live in `.claude/agents/<agent-name>.md` (flat here by convention; Claude Code also scans subfolders).

Confirmed by inspecting Anthropic's official plugin examples: `feature-dev`, `code-simplifier`, `hookify`, `agent-sdk-dev` all use flat `.md` agent files.

## tools field format

The `tools` allowlist can be written as either a comma-separated string or a JSON array:
```yaml
tools: Read, Glob, Grep           # string form
tools: ["Read", "Glob", "Grep"]   # array form (also valid)
```

## Scope & Precedence
When multiple subagents share the same name, they resolve in an ordered priority:
1. **Managed settings** (organization-wide)
2. **CLI Flag** (`--agents '{...json...}'`)
3. **Project** (`.claude/agents/`)
4. **User** (`~/.claude/agents/`)
5. **Plugin** (flat `.md` files in the enabled plugin's `agents/` directory).

## Foreground vs. Background execution
- **Foreground:** Blocks the main conversation and passes permission prompts through.
- **Background:** Runs concurrently with a smaller built-in tool set but keeps MCP tools. Its permission prompts appear in the main session, naming the subagent.
- `AskUserQuestion` is removed from every subagent, foreground or background, so interviews stay in the main thread.
