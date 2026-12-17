# Where Agents and Role Prompts Belong

Decides whether a role goes in the package's `agents/` folder or inside a skill. Checked 2026-12-17 against the sources below and a fixture install with APM `0.40.1`.

## Contents

- [Two different things](#two-different-things) • [Decision](#decision) • [What APM deploys](#what-apm-deploys) • [Portability limits](#portability-limits) • [Rules for a skill that delegates](#rules-for-a-skill-that-delegates) • [Sources](#sources)

## Two different things

| | Registered agent | Skill-bundled role prompt |
|---|---|---|
| Source | `plugins/<plugin>/.apm/agents/<name>.md`, beside `.apm/skills/` | `references/<role>-prompt.md` (or `agents/<role>.md`) inside the skill |
| Found by the harness | Yes, by name and description | No. It is a plain file that `SKILL.md` tells a worker to read |
| Own tool limits and model | Yes, where the harness supports them | No. It gets whatever the generic worker has |
| Standing context cost | Its description, in every session | None until the skill reads it |
| Reuse | Any skill or user | Only its own skill |
| Travels with the skill alone | No | Yes |

Anthropic's `skill-creator` uses the second form: its `agents/` folder holds grader, comparator and analyzer prompts that `SKILL.md` passes to spawned workers. An `agents/` folder inside a skill does not register agents.

## Decision

1. Needs back-and-forth with the user: neither. Keep it in the skill, in the main thread.
2. Only a tone or job title: neither. Write it as skill instructions.
3. Needs an enforced tool limit, or is useful outside one skill: registered agent.
4. Isolated or independent work used by one skill, with no enforced tool limit: role prompt in that skill. Prefer `references/`, the folder the Agent Skills specification and APM both describe for such material; `agents/` is allowed but easily mistaken for registration.
5. Before adding a registered agent, check whether an installed reviewer already covers the role.

## What APM deploys

| Source | Result |
|---|---|
| `.apm/agents/<name>.md` or `<name>.agent.md` | `.claude/agents/<name>.md`, `.github/agents/<name>.agent.md`, `.codex/agents/<name>.toml` |
| `.apm/skills/<skill>/agents/<role>.md` | Copied inside the skill folder only; not registered for any target |
| Either form, Antigravity target | No agent deployed, so the skill must also work without one |

APM documentation uses the `.agent.md` suffix; plain `.md` deployed identically in the fixture. This repository uses plain `.md`.

## Portability limits

- **Codex ignores `tools`.** APM drops the field with a warning. Codex takes its sandbox from the parent turn, so "read-only" in the prompt is a request there, not a limit.
- **Codex receives `model` as written.** APM `0.40.1` wrote `model = "inherit"` into the TOML and warned that it is not a Codex model. Codex inherits the parent model when the key is absent. Whether it rejects the literal `inherit` was not tested.
- **Claude Code ignores `hooks`, `mcpServers`, `permissionMode` and `initialPrompt`** in agents loaded from a plugin.
- Never rely on an agent's tool limit as the only safeguard. Put the check in a script that every harness runs.

## Rules for a skill that delegates

1. Name the agent, and say what to do when it is not installed: give a generic worker the bundled prompt, or do the step inline.
2. Keep one copy of the instructions. If an agent and a skill prompt both exist, the agent holds the role and limits and the skill supplies the task prompt at dispatch.
3. Gate the result with a script, not with trust in the worker.

## Sources

- [Claude Code: subagents](https://code.claude.com/docs/en/sub-agents), [skills](https://code.claude.com/docs/en/skills), [plugin reference](https://code.claude.com/docs/en/plugins-reference)
- [Agent Skills specification](https://agentskills.io/specification)
- [APM: package authoring](https://github.com/microsoft/apm/blob/main/packages/apm-guide/.apm/skills/apm-usage/package-authoring.md)
- [Codex: subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- [GitHub Copilot: custom agents configuration](https://docs.github.com/en/copilot/reference/custom-agents-configuration)
