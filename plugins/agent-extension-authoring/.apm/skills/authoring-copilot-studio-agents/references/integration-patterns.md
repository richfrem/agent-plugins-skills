# Integration patterns: knowledge, tools, connectors, MCP, Foundry, skills

General patterns for **standard-harness (classic experience)** Copilot Studio agents, checked against
Microsoft Learn pages updated Aug–Dec 2026 (research 2026-12-03). **UNVERIFIED** = not confirmed on an
official page; **SCHEMA-ONLY** = present in Microsoft's YAML authoring schema but not documented on Learn
(test in the sandbox before relying on it). Refresh anything older than 90 days.

## Design principles: cost and consistency (team rules)

Apply these before choosing any pattern below. They come from the team's skill-design practice; the
supporting Copilot Studio facts are from Microsoft Learn (rates in billing.md).

1. **Deterministic first.** Anything with a fixed answer or fixed order goes in topics, Power Fx,
   connector/HTTP calls from topics or agent flows, not in generative steps. Deterministic steps give the
   same result every time, are testable, and cost less: a classic answer is 1 credit, a generative answer 2,
   each orchestrator tool call or topic hop 5; agent flows started by the agent are free for Microsoft 365
   Copilot users. Use generative orchestration and generative answers for language and judgement only
   (understanding the request, summarising, phrasing).
2. **Cheapest model that does the job.** Default to the standard (non-reasoning) model; reasoning models
   add 10 credits per 1,000 tokens on top of feature rates. For prompt tools use the basic tier for
   classification and extraction, standard only when tests show basic fails, premium only with evidence.
   Upgrade per task, not per agent, and record why.
3. **Structure the knowledge.** Prefer many small, well-titled pages (HTML, Markdown or short DOCX), one
   topic each, plus an index page, over one 200–300 page PDF or Word file. Why: retrieval works on passages,
   so small focused pages give more precise answers and citations, fewer tokens per answer, faster
   re-indexing when one section changes, clear ownership per page, and they stay under the 7 MB per-file
   limit that applies without Microsoft 365 Copilot licences. Use headings, short sections, descriptive
   titles and alt-text; describe each knowledge source by what its pages cover.

The build checks 2 and 3 and lists the results in each agent's HANDOFF.md under **Design checks**.

## 0. Choosing a pattern

| The agent needs to… | Use | Not |
|---|---|---|
| Answer from internal documents, respecting permissions | SharePoint knowledge (URL, folder-scoped) | Uploaded files (everyone with agent access sees them) |
| Answer from a fixed, public-to-all set of files | Uploaded files | |
| Answer from business records | Dataverse knowledge (≤15 tables/source) or a lookup tool | Uploading exports |
| Answer from your own vector index | Azure AI Search knowledge (one vector index; not user-trimmed) | |
| Do one thing in a known system | Prebuilt connector tool | Custom code |
| Call an internal REST API, reused across agents | Custom connector (OpenAPI) | HTTP node copies in many topics |
| Make one precise call in a fixed step | HTTP request node in a topic | Letting the orchestrator decide |
| Run multi-step deterministic logic, approvals, shaping | Agent flow ("When an agent calls the flow" + "Respond to the agent") | Long chains of tool calls |
| Use a set of tools that's centrally managed and shared by many agents | MCP server | One-off connector duplication |
| Delegate to an agent with its own logic and lifecycle | Connected agent (Copilot Studio, Foundry, A2A, Agents SDK) | Child agent |
| Split a big agent into areas with no separate deployment | Child agents | Connected agents |
| Do a single model task (classify, summarise, extract) | Prompt tool (optionally a Foundry model) | A topic full of logic |
| Enforce an exact sequence of questions/steps | Topics (redirect-only sub-topics), tools called from topics | Instructions alone |
| Reusable *procedures* loaded only when relevant (SKILL.md) | Agent skills: **new harness only** | Not available on standard harness |

Rules of thumb (Learn): ~25–30 tools per agent recommended (128 max; each child agent its own 128);
keep chained calls under ~15; consider splitting into connected agents above ~30–40 choices of action.

## 1. Knowledge sources

