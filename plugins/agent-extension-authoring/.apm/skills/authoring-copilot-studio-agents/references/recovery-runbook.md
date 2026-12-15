# Recovery runbook (PowerShell)

Use this when a `pac copilot` or factory deploy step stops. Always set your variables once at the top of the PowerShell session.

## Where IDs and names are recorded

| Value | Where to find it | Example |
|---|---|---|
| **Agent ID (GUID)** (`$AgentId`) | `<workdir>\.mcs\conn.json` (`AgentId`), or Copilot Studio URL (`.../bots/<GUID>/...`) | `f7be1fcf-49b4-47a8-b970-db59ebdde903` |
| **Environment ID (GUID)** (`$EnvId`) | `<workdir>\.mcs\conn.json` (`EnvironmentId`), or `pac env who` | `47737793-2e28-e24c-900e-c78d3913fbf5` |
| **Schema name** (`$SchemaName`) | `<workdir>\settings.mcs.yml` (`schemaName:`), or `<bundle>\agent-design.yaml` | `cr8c3_CSBCriminalAgentStd` |
| **Display name** (`$AgentName`) | `<workdir>\settings.mcs.yml` (`displayName:`), or `<bundle>\agent-design.yaml` | `CSB Criminal Agent Std` |

```powershell
# Set once per session (replace with your real values)
$EnvId      = "11111111-2222-3333-4444-555555555555"
$AgentId    = "a1b2c3d4-e5f6-7890-abcd-1234567890ef"   # from .mcs\conn.json (botId)
$SchemaName = "cr8c3_CSBCriminalAgentStd"
$BundleDir  = ".\out\csb-criminal-agent-std"
$WorkDir    = ".\workdir-csb-criminal-std"
```

---

## 1. Agent exists online, but is empty (no instructions or knowledge)
**Cause:** `pac copilot init` created the empty agent online, then validation or push failed before topics/knowledge were pushed.  
**Fix:** Fix the design so `validate_agent.py` shows `0 error(s)`, rebuild, then run `redeploy_existing.py` (do NOT run `init` again):
```powershell
python $BundleDir\scripts\redeploy_existing.py $BundleDir --workdir $WorkDir --execute --confirm-token PUSH-COPILOT-AGENT --publish
```

## 2. Push blocked: "These items changed in the cloud"
**Cause:** Cloud default topics (`gpt.default`, `ConversationStart`, `OnError`, `Search`, `Escalate`) differ from the local workspace.  
**Fix:** Pull first, re-apply the overlay, validate, then push — or run `redeploy_existing.py` which does all of those in order:
```powershell
python $BundleDir\scripts\redeploy_existing.py $BundleDir --workdir $WorkDir --execute --confirm-token PUSH-COPILOT-AGENT
```

## 3. Pull conflicts (`<<<<<<<` markers in `agent.mcs.yml` or `topics\Search.mcs.yml`)
**Cause:** `pac copilot pull` hit conflicting local and cloud edits and wrote Git-style conflict markers. `apply_to_workspace.py` will stop with a plain-language error.  
**Fix (cleanest):** Re-clone into a fresh empty folder using the Agent ID, then redeploy:
```powershell
$FreshWorkDir = ".\workdir-csb-criminal-std-fresh"
python $BundleDir\scripts\redeploy_existing.py $BundleDir --workdir $FreshWorkDir --bot $AgentId --environment $EnvId --schema-name $SchemaName --execute --confirm-token PUSH-COPILOT-AGENT
```

## 4. Stale bundle or stale files (e.g. removed tool still in `actions\`)
**Cause:** An older build's files stayed in `--out` or `--workdir\actions\`. `apply_to_workspace.py` prints `STALE FILES` with exact `Remove-Item` commands.  
**Fix:** Run the `Remove-Item` commands printed by `apply_to_workspace.py` (or use a fresh `--workdir` with `redeploy_existing.py`), then validate and push:
```powershell
python $BundleDir\scripts\validate_agent.py $WorkDir --schema-name $SchemaName
pac copilot push --project-dir $WorkDir
```

## 5. `pac copilot publish` or `clone` fails
**Symptom:** `"No bots were found using search pattern"` or `OrganizationServiceFault` (`FaultException`) on `publish`, or `DataverseRequestException` on `clone`.  
**Fix:** Pass the **Agent ID (GUID)** (`$AgentId` from `.mcs\conn.json` -> `AgentId`) instead of `$SchemaName`. If `publish` faults right after `push`, retry once; if it still faults, open the agent in Copilot Studio and click **Publish**:
```powershell
pac copilot publish --bot $AgentId --environment $EnvId
```
