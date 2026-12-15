---
name: authoring-copilot-studio-agents
description: >
  Designs, builds and validates Microsoft Copilot Studio agents as ready-to-load YAML files: interviews the
  user, confirms the conversation design with a Mermaid diagram, then builds and schema-validates the agent
  with a sandbox handoff. Also copies, downloads and pushes local agent workspaces (dry run first, owner-run
  live) and learns templates from exported agents. Use for "create a Copilot Studio agent", "design an agent
  for", "agent factory", "copy an agent", "turn this process into a Copilot Studio agent" or "build agent
  templates". Not for running or chatting with an existing agent, scheduled or event-triggered automation (use
  automation), agent skills or plugins (use authoring-skills or authoring-plugins), sub-agents (use
  authoring-subagents), Cowork packages (use packaging-copilot-cowork-plugins) or apps (use app-generation).
metadata:
  pluginTitleId: T_f063c56d-58a5-267f-6a73-6e5880355254
  publishedAt: "2026-12-07T23:22:15Z"
---
# Copilot Studio agent factory (v1.14)

Interviews the user, confirms the design as a Mermaid diagram, then builds and validates a classic
(standard-harness) Copilot Studio agent as YAML files plus a sandbox handoff, all from one design file.

## When NOT to Use

| Request | Use instead |
|---|---|
| Scheduled or event-triggered automation, agent flows | use automation instead |
| Creating or auditing Cowork skills or plugins | use skills instead, or authoring-skills-cowork |
| Apps, trackers, forms; documents about an agent | use app-generation, docx or pptx instead |
| New-experience agents, Agent Builder, running or chatting with agents | not supported (billing.md) |
| The factory itself loading an agent into an environment | not done by the factory: the sandbox owner loads it with `pac` or `scripts/deploy_agent.py` ([deploy-with-pac.md](references/deploy-with-pac.md)) |

## Workflow

1. **Read first:** Open [index.md](references/index.md), [guide.md](references/guide.md) (operating rules, interview, design format, new-harness conversion), [deploy-with-pac.md](references/deploy-with-pac.md), and [integration-patterns.md](references/integration-patterns.md) §0 before answering.
2. **Converting a new-harness (`cliagent-*`) export?** Follow `guide.md` ("Workflow: convert a new-harness agent to standard"): run `extract_patterns.py <export> --to-design <file>`, review `guardrails.conversion_notes` (`behaviors/*` skills and `WorkIQ`/`iqCapability` tools have no standard equivalent), defer any tool without a verified `connection_reference`, then go to step 3/5.
3. **New agent interview:** Interview in rounds of ≤4 questions, interactively: purpose, knowledge sources, tools, triggers, model, web search, special instructions (questions and defaults in [interview-question-bank.md](references/interview-question-bank.md); limits in knowledge-limits.md); start the design with `build_agent.py --new-design <type> <file>`.
4. **Diagram & guardrails:** Draw it with `spec_to_mermaid.py`; revise until the user approves the diagram. Ask the guardrail and cost questions (platform.md §6 and billing.md) and add 3–6 tests.
5. **Build:** `build_agent.py <design> --out <dir> --zip`. Exit 2 = design error, 1 = validation errors (fix the design, never the YAML; no zip is written on errors), 0 = ready.
6. **Deploy (new or existing):**
   - **New agent:** `deploy_agent.py` (validates `overlay/` first before `init`, pulls cloud defaults, applies overlay, copies knowledge, validates, pushes; dry run by default). See [deploy-with-pac.md](references/deploy-with-pac.md).
   - **Existing agent / redeploy / "server changed":** `redeploy_existing.py` (pre-flight validate → pull → conflict/stale check → overlay → validate → push → optional publish using the agent GUID from `.mcs/conn.json`; dry run by default).
   - **Failures:** follow [recovery-runbook.md](references/recovery-runbook.md).
7. **Publish & evaluate:** Publish with `pac copilot publish --bot <AGENT-GUID> --environment <ENV-ID>` (schema names can fail; see [publish-paths.md](references/publish-paths.md)) or Studio **Publish**, confirm Knowledge shows **Ready**, select the model (**GPT-6 Luna: Quick response**), and run `tests.csv` ([evaluate-in-studio.md](references/evaluate-in-studio.md)).
8. **Other operations:** `download_agents.py` / `push_agents.py` ([download-agents.md](references/download-agents.md)); `copy_agent.py` / `create_agent_online.py` ([copy-agent.md](references/copy-agent.md)); `extract_patterns.py` for exports; after changing this skill run `--selftest`.

```bash
python3 scripts/build_agent.py --new-design knowledge-qa work/x.design.yaml
python3 scripts/spec_to_mermaid.py work/x.design.yaml
python3 scripts/build_agent.py work/x.design.yaml --out work/out --zip
python3 scripts/download_agents.py list --environment <ENV-ID> --login      # owner runs; read-only
python3 scripts/deploy_agent.py <bundle> --environment <ENV-ID> --name "<Name>" --publisher-prefix <p> --schema-name <s> --workdir <empty>   # dry run
```

If `scripts/` is not on disk, read the files with the file viewer and copy `scripts/` and `assets/`
to `/tmp/factory/` with the same layout, then run from there. Needs PyYAML and Jinja2.

## Output

Reply in markdown: the approved diagram, then 3–5 bullets (purpose; topic, knowledge and tool counts;
validation counts; cost drivers; the owner's next step; open placeholders) and the zip's name.

## Guardrails

- **Read before answering:** Always read `references/index.md`, `references/guide.md`, and `references/deploy-with-pac.md` before answering or designing.
- **Never invent tools or connection references:** Never invent operation ids, connection references, prefixes, mailboxes, URLs, rates or features. Defer any tool or connection reference that cannot be verified/validated (omit it from the design, build cleanly with 0 errors, add it in Studio and `pac copilot pull`) instead of leaving `[Add …]` placeholders or stopping on it.
- **Don't ask what files already answer:** Read the exported agent files (`settings.mcs.yml`, `capabilities/`, `topics/`, `.mcs/conn.json`, `agent-design.yaml`) before asking the user.
- **State what you checked and what you didn't:** Never assume online state, never claim an agent is in an environment, and never run `pac`, `deploy_agent.py --execute`, `redeploy_existing.py --execute`, `push_agents.py --execute` or `download_agents.py` against an environment yourself.
- **If you cannot run scripts (sandboxed shell):** Give the owner **one complete PowerShell script with variables** (`$EnvId`, `$AgentName`, `$SchemaName`, `$BundleDir`, `$WorkDir`), not piecemeal commands. For multi-flag commands (especially loops), pass arguments via a PowerShell `@(...)` array (`python @cmdArgs`) so terminal line-wrapping never splits `--execute --confirm-token` across lines. Confirm the target agent name in every command.
- Never hand over a command that still contains a `<placeholder>`.
- Always confirm the Mermaid design before building (for new interactive designs); confirm before overwriting a design or skill file.
- Default to general knowledge off, tools as Invoker, and confirmation before any tool that changes data.
- Always design deterministic first, use the cheapest capable model and small indexed knowledge pages; don't put personal information in designs.
- Always report the validator's counts honestly; never deliver a build with errors.
- Always state cost drivers from billing.md; refresh facts older than 90 days from Microsoft Learn.
- If a script fails, a library is missing or a kind is unknown, stop and follow the failure table in guide.md.
- Ask before changing this skill's files.
- Never put `.mmd` files in this skill folder: Microsoft 365 Copilot rejects the share. Embed Mermaid in `.md` pages in a ```mermaid fence.
