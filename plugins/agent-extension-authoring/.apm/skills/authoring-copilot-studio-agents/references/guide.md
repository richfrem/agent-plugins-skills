# Authoring guide: interview and design file

Part 0 is the operating rules; Part 1 is how to run the interview; Part 2 is the design file format.

## Part 0: Operating rules

Detail behind SKILL.md: what each file does, the full workflows and what to do when something fails.

### Files

| Path | Use |
|---|---|
| `scripts/build_agent.py` | design → agent files, diagram, tests, validation, handoff (`--zip`); also `--list-types`, `--new-design <type> <file>`, `--selftest` |
| `scripts/spec_to_mermaid.py` | design → Mermaid (`--topic` to focus, `--detail` for system topics) |
| `scripts/validate_agent.py` | checks any agent folder against Microsoft's schema + import rules |
| `scripts/apply_to_workspace.py` | lays the overlay over a `pac copilot init/clone` workspace (run by the sandbox owner; `--dry-run` first; detects conflicts & stale files) |
| `scripts/deploy_agent.py` | one-command NEW agent deploy: pre-flight validate -> init -> pull -> overlay -> knowledge -> validate -> push -> optional publish |
| `scripts/redeploy_existing.py` | one-command EXISTING agent redeploy: pre-flight validate -> pull -> overlay -> validate -> push -> optional publish |
| `scripts/extract_patterns.py` | reads exported agents: conventions report, schema drift, `--to-design` |
| `scripts/factory_lib.py` | shared helpers (ids, YAML style, Power Fx list, entity map) |
| `assets/templates/agent-types.yaml` | starter designs: knowledge-qa, intake-triage, action-agent, multi-agent |
| `assets/templates/jinja/*.txt` | templates for agent, knowledge, tool, child agent, HANDOFF |
| `assets/examples/registry-filing-helper.design.yaml` | worked example of every feature |
| `assets/schema/` | Microsoft's YAML authoring schema + version and licence (NOTICE.md) |
| `references/guide.md` | **read first**: interview rounds, defaults, writing descriptions; design file format and step types |
| `references/integration-patterns.md` | **choosing and wiring** knowledge sources, tool calling, connectors/HTTP/agent flows, MCP servers, Microsoft Foundry (connected agents, A2A, BYOM, AI Search), skills; checklists; what the factory generates vs what to create in the UI |
| `references/platform.md` | file format rules + known unknowns (§1), Copilot Studio concepts (§2), loading and testing (§3), learning from exports (§4), sources (§5), BC Gov checklist (§6), changelog (§7), **classic vs new experience, billing and cost (§8)** |
| `references/deploy-with-pac.md` | **deploying the zip**: what the zip is, installing `pac` (incl. the .NET 10 SDK), Option A/B steps, troubleshooting, first-run log |
| `references/recovery-runbook.md` | **recovery runbook**: PowerShell fixes for empty online agent, "server changed", pull conflicts, stale files, and schema-name publish/clone failures |
| `references/download-agents.md` | **downloading and re-uploading agents**: list and clone with `download_agents.py` (read-only); push edited clones back with `push_agents.py` (owner-run) |
| `references/copy-agent.md` | **copying an agent** to modify the copy: `copy_agent.py` (local, unbound, renamed schema), then owner-run creation online |
| `references/publish-paths.md` | **alternative publishing**: pac publish vs browser solution import vs Teams/Microsoft Copilot distribution (manifest .zip, admin-centre Upload agent); what each zip is |
| `references/index.md` | index of all reference pages: open only the page the question needs |
| `references/interview-question-bank.md` | **interactive rounds** 2A knowledge, 2B tools, 2C triggers, 2D model/web search/instructions, with options, defaults, design fields and the limit check |
| `references/knowledge-sources.md`, `knowledge-limits.md` | knowledge source types, how to add, web search vs general knowledge, retrieval quality; size/count/format limits (from Microsoft Learn) |
| `references/tools.md`, `triggers.md` | tool types and how to add them, identity, inputs, confirmation, flows, governance; event and schedule triggers and their cost (from Microsoft Learn) |
| `references/models.md` | choosing the agent model (incl. GPT-6 Luna: Quick response), retirements, credit cost, proving a cheaper model with an evaluation test set (from Microsoft Learn) |

Requirements: Python 3 with PyYAML and Jinja2. Run scripts with full paths; write all work to a
working folder, never into the skill.

