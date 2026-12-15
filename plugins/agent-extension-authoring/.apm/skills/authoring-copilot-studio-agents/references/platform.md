# Platform reference

Sections: 1. Agent file format · 2. Copilot Studio concepts · 3. Load into the sandbox and test · 4. Learning from existing agents · 5. Sources · 6. BC Government design checklist · 7. Changelog · 8. Experiences, billing and cost (billing.md)

## 1. Agent file format

Sources: Microsoft Learn (VS Code extension: clone agent; pac copilot reference; topic code editor)
and Microsoft's open-source *skills-for-copilot-studio* (MIT): schema, templates, authoring reference.
See §5 Sources. Last checked 2026-12-03.

### Workspace layout

A cloned or `pac copilot init` workspace is a folder of YAML files plus hidden sync metadata:

```
<agent>/
├── agent.mcs.yml                 # main agent: kind GptComponentMetadata (instructions, starters, AI settings)
├── settings.mcs.yml              # agent settings (orchestration etc.): NOT written by the factory
├── connectionreferences.mcs.yml  # connection references: NOT written by the factory
├── topics/*.mcs.yml              # kind AdaptiveDialog
├── actions/*.mcs.yml             # kind TaskDialog (connector / MCP / flow tools)
├── knowledge/*.mcs.yml           # kind KnowledgeSourceConfiguration
├── agents/<Name>/agent.mcs.yml   # kind AgentDialog (child agents)
├── variables/*.mcs.yml           # kind GlobalVariableComponent (not generated in v1)
├── workflows/<Name>/…            # Power Automate flows (not generated)
└── .mcs/ , agent.sync.yaml       # sync metadata: never edit
```

`pac copilot pull/push` only work inside a folder created by `init` or `clone`, because they read
the sync metadata. That is why the factory produces an **overlay** and `apply_to_workspace.py`
lays it over a real workspace instead of inventing one.

Docs and tools disagree on suffixes (`.mcs.yml`, `.mcs.yaml`, `.topic.mcs.yml`).
`apply_to_workspace.py` copies the convention already in the target workspace.

### Component metadata

Files start with an `mcs.metadata` block (`componentName`, `description`). Older templates use
`# Name:` comments instead; the VS Code extension converts comments into `mcs.metadata`, so never
use both in one file.

### Topics (AdaptiveDialog)

```yaml
mcs.metadata: {componentName: Filing deadlines, description: ...}
kind: AdaptiveDialog
modelDescription: Use when ...          # generative routing
inputs: [...]                           # AutomaticTaskInput at ROOT level, not inside beginDialog
beginDialog:
  kind: OnRecognizedIntent              # trigger
  id: main
  intent: {displayName: ..., triggerQueries: [...]}
  actions: [...]
inputType: {properties: {...}}
outputType: {properties: {...}}
```

Triggers: OnRecognizedIntent · OnConversationStart · OnUnknownIntent (priority -1) · OnEscalate ·
OnError · OnSignIn · OnSelectIntent · OnRedirect · OnToolSelected (child agents) ·
OnKnowledgeRequested · OnGeneratedResponse. **OnOutgoingMessage is in the schema but does not fire.**

Generative orchestration routes on `modelDescription`; trigger phrases matter for classic
orchestration and are hints otherwise.

Common nodes: SendActivity · Question · ConditionGroup · SetVariable · SetTextVariable · BeginDialog ·
ReplaceDialog · EndDialog · CancelAllDialogs · EndConversation · SearchAndSummarizeContent ·
CreateSearchQuery · AnswerQuestionWithAI · TransferConversationV2 · OAuthInput · LogCustomTelemetryEvent.
**`SendMessage` is not a valid kind** (seen in some third-party guides); the validator rejects it.

### Rules that break imports (the validator checks all of these)