| Source | Auth / trimming | Key limits |
|---|---|---|
| Public website | None; must be Bing-indexed | ≤2 path levels; 25 sites (generative), 4 (classic) |
| SharePoint URL (live search) | Signed-in user's Entra ID; user needs Read | DOCX/PPTX/PDF; files <7 MB unless the tenant has M365 Copilot licences (then up to 200/512 MB with tenant graph grounding); 25 URLs |
| SharePoint/OneDrive files via "Upload file" (synced into Dataverse) | User's access checked | 1,000 files, 50 folders, 512 MB; syncs every 4–6 h; page-level PDF citations |
| SharePoint lists | User credentials | First 2,048 rows only |
| Uploaded files | **No trimming**: anyone who can use the agent | 500 files, 512 MB; no encrypted files; static until re-uploaded |
| Dataverse | "Authenticate with Microsoft" only | 15 tables/source; index costs Dataverse capacity |
| Microsoft 365 Copilot (Graph) connectors, Salesforce/ServiceNow/Confluence/Zendesk | Source permissions / user credentials | Admin must configure; published articles only |
| Real-time Power Platform connectors (preview) | User's own tokens | Only metadata indexed |
| Azure AI Search | Key / service principal / Entra; **not user-trimmed** | One vector index |

How retrieval works: query rewritten from conversation history → retrieval → summary with citations →
grounding check, with moderation throughout. Topic-level sources (generative answers node) take precedence;
with "Search only selected sources" there's no fallback to agent-level sources. Above 25 sources a model
pre-filters **by description**. Custom data, Bing Custom Search and Azure OpenAI "on your data" work only
inside a topic's generative answers node (Classic data), not as agent-level knowledge under generative
orchestration.

Patterns
* Fix SharePoint permissions and sensitivity labels **first**: trimming relies on them.
* Register **folder-level** URLs (subfolders included; never parent/sibling folders).
* Specific name + description per source; split sources by audience or domain.
* One source with a **variable in the URL** (global variable) instead of many near-duplicates.
* Per-source `triggerCondition` (Power Fx) to enable sources per user/context; `=false` = topic-only
  (YAML-only feature; the UI shows a toggle and may drop custom expressions).
* Keep "allow ungrounded responses" off, and tell the agent to always cite; don't force rigid output
  formats (they suppress citations). Customised answers in Teams need your own citation rendering.
* Content: DOCX/PPTX/PDF, unencrypted, alt-text on images, split big files.

Gotchas: SPFx/classic ASPX pages ignored; "which file…"/"list the files" questions fail; labelled or
password-protected files show *Ready* but return nothing; no SharePoint answers for guests with SSO;
auto sign-in not in Teams group chats/channels; Restricted SharePoint Search blocks SharePoint
knowledge; importing an agent doesn't trigger knowledge processing; XLSX analytics weak (no code).

## 2. Tool calling under generative orchestration

* **Selection** uses names and descriptions first, then input/output names and descriptions, for topics,
  tools, child and connected agents alike. Overlapping descriptions mean unpredictable choices.
* **Plans** can call several components in sequence in one turn; outputs can feed later inputs (from
  conversation, earlier outputs or user profile). The standard harness doesn't re-plan after a failure.
  *End all topics* cancels the rest of the plan. *A plan completes* trigger fires afterwards.
* **Instructions**: use for hints in ambiguous cases; reference tools with "/" (helps beyond ~5 tools).
  Anti-patterns: naming tools that don't exist, changing citation/search behaviour, vague wording.
* **Inputs**: default "AI fills from conversation, asks if missing" (question text generated from the
  description). Input descriptions are *instructions to the orchestrator*. Use **Custom value** (fixed,
  variable or Power Fx) for constants. Closed-list/regex entities aren't supported as tool/topic inputs;
  use a Question node.
* **Confirmation**: "Ask the end user before running" is off by default. **Turn it on for every write.**
* **Outputs**: completion = don't respond (default) · generate with AI · send specific response · adaptive
  card. Use specific response/card when links or values must be exact. Choose which outputs the agent sees.
  Topics that answer should return an "answered" output so the orchestrator doesn't answer twice.
* **Determinism**: turn off "allow agent to decide dynamically" and call the tool from a topic.
* **Errors**: *Raise error* → On Error topic (no retry); *Continue on error* → handle status/body
  variables yourself. Wrap flaky connectors in a flow.
* **Limits**: payload 5 MB (450 KB GCC); everything must fit the model context; model response stream
  times out at 5 min; flows must answer within ~100 s (express mode: 2 min). Design for <100 s.
* **Safety**: user and cross-domain prompt-injection (XPIA) blocking is on by default; optional external
  threat detection can vet each planned tool call. Treat tool output as untrusted input.
