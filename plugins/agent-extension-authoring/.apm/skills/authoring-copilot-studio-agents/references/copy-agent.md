# Copy an agent to modify the copy (copy_agent.py)

Index
1. Why a plain folder copy is not enough
2. Make the local copy
3. What the script rewrites
4. Create the copy online (owner-run, not automated)
5. Troubleshooting

## 1. Why a plain folder copy is not enough

A cloned workspace (download-agents.md) is bound to the live agent: `.mcs/conn.json` holds its agent id and
environment, and `settings.mcs.yml` holds its `schemaName`. Copy the folder and push it, and you overwrite the
ORIGINAL agent. `scripts/copy_agent.py` makes a local copy that is unbound and uniquely named, so you can edit it
safely and decide later whether to create it online.

## 2. Make the local copy

```powershell
# preview (default), then write the copy next to the source
python scripts\copy_agent.py .\agents\copilot-studio-agents\SourceAgent NewAgent
python scripts\copy_agent.py .\agents\copilot-studio-agents\SourceAgent NewAgent --execute
```

Options: `--dest-dir <dir>` (default: the source's parent folder), `--schema-name <schema>` (default: the source's
publisher prefix + the new name, lowercased, for example `demo_newagent`). It refuses to overwrite
an existing folder. Local only: no `pac` call, nothing in any environment changes.

## 3. What the script rewrites

| Where | Change |
|---|---|
| `.mcs/` (sync binding, agent id) | left out, so the copy cannot be pushed over the original |
| `settings.mcs.yml` | `displayName` = new name; `schemaName` = new schema name |
| Skill and knowledge metadata (`schemaName: <old>.skill...`) | old schema name replaced everywhere in text files |
| File and folder names that contain the old schema name (for example `capabilities/knowledge/<schema>.<component>.mcs.yml`) | renamed to the new schema name |
| Everything else (topics, instructions, SKILL.md, icon) | copied unchanged |

It then reports how many text files still mention the old schema name (should be 0). Other IDs (SharePoint site,
list or folder ids, URLs) are NOT changed: the copy points at the same sources until you edit them.

## 4. Create the copy online (owner-run, WRITES to the environment)

`scripts/create_agent_online.py` does it in one command: `pac copilot init` (authoring mode `cli-copilot` when
settings.mcs.yml says `template: cliagent-...`, else `classic`) into a scratch folder with the copy's name and schema
name, lays the copy's files over it (not `.mcs/` or `agent.sync.yaml`), runs `pac copilot push`, then copies the new
`.mcs/` binding into the copy so `push_agents.py` works on it afterwards. Dry run by default; live needs
`--execute --confirm-token CREATE-COPILOT-AGENT`. The publisher prefix must be the one in that environment (the
schema name must start with it). Refuses a workspace that already has `.mcs/`.

```powershell
python scripts\create_agent_online.py .\agents\copilot-studio-agents\<copy-folder> --environment <ENV-ID> --publisher-prefix <prefix>
python scripts\create_agent_online.py .\agents\copilot-studio-agents\<copy-folder> --environment <ENV-ID> --publisher-prefix <prefix> --execute --confirm-token CREATE-COPILOT-AGENT
```

Then in Copilot Studio: open the agent, Knowledge tab (sources Ready), run tests, publish. Not yet verified end to end for
every agent type: check each step's output.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `already exists; refusing to overwrite` | Pick another new name, or remove the old copy yourself. |
| `Could not read schemaName` | The source is not a cloned workspace; clone it first (download-agents.md). |
| Schema name already used online | Pass a different `--schema-name`; Dataverse schema names must be unique. |
