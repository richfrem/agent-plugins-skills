# Reference index

Small titled pages, one topic each. Open only the page the current question needs.

| Page | Use it when |
|---|---|
| [guide.md](guide.md) | Operating rules, interview flow, design file format and step types (read first) |
| [interview-question-bank.md](interview-question-bank.md) | Running the interactive rounds: knowledge, tools, triggers, model, instructions, with options and defaults |
| [knowledge-sources.md](knowledge-sources.md) | Choosing and adding knowledge sources; web search and general knowledge; retrieval quality |
| [knowledge-limits.md](knowledge-limits.md) | Checking size, count and format limits for each source |
| [tools.md](tools.md) | Adding tools: connectors, REST, MCP, flows, prompts; identity, inputs, confirmation, governance |
| [triggers.md](triggers.md) | Event and schedule triggers, run-as identity, cost |
| [models.md](models.md) | Picking the agent model, cheapest-model testing, cost of reasoning models |
| [integration-patterns.md](integration-patterns.md) | Choosing patterns: knowledge, tools, MCP, Foundry, agent flows |
| [billing.md](billing.md) | Classic vs new experience, Copilot Credits, who pays, cost drivers |
| [platform.md](platform.md) | File format rules, concepts, loading and testing, BC Government checklist, changelog |
| [deploy-with-pac.md](deploy-with-pac.md) | Unzipping, installing pac, loading the agent, what Studio shows at each stage, troubleshooting; includes the Mermaid diagram of the pac steps |
| [recovery-runbook.md](recovery-runbook.md) | PowerShell recovery steps for empty online agent, "server changed", pull conflicts, stale files, and schema-name publish/clone failures |
| [download-agents.md](download-agents.md) | Listing and cloning existing agents (`download_agents.py`) and pushing edited clones back (`push_agents.py`): backup, patterns, re-sync, round trip |
| [copy-agent.md](copy-agent.md) | Making a local, unbound copy of a cloned agent to modify (`copy_agent.py`), what it rewrites, and creating it online with `create_agent_online.py` (owner-run) |
| [refine-in-studio.md](refine-in-studio.md) | After publishing: fix a failing topic via the code editor and Microsoft 365 Copilot chat, then sync back to the design; includes the Mermaid diagram of the loop |
| [publish-paths.md](publish-paths.md) | Alternative publishing: pac publish, browser solution import, Teams/Microsoft Copilot distribution and the admin-centre Upload agent screen |

Freshness: pages marked "checked on" a date must be refreshed from Microsoft Learn after 90 days; model names change fastest, so always confirm against the picker in the agent.

No `.mmd` files in this skill: Microsoft 365 Copilot refuses to share a skill folder that contains them. Embed Mermaid in a `.md` page inside a ```mermaid fence.