* **Prompt tools**: single-turn model calls (classify, summarise, extract), optional Dataverse/knowledge
  grounding and code interpreter; give the prompt a "not found" way out. Not on the new harness.
* **Computer use**: only for systems without an API; 5 credits/step (15 premium), never covered by the
  M365 Copilot licence; allow-lists, human oversight, dedicated machines.
* **Autonomous triggers**: maker credentials only; every payload billed like a message; restrict tools
  and parameters; admins can block triggers.
* **Testing**: activity map (plan vs what the user saw); evaluations (≤100 cases, can be generated from
  knowledge; run as the signed-in user, so test several personas; CI/CD capable).

## 3. Connectors, custom connectors, HTTP and agent flows

| Option | Use when | Auth | Cost (standard harness, unlicensed users) |
|---|---|---|---|
| Prebuilt connector tool | Connector already covers the operation | User (default) or maker | Agent action 5 |
| Custom connector (OpenAPI) | Internal API behind a gateway, reused | OAuth/Entra, API key, managed identity (federated credential) | Agent action 5 |
| REST API tool (preview) | Quick OpenAPI import | None/API key/OAuth 2.0 | Agent action 5 |
| HTTP request node (topic only) | One deterministic call, full header/body control | Headers you set (APIM key, bearer) | UNVERIFIED (topic charge) |
| Agent flow | Multi-step deterministic logic | Flow's connections | 13 per 100 flow actions; **free for M365 Copilot users** via "When an agent calls the flow" |
| Power Automate cloud flow | Existing flows / Power Automate licensing | Flow connections | Power Automate licence + request limits |

Patterns and gotchas
* Agent flow prerequisites: trigger "When an agent calls the flow", action "Respond to the agent",
  **asynchronous response off**, published. Converting a cloud flow to an agent flow is one-way and moves
  billing to Copilot Studio capacity.
* Topic-called flow = 1 classic answer + flow actions; orchestrator-called = 1 action + flow actions.
  When capacity runs out, new agent flow runs are blocked but the agent keeps answering.
* **Teams**: configure Entra ID SSO or user-authenticated tools always fail in Teams. "Authenticate with
  Microsoft" gives no `User.AccessToken`; use manual authentication if an HTTP node needs the user's token.
* Secrets: Key Vault-backed environment variables (grant Copilot Studio's app *Key Vault Secrets User*;
  scope with AllowedEnvironments/AllowedAgents tags). Anyone who can edit the agent can reveal the value.
* HTTP node: GET/POST/PATCH/PUT/DELETE, 30 s default timeout, *Continue on error* recommended.
* SharePoint OData quoting: TaskDialog input `propertyName: "'$filter'"`; topic node `parameters/$filter`;
  filter person columns via `/EMail`; confirm internal column names.
* ALM: flows, connection references, environment variables in solutions.

## 4. MCP servers

* Add via **Tools → Add tool → Model Context Protocol** (recommended) or a custom connector (OpenAPI with
  `x-ms-agentic-protocol: mcp-streamable-1.0` on the POST). **Streamable HTTP only** (SSE unsupported
  since Aug 2025). **Generative orchestration required.** Each server is a Power Platform connector, so
  DLP, maker-credential and VNet rules apply. Microsoft-built servers (Dataverse, Dynamics, DevOps,
  GitHub…) are added the same way. Microsoft 365 app-specific MCP tools are legacy: don't use them for new work.
* Auth: none · API key (header/query) · OAuth 2.0 (dynamic discovery = simplest; dynamic; manual). Add the
  callback URL to the app registration. Connection runs as **user** (restricts data) or **author**.
  Admins can block maker credentials (breaks autonomous use). Teams needs Entra SSO.
* Supported: **tools and resources** (resources only as tool outputs); **no MCP prompts**. All tools on by
  default: turn off *Allow all* so new server tools stay off until reviewed; publish after toggling.
* Routing uses the server description plus each tool's name/description, so write them as routing text.
* Limits/gotchas: 5 MB payload; tool-list changes take **12–24 h** to appear (no manual refresh); single
  `type` per schema property, no `$ref` inputs, enums treated as strings, integer `exclusiveMinimum` breaks;
  page/filter big results server-side.
* Governance: blocking the connector blocks all its MCP tools; tenant tool approvals in the M365 admin
  center; Purview audit. API Management in front of a custom server (auth, rate limits, monitoring) is a
  sound pattern but not a documented Copilot Studio requirement. Private-endpoint reach for custom MCP
  connectors: UNVERIFIED.
