# Tools: types, adding, identity, inputs, limits, testing

Checked on Microsoft Learn on 2026-12-07 (refresh after 2026-03-07). Base: https://learn.microsoft.com/en-us/microsoft-copilot-studio/ . Triggers are on [triggers.md](triggers.md).

## Add a tool
Agent > **Tools** > **Add a tool**; choose a type (See all shows REST API and Custom connector); Save > **Add and configure**. In a topic: Add node (+) > Add a tool, or Advanced > Send HTTP request. Shared tools can also be created once under Tools > New tool and added to several agents. With classic orchestration, tools can only be called from a topic. (add-tools-custom-agent, 11/16/2026)

| Type | Notes |
|---|---|
| Prebuilt connector | Pick actions; user or maker connection |
| Custom connector | Built from an OpenAPI file in Power Apps; must be shared across the organization |
| REST API (preview) | Upload OpenAPI JSON; auth None, API key or OAuth 2.0; each endpoint+method is its own tool (agent-extend-action-rest-api, 10/22/2026) |
| MCP server | URL, name, description; auth None, API key or OAuth 2.0; streamable transport only, SSE ended (mcp-add-existing-server-to-agent, 11/18/2026) |
| Agent flow | Deterministic multi-step; needs "When an agent calls the flow" and "Respond to the agent"; see below |
| Prompt | Single model task with its own model/tier (nlu-prompt-node, 09/12/2026) |
| Computer use | Generative orchestration only; maker or user credentials; allow-list sites; not in Microsoft Copilot / Teams (computer-use, 12/04/2026) |
| HTTP request node | Topic node: GET/POST/PATCH/PUT/DELETE, 30-second default timeout (authoring-http-node, 12/01/2026) |
| Other agents | Agents page > Add: child agent, same-environment agent, A2A, Foundry / Fabric data agents / Agents SDK (preview) (authoring-add-other-agents, 11/17/2026) |

No separate "Dataverse tool" type was found: UNVERIFIED.

## Connection references (finding or deferring)
- **Where to find a `connection_reference`:** in Power Apps > **Solutions** > open your solution > **Connection References** (**Name** column, e.g. `cr8c3_shared_sharepointonline_...`), or inspect `actions/*.mcs.yml` / `connectionreferences.mcs.yml` in an existing cloned agent from the same environment.
- **If you don't have a verified `connection_reference`:** **defer the tool**. Omit it from `design.yaml` (never invent one or leave `[Add ...]` in a deployable design), build and deploy the agent with 0 errors, then add the tool in Copilot Studio (**Agent > Tools > Add a tool**) and run `pac copilot pull` to capture the real YAML.

## Identity and consent
- Per-tool authentication: **End user** (default, caller's credentials) or **Maker-provided**. Use End user whenever access must be limited; maker credentials only for low-risk shared services, and everyone with agent access inherits that reach.
- First use: the agent shows a Connect card; user signs in; the agent retries. User-auth tools work in Teams, SharePoint, custom website and omnichannel live chat; Teams needs SSO configured. (configure-enduser-authentication, 10/14/2026)
- Agent > Settings > Connection settings lists connections and status. Using another maker's connection needs "Can use + share".
- Autonomous runs have no user to prompt: use maker authentication that needs no user input.
- Connection references for agents: no Learn statement found: UNVERIFIED.

## Inputs and outputs
- Default input fill is "Dynamically fill with AI" (asks the user if missing). **Custom value** fixes it to a literal, variable or Power Fx formula. Closed-list and regex entities are not supported as tool inputs; use a Question node.
- After running: Don't respond (default), generative response, specific response, or adaptive card (use the last two when exact text or links matter). (advanced-generative-actions, 11/09/2026)

## Descriptions, counts, confirmation
- Routing uses the description first, then the name and input/output descriptions. Short specific name; one or two sentences, present tense; say what the tool cannot do when similar tools exist.
- 128 tools per agent hard limit (each child agent its own 128); 25-30 recommended; quality drops above about 30-40 total choices (tools, topics, agents); keep chains under 15 steps.
- Clear **Allow agent to decide dynamically** to make a tool usable only from a topic or an instruction reference.
- **Ask the end user before running** (default No): set Yes for every tool that creates, changes, deletes or sends.
- Test in the Test pane with the activity map; Activity page shows history incl. autonomous runs (needs an Exchange licence); tools can be disabled with the Enabled toggle. (authoring-review-activity, 11/19/2026)

## Agent flows vs cloud flows
- Agent flows are built in Copilot Studio, deterministic, billed in Copilot Credits (13 credits per 100 actions; test runs free), cannot be shared or co-owned. Cloud flows live in Power Automate and can be converted one way. (flows-faqs, 05/26/2026; flow-agent, 06/29/2026)
- To use a flow as a tool: solution flow in the same environment, "When an agent calls the flow" trigger, "Respond to the agent" action, asynchronous response off, published, respond within 100 seconds.
- Sharing an agent does not share its flows or prompts.

## Governance (data policies)
Admins classify connectors Business / Non-business / Blocked; a violation disables Publish; blocked tools show as unavailable. Policies can block: connectors as tools (also blocks MCP), the HTTP connector (or filter endpoints), the Copilot Studio connector (blocks event triggers), skills, channel connectors, and chat without Entra sign-in. (admin-data-loss-prevention, 10/22/2026). Ask the tenant admin which are blocked before designing. GCC availability of each tool type: UNVERIFIED.