### Workflow: new agent

1. **Prepare.** Read `references/guide.md`. Search M365 for anything the user named (SharePoint
   sites, manuals, team mailboxes) so you offer real defaults instead of asking.
2. **Interview, rounds 1–2** (≤4 questions per round, with options). Use integration-patterns.md §0 to pick
   knowledge and tool patterns. Pick the agent type and run
   `build_agent.py --new-design <type> <working>/<slug>.design.yaml`; fill it in.
3. **Diagram loop, round 3.** Run `spec_to_mermaid.py <design>`; show the Mermaid block in chat and
   ask what's wrong or missing. Edit the design, redraw, repeat until the user says it's right.
   Don't build before approval.
4. **Guardrails and cost, round 4.** Ask the platform.md §6 questions and the billing.md cost questions (licence mix,
   triggers, tenant graph grounding, limits) not yet answered; record them under
   `guardrails:`; write 3–6 `tests`.
5. **Build.** `python scripts/build_agent.py <design> --out <working>/out --zip`
   * Exit 2 = design error: fix the field the message names.
   * Exit 1 = validation errors: read `validation-report.md`, fix the **design** and rebuild (never
     hand-edit generated YAML). `[Add …]` placeholders are errors on purpose: get the value, or, only
     if the user explicitly defers it, list each remaining one in your reply.
   * Exit 0 = ready.
6. **Deliver** the zip (overlay, design, flow, tests, validation report, HANDOFF.md, and the
   apply/validate scripts + schema the sandbox owner needs).
7. **Test** after the owner loads it: run `tests.csv`; with a Copilot Studio connection, use its
   Execute Agent / Evaluate Agent operations. Fix in the design → rebuild → re-apply.

### Workflow: learn from existing agents

For exported agents (folders with `*.mcs.yml`), follow platform.md §4: run `extract_patterns.py`,
report conventions and **schema drift** (drift means refresh the schema before generating),
reverse-engineer reusable designs into new sections of `agent-types.yaml`, and record house
conventions as interview defaults. Ask before changing files in the skill itself; run
`--selftest` after any change.

### Workflow: convert a new-harness agent to standard

Use this when converting a new-experience (`template: cliagent-...`) export to a classic (standard-harness) agent:

1. **Extract a starter design:**
   `python scripts/extract_patterns.py <new-harness-export> --to-design <working>/<slug>.design.yaml`
   - `SharePointKnowledgeSource` (`siteUrl`) maps automatically to standard `SharePointSearchSource` (`site`).
   - `instructions` and `web_browsing` are extracted from `settings.mcs.yml`.
   - `behaviors/*` skills (`InlineAgentSkill`) and `WorkIQ` / `iqCapability` / `WorkIQMCPServer` tools have **no standard-harness equivalent** and are recorded under `guardrails.conversion_notes`.
2. **Fill required fields & defer unverified tools:**
   - Set `agent.name`, `agent.publisher_prefix` (from the target environment, never guessed), and `agent.schema_name`.
   - If the new-harness agent had a skill or action (e.g. "Ask Policy" SharePoint list write), **do NOT invent a `connection_reference` or leave `[Add ...]` placeholders**. Omit the tool from `tools:` for now, note it in `guardrails.deferred_tools`, build cleanly with 0 errors, deploy, and add the tool in Copilot Studio (then `pac copilot pull`).
   - If you also have a standard-harness pattern agent (e.g. a sibling team agent), run `extract_patterns.py <pattern-folder> --to-design` to copy its `system_topics`, `guardrails`, or `connection_reference` conventions.
3. **Build & verify 0 errors:**
   `python scripts/build_agent.py <design> --out <working>/out --zip`
   - On validation errors, `build_agent.py` does NOT write a `.zip`. Fix the design and rebuild until `0 error(s)`.
4. **Deploy:**
   - New agent: `deploy_agent.py` (pre-flight validates before `pac copilot init`).
   - Existing agent: `redeploy_existing.py` (pre-flight validate → pull → overlay → validate → push → optional publish).

### Workflow: change an existing generated agent

Edit its design file, redraw, confirm, rebuild. For an agent already in the sandbox the owner runs
`pac copilot pull` before re-applying and pushing (platform.md §3).

### Failure handling