* Cost: likely an agent action (5) per call for unlicensed users (UNVERIFIED for MCP specifically); some
  servers meter separately (e.g. Dataverse MCP search).
* YAML: `TaskDialog` → `InvokeExternalAgentTaskAction` + `operationDetails.kind: ModelContextProtocolMetadata`
  (Microsoft template). **SCHEMA-ONLY**: per-tool selection (`tools: UseSpecificTools`), approval modes
  (`AlwaysRequireMCPApproval`/`NeverRequireMCPApproval`), elicitation, and an in-topic node
  `InvokeMcpToolAction` (server + tool name). Create the connection in the UI, then pull the YAML.

## 5. Microsoft Foundry

| Pattern | Use when | Status |
|---|---|---|
| Connected Foundry agent | The Foundry agent owns its logic, tools, lifecycle | Preview |
| A2A / Microsoft 365 Agents SDK agent | Agent built in any framework speaking A2A or Activity protocol | SDK preview; A2A GA UNVERIFIED |
| Foundry model in a prompt tool (BYOM) | A task needs a specific catalog model | Available |
| Azure AI Search knowledge | Own vector index | Available |
| Azure OpenAI "on your data" (topic node) | Legacy RAG | Preview |
| HTTP node / custom connector / flow via API Management | Full control, gateway policies (e.g. PII redaction), private network | Available |

* **Connected Foundry agent**: Agents → add → Microsoft Foundry → project endpoint + agent ID. The agent must
  be from the **new Foundry portal** (else 404) and have its **Activity endpoint enabled** (programmatic
  only on the standard harness; else 400 at runtime). May need sharing separately with users.
* **A2A**: give the agent's **endpoint URL, not the agent card URL**; auth none/API key/OAuth; built on
  custom-connector infrastructure, so on-prem/VNet reachable. **The full chat history is sent**: redact PII
  at the receiver or gateway. Agents SDK agents: messaging endpoint (`/api/messages`).
* **Multi-agent limits**: an agent with its own connected agents can't itself be connected; citations may
  be lost across agents; connected agents needing sign-in are blocked under generic OAuth passthrough;
  connected agents need distinct, non-overlapping descriptions.
* **Reverse direction**: code (e.g. Microsoft Agent Framework) can call a published Copilot Studio agent;
  standard harness supports **delegated access only**.
* **BYOM in prompts**: endpoint must end in `/chat/completions`; GPT-5-family models not supported for
  prompt BYOM; tokens billed in Azure (two meters). No documented Foundry option for the agent's *main*
  orchestration model on the standard harness (UNVERIFIED). Cross-geo models can move data out of region
  (admin setting). Whether built-in BYOM can route through API Management: UNVERIFIED. If anonymisation or
  gateway policy is mandatory, call the model through **APIM via HTTP node/custom connector/flow**.
* **Network**: Power Platform VNet support (Managed Environment, delegated subnet) covers custom connectors
  and "HTTP with Entra ID (preauthorized)"; **Canadian environments need delegated subnets in both
  Canada Central and Canada East**; enabling VNet can break calls to public endpoints.
* **Safety**: Copilot Studio moderation (default High) covers built-in models; for BYOM apply RAI/content
  safety in Foundry; you own connected agents' behaviour.
* YAML: `InvokeConnectedAgentTaskAction` (another Copilot Studio agent, `botSchemaName`); child agents
  `AgentDialog`. **SCHEMA-ONLY**: `InvokeExternalAgentTaskAction` with `AgentToAgentProtocolMetadata` (A2A)
  or `ActivityProtocolMetadata`; `AzureAISearchSource`; `InvokeCustomModelAction`. Create in the UI, then pull.

## 6. "Skills": six different things

| Meaning | What / where | For this factory |
|---|---|---|
| Copilot Studio **agent skills** | SKILL.md (name + one-line description + instructions; optional scripts/resources), loaded on demand; Python sandbox, no internet | **New harness only.** Not generated |
| **Azure Bot Service skills** | Code-based (Bot Framework SDK ≥4.12 / Agents SDK ≥1.0), registered by manifest, called from topics | Legacy; standard harness |
| Microsoft 365 plugin / declarative-agent skills | SKILL.md packages in Copilot Chat / declarative agents | Different product |
| Microsoft Agent Framework skills | `SkillsProvider` in code; scripts via your runner | Code agents |
| Open Agent Skills (GitHub Copilot, Cowork) | SKILL.md folders | Tools like this one |
| A2A agent card `skills[]` | Capability labels for discovery; not executable | Metadata only |

