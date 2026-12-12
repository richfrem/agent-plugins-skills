# Interview question bank (interactive rounds)

Use with guide.md Part 1. One AskUserQuestion call per round, at most 4 questions, each with options and a default. Before a round, search M365 (SharePoint sites, manuals, mailboxes the user named) and offer what you find as the default. Skip anything already answered. After each round update the design file.
Facts behind each question are on the linked page. Check limits as the answers come in (see "Limit check" at the end).

## Round 2A: knowledge ([knowledge-sources.md](knowledge-sources.md), [knowledge-limits.md](knowledge-limits.md))
| Ask | Options (default first) | Design field |
|---|---|---|
| Where does the answer content live? (pick all) | SharePoint sites or libraries (default) / SharePoint lists / uploaded files / Dataverse tables / public websites / other systems / Azure AI Search / none | `knowledge[]` type, url |
| Should each person see only what they can already open? | Yes, per-user permissions (default; SharePoint or Dataverse) / Same for everyone (uploaded files) | `knowledge[].type`, `guardrails.authentication` |
| How big and what kind are the files? Does the tenant have Microsoft 365 Copilot licences? | Under 7 MB each (default) / Larger, with licences and tenant graph grounding / Big files to split / Encrypted, labelled, scanned or video files | `billing.tenant_graph_grounding`, notes |
| May it answer beyond your content? | Strict: no general knowledge, no web (default) / Named public sites only (max 25) / Open web search (data leaves the boundary: confirm with admin) | `agent.use_general_knowledge`, `agent.web_browsing`, `guardrails.knowledge_strictness` |
Then, for each source, write a one-sentence `description` saying what it covers and does not cover (this drives source selection). Ask about freshness only when it matters: live SharePoint is real time; synced uploads refresh every 4-6 hours.

## Round 2B: tools ([tools.md](tools.md))
| Ask | Options (default first) | Design field |
|---|---|---|
| What must it DO? | Nothing, answers only (default) / Look things up / Create or update records / Send mail or messages / Call an internal API | `tools[]` |
| In which system, and is there a prebuilt connector? | Prebuilt connector (default) / REST API or custom connector / MCP server / Agent flow | `tools[].operation_id`, notes (non-connector tools are created in Studio) |
| Whose identity runs each tool? | The signed-in user (default) / A shared maker account (needs justification) | `tools[].auth` |
| Which tools change data and need "Ask the end user before running"? | Every create, update, delete or send tool: yes (default) / reads: no | `guardrails.write_actions` |
Also ask once: the tenant data policies (are HTTP, MCP, custom connectors or triggers blocked?), and whether many tools are planned (above 25-30 consider splitting).

## Round 2C: triggers and fixed processes ([triggers.md](triggers.md))
| Ask | Options | Design field |
|---|---|---|
| Should it start on its own? | No, only when someone asks (default) / On an event (email, SharePoint item, Dataverse row) / On a schedule | `billing.autonomous_triggers`, `guardrails.triggers` |
| If yes: which event or schedule, how often, which account runs it? | Narrowest filter; no tighter interval than needed; a dedicated least-privilege service account | `guardrails.triggers` |
| Is there a fixed multi-step or approval process? | No (default) / Yes: agent flow with "When an agent calls the flow" | notes, `tools[]` |
Triggers and flows are created in the Studio UI after the push; record them in the design so the HANDOFF lists them. Autonomous runs are always billed.

## Round 2D: model, web search and special instructions ([models.md](models.md))
| Ask | Options (default first) | Design field |
|---|---|---|
| What kind of work is it? | FAQ and simple actions (default) / Drafting and summarising / Multi-step analysis | `agent.model_tier`, `guardrails.model` |
| Which model should it start on? | Cheapest General-tag option, for example GPT-6 Luna: Quick response (default; confirm it is in the dropdown) / GPT Chat Latest / A Think-deeper or Deep model only if tests fail | `guardrails.model`, `guardrails.model_reason` |
| How will you prove a cheaper model is good enough? | Evaluation test set of 10-20 questions, pass bar 90% incl. Content safety (default) / Manual test only | `tests[]`, `guardrails.evaluation` |
| Any special instructions? | Tone and style / Things it must never do / How to cite / Which source to prefer for which question | `agent.instructions` (keep under about 2,000 characters; name only configured sources) |
Also ask once: may preview, experimental or external (Claude, Grok) models be used, and may data leave the region? Default no.

## Limit check (do this in the same turn as the answers)
Warn the user, and write the warning into the design's `guardrails`, when: more than 25 SharePoint or public-site URLs; a public URL deeper than two path levels or behind sign-in; SharePoint files over 7 MB without Copilot licences; uploads that are encrypted, labelled, or image/video; more than 500 sources; SharePoint lists over 35,000 rows; more than 25-30 tools; a model that is retiring, preview or experimental; web search on without admin approval.