| If… | Then |
|---|---|
| A script fails with a Python traceback | Treat it as a factory bug: report it, run `--selftest`, fix the design rather than editing generated YAML |
| PyYAML or Jinja2 is unavailable | Say so; do not hand-write agent YAML instead |
| The design has an error (exit 2) | Fix the field the message names, redraw, rebuild |
| Validation fails on anything other than placeholders (exit 1) | Fix the design and rebuild; never deliver |
| An export contains a kind the schema doesn't know (schema drift) | Stop generating that pattern; tell the user the schema needs a refresh (platform.md §4) |
| A fact in platform.md marked **[check]** is older than 90 days or contradicts Learn | Fetch the Learn page and update the fact before relying on it |
| The user can't answer a question (prefix, connection name, mailbox) | Keep the placeholder, list it in the reply, and name who usually knows (environment owner, team lead) |

## Part 1: Interview


Goal: fill an `agent-design.yaml` with as little typing from the user as possible.
Ask in **rounds of at most 4 questions** (one AskUserQuestion call per round, with options
wherever an answer can be picked). Before each round, pre-fill what you can find yourself
(M365 search for the SharePoint sites, team mailboxes and existing manuals the user mentions)
and offer it as the default option. Never ask for something already answered.

Write the design file after round 2 and **show the Mermaid diagram from round 3 onward**:
people correct a picture faster than they answer abstract questions.

### Round 1: purpose and type (always)

| Ask | Options / default | Design field |
|---|---|---|
| What should the agent help people do? (one sentence) | free text | `agent.description`, seeds `instructions` |
| Who uses it? | Internal staff · Specific team · Public | `agent.audience` → drives guardrails |
| Where will they use it? | Microsoft Teams (default) · Microsoft 365 Copilot · Website | `agent.channel` |
| Classic or new Copilot Studio experience? | **Classic (standard harness)**, the default and the only one v1 builds. Licensed staff use it at no charge in Teams/M365 Copilot. The new experience bills every user, plus build and test time (billing.md) | `agent.harness` |
| Roughly how many users have a Microsoft 365 Copilot licence vs Copilot Chat only? | Unknown is fine; it drives cost | `billing.licence_mix` |
| Which pattern fits best? | Knowledge Q&A · Intake / triage · Action (look up or update records) · Front door with specialists | picks the starter: `build_agent.py --new-design <type> <file>` |

### Round 2: data and tools

| Ask | Notes | Design field |
|---|---|---|
| Which documents or sites should it answer from? | Offer SharePoint sites/libraries found by search. SharePoint = signed-in users only see what they can already open. Up to 25 SharePoint URLs / 25 public sites with generative orchestration. | `knowledge[]` |
| Should it answer from general AI knowledge when the documents don't cover it? | Default **No** for government work | `agent.use_general_knowledge` |
| Does it need to *do* anything: create, look up or update records, send mail? | If yes: which system (SharePoint list, Dataverse, Outlook…), which operation | `tools[]` |
| Must everyone see the same files, or only what each user can open? | Per-user → SharePoint/Dataverse (permission-trimmed). Same for all → uploaded files. Own vector index → Azure AI Search (not trimmed) | `knowledge[].type` |
| Does it call an internal API, MCP server, Foundry agent/model, or need a fixed multi-step process? | Pick the pattern in integration-patterns.md §0. v1 generates connector tools; MCP, agent flows, connected/Foundry/A2A agents are created in the Studio UI, then pulled | `tools[]`, notes |
| Should tools run with the user's permissions or a shared account? | Default **user's (Invoker)** | `tools[].auth` |

### Rounds 2A-2D: make the interview interactive

Round 2 is run as four short rounds (still at most 4 questions per call, with options and a default each): **2A knowledge**, **2B tools**, **2C triggers and fixed processes**, **2D model, web search and special instructions**. The questions, options, defaults and the design field each answer fills are in [interview-question-bank.md](interview-question-bank.md); the facts behind them are in knowledge-sources.md, knowledge-limits.md, tools.md, triggers.md and models.md. Skip a round when its topic does not apply (for example no tools), and never ask what the user already told you.
Run the **limit check** from the question bank in the same turn as the answers and record any warning under `guardrails:`.
Record choices that the v1 build does not generate under `guardrails:` so the HANDOFF lists them: `model`, `model_reason`, `evaluation`, `knowledge_strictness`, `triggers`, `write_actions`. Web search maps to `agent.web_browsing` (confirm in Studio under Settings > Generative AI). The agent model, triggers, MCP, agent flows and non-connector tools are set in Studio after the push.
Default to the cheapest capable model and prove any upgrade with an evaluation test set (models.md).