**Standard-harness equivalents** for modularity: bite-size redirect-only topics (procedures), child agents
(same deployment), connected agents (separate owner/ALM/reuse), prompts (single model call), agent flows
(deterministic operations), component collections (share topics/knowledge/tools across agents).

Skill-writing patterns (useful for topics and instructions too): the "every turn" test (always relevant →
instructions; sometimes → skill/topic); descriptions in users' words with "use when / not for";
one job each, no overlapping triggers; deterministic checks in scripts or flows; side effects and fixed
order in workflows/flows; review skills like code.

Migrating classic → new harness (upgrade tool, preview): copies the agent; carries instructions, tools,
suggested prompts; topics become skills or workflows; **does not migrate knowledge, Power Fx or child
agents**; consumes credits; adaptive cards and message interception have no equivalent yet. Stay classic for
short, structured, high-volume agents with deterministic handoffs.

## 7. Cross-cutting checklist

1. Experience: standard harness unless a demonstrated need justifies the new harness's cost (billing.md).
2. Identity: Entra ID sign-in + Teams SSO; user credentials for user-scoped data; author credentials only
   for low-risk shared lookups.
3. Data policy: agree connector groups (incl. HTTP connector + endpoint filtering, MCP connectors, Azure AI
   Foundry connector) with admins *before* building; a violation disables Publish.
4. Network: VNet (Managed Environment; both Canadian regions) for private endpoints; API Management as the
   gateway for internal APIs, MCP servers and model calls that need policy (redaction, quotas, logging).
5. Least exposure: uploaded files and Azure AI Search aren't permission-trimmed; A2A sends full history.
6. Writes: confirmation on, idempotent APIs, "Respond to the agent" with clear status.
7. Determinism: topics + topic-called tools/flows for fixed sequences; orchestrator for open requests.
8. Untrusted content: tool/knowledge output never becomes instructions; restrict tool parameters for triggers.
9. Cost: count agent actions per conversation; flows via the agent trigger; avoid autonomous triggers and
   computer use unless needed; two meters with BYOM/Foundry.
10. Test: activity map, evaluations with several personas, re-run after any knowledge/tool/server change;
    expect 12–24 h MCP tool-list lag.

## 8. Copilot Studio ↔ code agents (e.g. Microsoft Agent Framework)

| Concern | Copilot Studio (standard harness) | Code agent |
|---|---|---|
| Orchestration | Generative orchestration, topics | Agent + explicit workflow graph |
| Tools | Connectors, flows, MCP, prompts | Function tools, MCP clients, approval middleware |
| Knowledge | Built-in sources with user trimming | Your retrieval (e.g. Azure AI Search) + your trimming |
| Identity, DLP | Entra sign-in, Power Platform data policies | Host/gateway auth, Azure Policy, private endpoints, API Management |
| Federation | Connected agents, A2A client | A2A server (agent card + endpoint) |
| Safety | Built-in XPIA/prompt-injection blocking, moderation | Middleware/hooks, content safety: you build it |
| Analytics | Built-in analytics, transcripts | OpenTelemetry/App Insights, opt-in transcripts |

A Copilot Studio front door can delegate to a code agent via A2A or the Agents SDK when logic needs code,
private-network access or gateway-enforced policies.

## 9. What the factory generates (v1)

Generated: agent, topics, SharePoint/website knowledge, prebuilt/custom **connector tools** (TaskDialog),
child agents. Any other node can be embedded in a topic with a `raw:` step (validated against the schema).
**Create in the Copilot Studio UI, then `pac copilot pull`**: MCP servers, agent flows, connected/Foundry/A2A
agents, Azure AI Search, prompts, uploaded files, Dataverse knowledge. Their connections and IDs only exist
once created in the environment. Record them in the design's `guardrails`/notes so the handoff lists them.

Sources: learn.microsoft.com/microsoft-copilot-studio/ — knowledge-copilot-studio · knowledge-add-sharepoint ·
advanced-generative-actions · add-tools-custom-agent · flow-agent · authoring-http-node ·
mcp-add-existing-server-to-agent · mcp-troubleshooting · add-agent-foundry-agent · add-agent-agent-to-agent ·
bring-your-own-model-prompts · agents-experience/skills-overview · guidance/migrate-harness ·
requirements-messages-management · admin-data-loss-prevention; power-platform/admin/vnet-support-overview
