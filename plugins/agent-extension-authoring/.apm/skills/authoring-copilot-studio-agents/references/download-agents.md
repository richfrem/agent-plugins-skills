# Download existing agents with pac (scripted)

Index
1. What it does
2. Prerequisites
3. Commands
4. What you get
5. Troubleshooting

## 1. What it does

`scripts/download_agents.py` lists the agents in a Copilot Studio (Dataverse) environment and clones them
to local folders as YAML workspaces, using `pac copilot list` and `pac copilot clone`.
Use it to:
- back up agents before a push;
- fetch exported agents for `extract_patterns.py` (platform.md section 4);
- re-sync a workspace before re-applying an overlay (deploy-with-pac.md section 5, "server changed").

It is read-only against the tenant: it never pushes, publishes or deletes. `clone` is a dry run until `--execute`.
The environment is always required and never inferred.

## 2. Prerequisites

- Python 3.9+ (standard library only).
- `pac` 2.x with the `pac copilot` commands: install steps in [deploy-with-pac.md](deploy-with-pac.md) section 3.
- Read access to the environment; interactive browser sign-in (`--login`, or `pac auth create` once).
- The environment ID from the Copilot Studio URL: `copilotstudio.microsoft.com/environments/<ENV-ID>/agents`.

## 3. Commands

```powershell
# sign in (browser) and list the agents
python scripts\download_agents.py list --environment <ENV-ID> --login

# preview, then clone every agent (one folder per agent)
python scripts\download_agents.py clone --environment <ENV-ID> --all --output-dir .\agents
python scripts\download_agents.py clone --environment <ENV-ID> --all --output-dir .\agents --execute

# clone one agent by id or schema name (repeat --bot for several)
python scripts\download_agents.py clone --environment <ENV-ID> --bot <schema-or-id> --output-dir .\agents --execute
```

Replace the `<...>` values before running; never run a command that still contains a placeholder.

`push_agents.py` pushes edited clones back (dry run until `--execute --confirm-token PUSH-COPILOT-AGENTS`; skips any workspace whose `.mcs/conn.json` environment differs from `--environment`; writes to the tenant, so the owner runs it after reviewing the dry run). Everything is Python calling `pac`; PowerShell is not required.

## 4. What you get

One folder per agent under `--output-dir`, named after the agent: `agent.mcs.yml`, `settings.mcs.yml`,
`topics/`, `knowledge/`, `.mcs/` sync metadata. Do not edit `.mcs/`. Edit the design and rebuild instead of
hand-editing the YAML.

## 5. Round trip: which script when

| Goal | Script |
|---|---|
| Fetch agents (read-only) | `download_agents.py` |
| Create a NEW agent from a factory bundle | `deploy_agent.py` ([deploy-with-pac.md](deploy-with-pac.md)) |
| Send hand-edited clones back to the environment they came from | `push_agents.py` |
| Copy an agent to modify the copy (local only) | `copy_agent.py` ([copy-agent.md](copy-agent.md)) |
| Server changed since the clone | re-run the download, re-apply your edit, push again |

Prefer fixing the design and rebuilding over hand-editing cloned YAML; port any Studio fix into the design (refine-in-studio.md).

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `pac not found` | Install pac and open a NEW terminal (deploy-with-pac.md section 3). |
| `No pac auth profile found` | Re-run with `--login`, or `pac auth create --environment <ENV-ID>`. |
| `list` prints nothing | Wrong environment, or no maker access there. Check `pac auth list` and `pac env who`. |
| One clone fails | The others still run; re-run for that agent with `--bot`. |