### Design principles to apply in every round

Deterministic first (fixed answers and orders → topics, Power Fx, flows); the cheapest model that does the
job (standard unless tests prove otherwise); knowledge as small titled pages plus an index, not one huge
document. Ask: "Which parts always have the same answer or order?" and "Is the source one big document? Can
it be split by section?" See integration-patterns.md "Design principles".

### Round 3: decision flow (skip for pure Knowledge Q&A)

Ask the user to walk through 1–3 typical conversations ("a user says X, then the agent should…").
Turn each into a topic: trigger description + steps (`ask`, `branch`, `search`, `say`, `goto`,
`escalate`, `end`). Then draw the diagram and ask:

> "Here's the flow I've designed. What's wrong or missing?"
> Options: Looks right · Change a step · Add a path · Remove something

Repeat (edit design → redraw) until the user picks **Looks right**. Keep each redraw focused
(`--topic "<name>"`) once the overall map is agreed.

### Round 4: guardrails and hand-off (always)

| Ask | Default | Design field |
|---|---|---|
| Information classification of the content? | Protected A (internal) | `guardrails.information_classification` |
| Sign-in? | Entra ID sign-in (required for SharePoint knowledge and Invoker tools) | `guardrails.authentication` |
| Does it collect or show personal information? | No; if yes, flag that a privacy review (PIA) may be needed | `guardrails.privacy` |
| What should happen when it can't help? | Message with a team contact (ask for the mailbox) · Live-agent hand-off | `system_topics.escalate` |

Also ask in round 4, for cost (billing.md): does anything need to run **on its own** (schedule/event
triggers are always billed)? Should **tenant graph grounding** be on (+10 credits per answer for unlicensed
users)? Is there a sandbox **credit allocation and per-agent limit**? Record under `billing:`.

Also ask once: **publisher prefix of the sandbox solution** (the environment owner knows it, e.g. `demo`).
If unknown, leave `[Add publisher prefix]`: the validator will block the build until it is filled.

### Writing good instructions and descriptions

* `agent.instructions`: role, scope (what it must not do), knowledge rule, style. Under ~2,000 chars.
  For grounded agents include: "Always include an in-text citation to the source document for every
  statement." Without citations, grounded answers can be withheld when general knowledge is off.
* Topic `description` and tool `description` **are the routing** under generative orchestration:
  say *when* to use it, in the user's words, and how it differs from neighbours.
* Child agent `when_to_use`: be specific and include 2–3 example user messages.
* Conversation starters: 2–4, phrased the way a user would type them.

### Tests

Write 3–6 `tests` while interviewing: at least one happy path per topic, one question the
knowledge does *not* answer, and one out-of-scope or personal-information request.


## Part 2: agent-design.yaml format


One file describes the whole agent. `build_agent.py` turns it into Copilot Studio files and
`spec_to_mermaid.py` draws it. Start from a starter type (`build_agent.py --new-design <type> <file>`);
the full worked example is `assets/examples/registry-filing-helper.design.yaml`.