* Every `kind` must exist in the schema; properties must be allowed for that kind.
* Node `id`s unique within a topic (watch copy-paste).
* Power Fx expressions start with `=`; string templates use `{Topic.X}` without `=`.
* Only Power Fx functions Copilot Studio supports (list in `scripts/factory_lib.py`).
* First assignment of a topic variable uses `init:Topic.X`.
* No leftover placeholders (`_REPLACE`, `<Something>`, `TODO`, `[Add …]`).
* References: `BeginDialog.dialog` = `<agentSchema>.topic.<TopicFileStem>`; knowledge references =
  `<agentSchema>.knowledge.<Name>`; tool `connectionReference` must exist in the environment.

### Connector tools (TaskDialog)

`inputs` are `ManualTaskInput` (fixed **string** value) or `AutomaticTaskInput` (the orchestrator
fills it; the `description` tells it what to provide). `action.kind: InvokeConnectorTaskAction` with
`connectionReference`, `operationId`, `connectionProperties.mode` = `Invoker` (user's credentials) or
`Maker`. SharePoint OData parameters need double quoting in TaskDialog inputs: `propertyName: "'$filter'"`.
Operation ids and parameter names are connector-specific: take them from an existing agent export
or the connector's documentation; never guess.

### Known unknowns (confirm against the team's exported agents)

1. Choice-question comparisons: the factory uses `Text(Topic.X) = "Option"`. Studio's own canvas
   may emit an option-set reference instead. Check one exported choice question.
2. Knowledge reference names inside `SearchSpecificKnowledgeSources`: assumed
   `<schema>.knowledge.<FileStem>`.
3. Orchestration mode and "allow ungrounded responses" live in `settings.mcs.yml` / Studio settings;
   the factory records them in HANDOFF.md rather than editing settings.
4. Topic file name ↔ schema name mapping (assumed: file stem).
`extract_patterns.py` on real exports answers all four. Update this list when it does.

## 2. Copilot Studio concepts

Summarised from Microsoft Learn (see §5 Sources). Before a build, refresh anything marked
**[check]** if this file is more than 90 days old: fetch the Learn page and update the line.

### Orchestration
* **Generative** (default for new agents): the model picks topics, tools, knowledge and child agents
  from their descriptions, can chain several per turn, and fills tool/topic inputs from the chat.
  Descriptions are the routing. Write them like instructions to a colleague.
* **Classic**: trigger-phrase matching to topics; knowledge only via the Conversational boosting
  topic or generative answers nodes.

### Knowledge [check]
* Agent-level knowledge is searched automatically; topic-level search uses a generative answers node
  (`search` step).
* Public website: Bing search limited to the given sites. Generative: 25 websites; classic: 4.
  Keep URLs within 2 path levels of the domain.
* SharePoint: searched as the **signed-in user** (they only see what they can already open). Requires
  user authentication. Generative: 25 URLs; classic: 4 per generative answers node.
* More than 25 sources: the orchestrator pre-filters by description, so describe each source.
* **Allow ungrounded responses** off (= `use_general_knowledge: false`): answers without a source or
  tool are blocked, and a grounded answer can be withheld if the model omits a citation. Put
  "always include an in-text citation" in the instructions.
* Teams shows at most 20 citations per answer; titles ~80 chars.
* Content moderation default is High.

### Tools
* Connector tools (TaskDialog), Power Automate flows, prompts, MCP servers, other agents.
* Auth: **Invoker** = the end user's connection (needs sign-in; least privilege). **Maker** = the
  author's connection for everyone (use only for read-only, non-sensitive data).
* Tools that change data: instruct the agent to confirm first.

### Child agents
* `AgentDialog` with `OnToolSelected`; the parent routes using its description. Use them when one
  agent would need conflicting rules for different areas.

### Authentication and channels [check]
* Teams / Microsoft 365 Copilot: Microsoft Entra ID sign-in. Required for SharePoint knowledge and
  Invoker tools.
* Public website: usually no sign-in, so only public knowledge and no user-context tools.

### Testing
* Test pane in Studio; **evaluation test sets** (Agent evaluation) to run question sets repeatedly.
  The Copilot Studio Power Platform connector exposes *Execute Agent*, *Evaluate Agent* and test-run
  results, so Cowork can run tests once that connection exists.

## 3. Load into the sandbox and test

The factory never creates anything in an environment. A person with sandbox access runs these
steps (each build's HANDOFF.md has them pre-filled). Requires the Power Platform CLI (`pac`) and
`pac auth create` sign-in. Python 3 with PyYAML is needed for the two helper scripts.
Step-by-step install and troubleshooting (including the .NET 10 SDK `pac` needs): see [deploy-with-pac.md](deploy-with-pac.md).

### Option A: live agent first, then push (recommended)
```powershell
pac copilot init --name "<Agent Name>" --publisher-prefix <prefix> --schema-name <schema> --environment <ENV-ID> --project-dir .\<slug>
python scripts\apply_to_workspace.py overlay .\<slug> --schema-name <schema>     # add --dry-run first to preview
python scripts\validate_agent.py .\<slug> --schema-name <schema>
pac copilot push --project-dir .\<slug>
```
`init --environment` scaffolds, packs, imports and connects the workspace in one step. If an agent with
that schema name already exists, init stops: use `pac copilot clone` into an empty folder, then apply
and push.

### Option B: solution zip
```powershell
pac copilot init --name "<Agent Name>" --publisher-prefix <prefix> --schema-name <schema> --project-dir .\<slug>
python scripts\apply_to_workspace.py overlay .\<slug> --schema-name <schema>
pac copilot pack --publisher-prefix <prefix> --project-dir .\<slug> --output-path .\out
pac solution import --path .\out\<solution>.zip --environment <ENV-ID>
```
`pack` is local (no sign-in). Afterwards `pac copilot clone` gives a sync-connected workspace.

### Updating an agent that already exists
```powershell
pac copilot clone --bot <schema-or-id> --environment <ENV-ID> --output-dir .\work
pac copilot pull --project-dir .\work\<Agent>       # always pull before changing
python scripts\apply_to_workspace.py overlay .\work\<Agent> --schema-name <schema>
pac copilot push --project-dir .\work\<Agent>       # stops if the server changed: pull, re-apply, push
```

### Finish in Copilot Studio
Work through the HANDOFF.md checklist: connections for each tool, knowledge sources showing *Ready*,
Generative AI settings (orchestration, general knowledge, moderation), authentication, then test
and publish to the agreed channel.

### Testing
1. Run every row of `tests.csv` in the test pane; note failures against the design.
2. For repeatable runs, create an evaluation test set in Copilot Studio from the same questions.
3. With a Copilot Studio connection in Cowork, Cowork can run *Execute Agent* per question and
   *Evaluate Agent* / *Get Agent Test Run Details* for test sets, then summarise.
4. Fix in the **design file**, rebuild, re-apply, push. Never hand-edit the generated YAML unless it's
   a one-off; the next build overwrites it.

## 4. Learning from existing agents

The factory works from Microsoft's schema alone, but templates built from **your** agents carry the
team's conventions (naming prefix, instruction style, knowledge sites, connections, sign-in, channel).

### What to ask for
* 2–3 representative agents, exported with `pac copilot clone --bot <id> --environment <env> --output-dir .\examples`
  (or VS Code → Copilot Studio → Clone agent). Zip and upload the folders.
* One **blank** `pac copilot init` workspace from the sandbox, to see the exact scaffold files.
* Solution .zip exports are *not* enough: they don't contain the readable .mcs.yml files.

### Steps
1. Unzip to `working/examples/<agent>/`.
2. `python scripts/extract_patterns.py working/examples/* --report working/patterns.md --json working/patterns.json`
3. Read the **Schema drift** section first. Any findings mean the bundled schema is older than the
   environment: refresh it (below) before generating anything.
4. For each agent worth reusing:
   `python scripts/extract_patterns.py working/examples/<agent> --to-design working/<agent>.design.yaml`
   Replace real names, URLs and connection names with `[Add …]` placeholders, keep the structure and
   wording style, and append it to `assets/templates/agent-types.yaml` as a new `# ==== type: <name>` section whose
   comment lines say when to use it.
5. Record house conventions (prefix, instruction headings, standard escalation text, default sign-in)
   in a `## House style` section at the end of `references/guide.md` and use them as interview defaults.
6. Rebuild one example from its extracted design and diff it against the original
   (ignoring ids) to confirm the round trip, then resolve the "Known unknowns" in §1.

### Refreshing the schema
Source: `reference/bot.schema.yaml-authoring.json` in github.com/microsoft/skills-for-copilot-studio
(MIT). Replace `assets/schema/bot.schema.yaml-authoring.json`, update `assets/schema/NOTICE.md`,
then run `python scripts/build_agent.py --selftest`: every starter and the example must PASS.

## 5. Sources

Microsoft Learn
* Clone an agent in VS Code (workspace layout): https://learn.microsoft.com/en-us/microsoft-copilot-studio/visual-studio-code-extension-clone-agent
* VS Code extension overview: https://learn.microsoft.com/en-us/microsoft-copilot-studio/visual-studio-code-extension-overview
* Power Platform CLI `pac copilot` (init, clone, pull, push, pack): https://learn.microsoft.com/en-us/power-platform/developer/cli/reference/copilot
* Topic code editor (YAML): https://learn.microsoft.com/en-us/microsoft-copilot-studio/guidance/topics-code-editor
* Knowledge sources summary: https://learn.microsoft.com/en-us/microsoft-copilot-studio/knowledge-copilot-studio

Microsoft open source (MIT): https://github.com/microsoft/skills-for-copilot-studio
* `reference/bot.schema.yaml-authoring.json`: bundled in assets/schema (commit 9c42d3a)
* `templates/`, `skills/int-reference`, `skills/new-topic`: basis for the Jinja templates,
  system topics and the rules in §1
* The project describes itself as experimental and says the YAML schema may change without notice.
  Hence the schema drift check in extract_patterns.py.

## 6. BC Government design checklist

Ask these during round 4 and record the answers under `guardrails:`. This file lists questions to
raise; it does not state policy. Confirm requirements with the branch's privacy, security and
records contacts.

| Topic | Question to ask | Why it matters for the build |
|---|---|---|
| Information classification | What is the highest classification of content the agent can see or say? (Public / Protected A / B / C) | Drives knowledge sources, sign-in and channel |
| Personal information | Will users type, or the agent show, personal information? | May require a privacy impact assessment before use; minimise questions in topics |
| Security review | Is a security threat and risk assessment (or equivalent) expected for this tool? | Affects timeline; record in the handoff |
| Authentication | Entra ID sign-in for all internal agents? | Required for SharePoint knowledge and Invoker tools |
| Tool permissions | Should tools act as the user (Invoker) or a shared account (Maker)? | Least privilege; Maker needs justification |
| General knowledge | May the agent answer from general AI knowledge? | Default off for authoritative answers |
| Records | Do conversations or created items count as records? | Where tools write; retention |
| Accessibility and language | Plain language; Teams/web accessibility; any language needs? | Instructions and starters |
| Ownership | Who owns content updates and the agent after launch? | Put in the handoff |
| Audience | Staff only, or public? | Public agents: no internal knowledge, no sign-in-dependent tools |

## 7. Changelog

### v1.0 (2026-12-03)
* Interview → design file → Mermaid approval loop → build → validate → handoff.
* Generates agent.mcs.yml, topics (say/ask/branch/search/set/goto/escalate/handoff/end/raw),
  SharePoint & public-site knowledge, connector tools, child agents, default system topics.
* Validator against Microsoft's YAML authoring schema (commit 9c42d3a) + id, placeholder,
  Power Fx and cross-reference checks. Calibrated on Microsoft's own templates.
* apply_to_workspace.py: safe overlay onto pac copilot init/clone workspaces (system-topic
  replacement, reference rewriting, suffix detection, agent.mcs.yml merge with backup).
* extract_patterns.py: conventions report, schema-drift detection, reverse-engineering to designs
  (round trip verified).
* Starter types: knowledge-qa, intake-triage, action-agent, multi-agent. `--selftest`.
* Not yet verified against a real export from a test sandbox: see "Known unknowns" in §1.

### v1.1 (2026-12-03)
* §8 classic vs new experience (harnesses), Copilot Credits, standard-harness rates, who pays, Cowork
  shared capacity, cost-driving design choices. Interview asks harness, licence mix and triggers;
  design `agent.harness` (standard only) and `billing:`; HANDOFF lists the design's cost drivers.
* apply_to_workspace.py refuses new-experience (`cliagent-`) workspaces; handoff uses
  `--authoring-mode classic`.
* SKILL.md: When NOT to Use (named alternatives), Guardrails, failure handling. Health check 100/100.

### v1.2 (2026-12-03)
* references/integration-patterns.md: knowledge sources, tool calling under generative orchestration,
  connectors/HTTP/agent flows, MCP servers, Microsoft Foundry (connected agents, A2A, BYOM, AI Search,
  API Management), "skills" disambiguation and standard-harness equivalents, cross-cutting checklist,
  Copilot Studio ↔ code-agent mapping. Interview asks permission model and integration pattern.

### v1.3 (2026-12-03)
* Audited with authoring-skills-cowork: Jinja templates renamed `.j2` → `.txt` (`.j2` is rejected by
  Cowork/M365 publish validation); SKILL.md slimmed to 60 lines (file table, full workflows and failure table
  moved to guide.md Part 0); /tmp fallback note added. Passes `audit_cowork.py --strict --optimize` with 0
  errors/0 warnings and the Cowork health check at 100/100.

### v1.4 (2026-12-03)
* platform.md §8 moved to references/billing.md (the new large-reference check flagged platform.md at 26 KB).
* Team design principles (deterministic first, cheapest capable model, small indexed knowledge pages)
  in integration-patterns.md, interview and SKILL.md; `agent.model_tier`; build prints and HANDOFF lists
  **Design checks** (single-document knowledge, model tier, fixed vs generative steps).

### v1.5 (2026-12-07)
* New references/deploy-with-pac.md from the first real load into a test sandbox (Hello World Agent):
  unzip first (the zip is not a solution file), prerequisites, installing `pac` (the **.NET 10 SDK** is
  needed, not just the runtime; the "DotnetToolSettings.xml not found" error was an SDK 8 vs pac 2.x mismatch),
  Option A/B steps, what Copilot Studio shows after `init`, overlay and `push`, troubleshooting, first-run log.
* HANDOFF template: "Before you start" block and a Topics check (designed topics appear only after push;
  default topics Greeting, Goodbye, Start Over, Thank you and Search remain).
* SKILL.md: version heading brought in line with this changelog; "When NOT to Use" and Guardrails now say
  the sandbox owner loads agents with `pac`, not the factory.
* Confirmed on pac 2.16.1: `pac copilot` lists init, push, pull, clone, pack, publish; init, overlay and
  push worked with `--authoring-mode classic`.

### v1.6 (2026-12-07)
* Interactive interview: references/interview-question-bank.md (rounds 2A knowledge, 2B tools, 2C triggers,
  2D model/web search/instructions) with options, defaults, design-field mapping and a limit check.
* New small reference pages from Microsoft Learn (checked 2026-12-07): knowledge-sources, knowledge-limits,
  tools, triggers, models (model list incl. GPT-6 Luna Quick response / Think deeper, retirements, reasoning
  token cost, evaluation-based model switching) and an index.md.
* guide.md lists the new pages and the record-in-guardrails rule for choices the v1 build does not generate.
* Open item: the build does not emit a model choice (schema has aISettings modelNameHint; valid values
  unconfirmed). Changing scripts needs the owner's approval.

### v1.7 (2026-12-07)
* New references/publish-paths.md: separates load, publish and distribute; Path A (`pac copilot publish`),
  Path B1 (pack locally, import the solution .zip in the browser, re-authenticate, publish), Path B2 (Teams and
  Microsoft Copilot channel, Download .zip manifest, Microsoft 365 admin centre Upload custom agent); which zip is
  which; gotchas (Conversation Start topic not supported in Microsoft Copilot, SystemError after republish).
* Not yet confirmed end to end: pac copilot publish, pack-and-import, manifest upload.

### v1.8 (2026-12-07)
* models.md: GPT-6 Luna: Quick response is the house default model (owner's decision). Learn does not rank
  models by price inside the General tag, so it is recorded as a default, not as proven cheapest. GPT-5 mini is
  not in the standard-harness list and GPT-5 Chat retired 2026-11-12: never offer them. The model is not set by the
  build (modelNameHint values unpublished); the design's `guardrails.model` says to pick it in Studio.
* New Mermaid diagram (now embedded in deploy-with-pac.md; was deploy-with-pac.mmd until v1.13) of the 8 pac steps (unzip and tool check, auth list,
  env who, init, dry-run, apply, validate, push) with the failure paths; linked from deploy-with-pac.md and index.md.
  deploy-with-pac.md prerequisites now name `pac env who` as a source of the environment ID.
* Known limit (checked in build_agent.py): knowledge types are sharepoint and website only; uploaded files are
  not generated. Leave `knowledge: []`, omit `sources:` in search steps (searches all knowledge), set
  `system_topics.fallback: search`, and record the upload step under `guardrails`. Ship the documents beside the
  bundle (for example `knowledge-documents/`).

### v1.9 (2026-12-07)
* Correction: uploaded-file knowledge CAN be deployed with pac to a classic agent. Verified on the sandbox: `pac copilot pull`, copy the files into `<workdir>\knowledge\files`, `pac copilot push` ("3 change(s) pushed"), then all three files showed Ready on the Knowledge tab. knowledge-sources.md has the evidence and the open points (source descriptions, re-push behaviour, answer quality).
* deploy-with-pac.md: new knowledge step before the push, Knowledge-tab Ready check after it, and a second-run log; deploy-with-pac.mmd redrawn with the knowledge step.
* SKILL.md step 6: an agent is not operational until its knowledge shows Ready and tests have run.
* NOT yet built (planned, v1.14): `type: files` in the design schema and builder (copy `knowledge-documents/`, validate type and size, emit the pull/copy/push commands in HANDOFF), validator rules for missing required knowledge, and the five-state deployment-completeness check (YAML validated, imported, knowledge configured, indexing completed, tests passed) with the build reporting READY TO LOAD, NOT OPERATIONAL until all are met.

### v1.10 (2026-12-07)
* New references/refine-in-studio.md (diagram embedded; was a separate .mmd until v1.13): after publishing, refine a failing topic by opening it in the Copilot Studio code editor, copying the YAML with screenshots into Microsoft 365 Copilot chat, pasting the revision back, retesting, then pulling and porting the fix into the design file. Code-editor path verified on Learn (topics-code-editor, 2026-01-20). Cost saving is the owner's rationale, not measured.
* index.md and SKILL.md step 6 link to it. Builder work is now planned for v1.14.

### v1.11 (2026-12-07)
* SKILL.md step 7 (was 6b/7): publish via `pac copilot publish`, then a fixed debug sequence (validator and pull, knowledge Ready, which topic fired, topic branches, knowledge-search step, instructions, model last) and topic-efficient rules (one topic per chat and per fix, paste only that topic's YAML, port fixes into the design). Detail added to refine-in-studio.md. Builder work is planned for v1.14.

### v1.12 (2026-12-07)
* Version bump requested by the owner so the shared copy can be refreshed. Content change: deploy-with-pac.md second-run log now records the first functional result (grounding test passed: the agent answered the filing-submission question from the uploaded documents with RF citations; 1 of 9 tests run). Other tests, source descriptions and re-push behaviour are still open.
* The deployment-completeness check and `type: files` builder work are NOT built yet; they move to v1.14.

### v1.13 (2026-12-07)
* Sharing fix: Microsoft 365 Copilot refused to share the skill ("File extension '.mmd' is not supported"). Mermaid diagrams are now embedded in deploy-with-pac.md and refine-in-studio.md inside ```mermaid fences; index.md and SKILL.md no longer link to .mmd files. Rule recorded in SKILL.md and index.md: no .mmd files in the skill folder. (Generated bundles still contain flow.mmd; that is output, not part of the skill.)
* Leftover files deploy-with-pac-diagram.md and refine-in-studio-diagram.md are stubs that point to the embedded diagrams; the owner may delete them (file deletion is not available to the assistant).
* Builder work (type: files, deployment-completeness check) is planned for v1.14.

### v1.14 (2026-12-11)
* New `scripts/download_agents.py` (list and clone agents with `pac copilot list/clone`; read-only, dry run until `--execute`) and `scripts/deploy_agent.py` (init or clone, overlay, knowledge copy, validate, push, optional publish; dry run until `--execute --confirm-token PUSH-COPILOT-AGENT`). Both are copied into each generated bundle's `scripts/`.
* New `scripts/push_agents.py` (push hand-edited clones back; dry run until `--execute --confirm-token PUSH-COPILOT-AGENTS`; skips workspaces whose conn.json environment differs). All scripts are Python calling `pac`; no PowerShell needed.

### v1.15 (2026-12-15)
* Hardened for weaker/sandboxed agents (GitHub Copilot CLI): added explicit rules in `SKILL.md`, a PowerShell `references/recovery-runbook.md`, and a "convert new-harness agent to standard" workflow in `references/guide.md`.
* `deploy_agent.py` now pre-flight validates `overlay/` before `pac copilot init` and runs `pac copilot pull` after `init` to prevent "server changed" on the first push.
* Added `scripts/redeploy_existing.py` (validate → pull → conflict/stale check → overlay → validate → push → optional publish using `AgentId` from `.mcs/conn.json`).
* Updated `deploy_agent.py --publish` and `redeploy_existing.py` to read `AgentId` from `.mcs/conn.json` (passing schema name to `pac copilot publish` faults with `OrganizationServiceFault`), and updated `SKILL.md` to use PowerShell `@(...)` argument arrays for multi-flag commands so terminal line-wrapping cannot split flags.
* `build_agent.py` warns when `--out` already holds an older build and refuses to write a `.zip` when validation errors > 0.
* `apply_to_workspace.py` detects `<<<<<<<` pull conflict markers with a plain-language error, strips inherited `aISettings.modelNameHint`, and reports stale workspace files (`actions/`, `knowledge/`, `agents/`) with `Remove-Item` commands.
* Fixed `EmailPrebuiltEntity` casing in `factory_lib.py`, `action.mcs.yml.txt`, and `extract_patterns.py`; updated `extract_patterns.py --to-design` to convert new-harness `SharePointKnowledgeSource` (`siteUrl`) and `settings.mcs.yml` instructions while flagging `behaviors/*` and `WorkIQ`/`iqCapability` tools as having no standard equivalent.
* Removed leftover `deploy-with-pac-diagram.md` and `refine-in-studio-diagram.md` stubs.
* New `scripts/copy_agent.py` (local unbound copy of a cloned workspace: leaves out `.mcs/`, sets displayName, replaces the schema name in file contents and file names) and references/copy-agent.md. New `scripts/create_agent_online.py` creates the copy online (init, overlay, push, bind; dry run until `--execute --confirm-token CREATE-COPILOT-AGENT`); not yet verified end to end.
* New references/download-agents.md; deploy-with-pac.md gains "Option A, scripted". The guardrail stands: the factory never runs the live deploy for the owner.
* The deployment-completeness check and `type: files` builder work are still NOT built.

## 8. Experiences, billing and cost

Moved to [billing.md](billing.md): classic vs new experience, Copilot Credits, standard-harness rates, who pays, cost-driving design choices, sources.
