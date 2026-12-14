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

1. Open [index.md](references/index.md) and read [guide.md](references/guide.md) (operating rules, interview, design format) and [integration-patterns.md](references/integration-patterns.md) §0; billing and file rules are in [platform.md](references/platform.md).
2. Interview in rounds of ≤4 questions, interactively: purpose, knowledge sources, tools, triggers, model, web search, special instructions (questions and defaults in [interview-question-bank.md](references/interview-question-bank.md); limits in knowledge-limits.md); start the design with `build_agent.py --new-design <type> <file>`.
3. Draw it with `spec_to_mermaid.py`; revise until the user approves the diagram.
4. Ask the guardrail and cost questions (platform.md §6 and billing.md) and add 3–6 tests.
5. Build: exit 2 = design error, 1 = validation errors (fix the design, never the YAML), 0 = ready.
6. Deliver the zip and walk the owner through [deploy-with-pac.md](references/deploy-with-pac.md) (unzip, install `pac`, load; the scripted route is `deploy_agent.py`, which does init, overlay, knowledge, validate and push in one command, dry run first; the page embeds the step diagram) and, for other routes, [publish-paths.md](references/publish-paths.md) (pac publish, browser solution import, manifest upload); uploaded-file knowledge is deployed by copying the files into the workspace `knowledge/files/` and pushing (verified, knowledge-sources.md); never call an agent operational until its knowledge files show Ready and `tests.csv` has been run; once the owner loads it, run `tests.csv`; for a failing topic follow [refine-in-studio.md](references/refine-in-studio.md) (code editor, Microsoft 365 Copilot chat, retest) and then fix in the design.
7. After pushing, publish (`pac copilot publish --bot <schema-or-id> --environment <ENV-ID>` or Studio Publish; publish-paths.md), run Studio Evaluation ([evaluate-in-studio.md](references/evaluate-in-studio.md) with [evaluation-import-template.csv](assets/evaluation-import-template.csv)), and debug a failing test in this order, stopping at the first cause: validator and pull, knowledge Ready, which topic fired, topic branches, knowledge-search step, agent instructions, model last. Work one topic at a time, paste only that topic's YAML, and port every fix into the design ([refine-in-studio.md](references/refine-in-studio.md), with its diagram).
8. To fetch existing agents from an environment (backup, patterns, re-sync) give the owner `download_agents.py`, and `push_agents.py` to send hand-edited clones back (all owner-run, dry run first; [download-agents.md](references/download-agents.md)); `copy_agent.py` makes a local unbound copy to modify and `create_agent_online.py` creates that copy online, owner-run ([copy-agent.md](references/copy-agent.md)); for exported agents run `extract_patterns.py` (platform.md §4); after changing this skill run `--selftest`.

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

- Never invent operation ids, connection names, prefixes, mailboxes, URLs, rates or features; never fabricate. Leave `[Add …]` and ask.
- Always confirm the Mermaid design before building; confirm before overwriting a design or skill file.
- Never claim an agent is in an environment, and never run `pac`, `deploy_agent.py --execute`, `push_agents.py --execute` or `download_agents.py` against one yourself; the sandbox owner runs them (references/deploy-with-pac.md). Never hand over a command that still contains a `<placeholder>`.
- Default to general knowledge off, tools as Invoker, and confirmation before any tool that changes data.
- Always design deterministic first, use the cheapest capable model and small indexed knowledge pages; don't put personal information in designs.
- Always report the validator's counts honestly; never deliver a build with non-placeholder errors.
- Always state cost drivers from billing.md; refresh facts older than 90 days from Microsoft Learn.
- If a script fails, a library is missing or a kind is unknown, stop and follow the failure table in guide.md.
- Ask before changing this skill's files.
- Never put `.mmd` files in this skill folder: Microsoft 365 Copilot rejects the share. Embed Mermaid in `.md` pages in a ```mermaid fence.