```yaml
agent:
  name: Registry Filing Helper          # display name (required)
  publisher_prefix: demo                 # solution publisher prefix in the target environment (required)
  schema_name: demo_RegistryFilingHelper # optional; default {prefix}_{NameWithoutSpaces} (same as pac copilot init)
  description: ...                      # one line; also used in greeting and metadata
  audience: ...                         # documentation only
  channel: Microsoft Teams              # documentation / handoff checklist
  harness: standard                     # standard (classic experience) only in v1; new experience is refused
  model_tier: standard                  # standard | reasoning (reasoning costs more; needs test evidence)
  orchestration: generative             # generative | classic (set in Studio; recorded for the handoff)
  use_general_knowledge: false          # aISettings.useModelKnowledge
  web_browsing: false                   # gptCapabilities.webBrowsing
  instructions: |                       # the agent's system prompt (required)
    ...
  conversation_starters:
    - {title: ..., text: ...}

knowledge:                              # -> knowledge/<Name>.knowledge.mcs.yml
  - name: Registry Procedures Manual
    type: sharepoint | website
    url: https://...                    # SharePoint site/library/folder, or public site (<= 2 path levels)
    description: ...

tools:                                  # connector tools -> actions/<Name>.mcs.yml (TaskDialog)
  - name: Create filing issue
    description: ...                    # routing text for the orchestrator: say WHEN to use it
    connection_reference: demo_shared_sharepointonline_xxx   # logical name in the environment
    operation_id: PostItem              # connector operation id
    auth: Invoker | Maker               # user's permissions (default) or the author's
    inputs:
      - {name: dataset, fixed: https://...}           # fixed value (strings only)
      - {name: Title, description: ..., type: text}   # filled by the orchestrator from the chat
    outputs: [ID]

child_agents:                           # -> agents/<Name>/agent.mcs.yml (AgentDialog)
  - name: ...
    when_to_use: ...                    # routing text, with example user messages
    instructions: |
      ...

topics:                                 # -> topics/<Name>.mcs.yml (AdaptiveDialog)
  - name: Filing deadlines
    trigger: intent                     # intent | start | fallback | escalate | error | signin | redirect
    description: ...                    # modelDescription: generative routing text (intent topics)
    phrases: [...]                      # trigger phrases (classic routing; hints for generative)
    inputs:                             # optional: orchestrator fills these before the topic starts
      - {name: CaseType, description: ..., type: text|number|boolean|date, ask_if_missing: true}
    outputs:                            # optional: values returned to the orchestrator
      - {name: Summary, description: ...}
    steps: [...]                        # see below

system_topics:                          # generated unless a topic above uses the same trigger
  greeting: true | false | "custom greeting text"
  fallback: search | rephrase | false   # search = answer from knowledge, else rephrase, then escalate
  escalate: {mode: message, text: "..."}  # or {mode: handoff, message: "..."} (needs a live-agent channel)
  error: true

guardrails: {any_key: any text}         # recorded and printed in HANDOFF.md
billing:                                # cost drivers -> HANDOFF.md (billing.md)
  licence_mix: "most staff have M365 Copilot"   # free text
  autonomous_triggers: false            # schedule/event runs are always billed
  tenant_graph_grounding: false         # +10 credits/answer for unlicensed users
  limits: "sandbox allocation 5,000/month; per-agent limit with stop"   # free text
  estimate:                             # optional: rough credits for UNLICENSED use
    unlicensed_conversations_per_month: 200
    answers_per_conversation: 3         # generative answers (2 credits each)
    actions_per_conversation: 2         # tool calls / topic hops (5 credits each)
tests:                                  # -> tests.csv
  - {question: ..., expected: ..., topic: ...}
```

### Steps

| Step | Example | Becomes |
|---|---|---|
| `say` | `- say: "Hello {Topic.Name}"` or a list of variations | SendActivity |
| `ask` | `- ask: {var: MatterType, prompt: "Which type?", type: choice, options: [Civil, Family]}` | Question (types: text, number, boolean, date, email, phone, money, url, choice) |
| `branch` | `- branch: {var: MatterType, cases: [{equals: Civil, steps: [...]}, {when: "=Topic.X > 3", steps: [...]}], else: [...]}` | ConditionGroup |
| `search` | `- search: {sources: [Manual], instructions: "...", query: "=...", var: Answer, if_no_answer: [...]}` | SearchAndSummarizeContent (+ IsBlank check) |
| `set` | `- set: {var: Count, value: "=Topic.Count + 1"}` | SetVariable |
| `goto` | `- goto: Report filing problem` | BeginDialog to that topic |
| `escalate` | `- escalate: "Let me get you help."` | message + BeginDialog to the escalate topic |
| `handoff` | `- handoff: "User asked for a person"` | TransferConversationV2 |
| `end` | `- end: true` | EndDialog (clears the topic queue) |
| `end_conversation` | `- end_conversation: "Goodbye"` | EndConversation |
| `raw` | `- raw: {kind: LogCustomTelemetryEvent, id: x, eventName: Foo}` | emitted as-is (any schema node; ids refreshed) |

Rules the builder applies for you
* Unique node ids (`<nodeType>_<6 chars>`), stable across rebuilds.
* First assignment of a variable uses `init:Topic.X`.
* If a topic asks something **before** a search, the user's original question is saved first
  (`Topic.UserQuestion`) and searched, not the last answer. Override with `query:`.
* `equals` compares with `Text(Topic.X) = "value"` so it works for both typed and choice answers.
* Do **not** use the key `on:` in YAML: it is read as `true`. Use `var:`.
