# Deploy the factory zip with the Power Platform CLI (pac)

Index
1. What the zip is
2. Prerequisites
3. Install pac
4. Deploy steps (incl. what you see at each stage)
5. Troubleshooting
6. Experience note
7. First-run result log

## 1. What the zip is

- The factory zip is a bundle of overlay YAML, helper scripts and a HANDOFF file. It is **not** a Power Platform solution file.
- It cannot be uploaded in Copilot Studio and cannot be imported with `pac solution import`.
- Unzip it first and run the scripts from the unzipped folder.
- The factory never creates anything in an environment. A person with sandbox access loads it.
- Never claim an agent is in an environment.

## 2. Prerequisites

- Windows PowerShell (or the VS Code terminal).
- Power Platform CLI (`pac`). Its .NET requirement: **pac 2.x and later need .NET 10; pac 1.x needs .NET 9** (Microsoft Learn, CLI troubleshooting). Install the **.NET 10 SDK**, not just the runtime: `dotnet tool install` is run by the SDK, so `dotnet --list-sdks` must show a 10.x entry.
- Python 3 with PyYAML (`pip install pyyaml`).
- Maker access to the target environment.
- The environment ID, from the Copilot Studio URL (`copilotstudio.microsoft.com/environments/<ENV-ID>/...`) or, once signed in, from the `Environment ID` line of `pac env who`.
- The publisher prefix of the solution publisher in that environment (Power Apps > Solutions > Publishers > Prefix column). Never guess it.

## 3. Install pac

Source: Microsoft Learn, "Install and Configure Microsoft Power Platform CLI"
(learn.microsoft.com/en-us/power-platform/developer/cli/introduction). Three methods.

**a) .NET tool (works in PowerShell, CMD and Bash)**
1. Run `dotnet --list-sdks`. If there is no 10.x entry, install the **.NET 10 SDK** (https://aka.ms/dotnet/download, or `winget install Microsoft.DotNet.SDK.10`; 9 for pac 1.x). Pick 10, not a newer preview. Open a NEW terminal afterwards. Having only the .NET 10 runtime is not enough.
2. Run `dotnet tool install --global Microsoft.PowerApps.CLI.Tool`
3. Open a NEW terminal (the tools path is `%USERPROFILE%\.dotnet\tools`).
4. Update later with `dotnet tool update --global Microsoft.PowerApps.CLI.Tool`.
5. Run from a normal user folder (for example your user folder), not `C:\Windows\system32`. The tool installs into your user profile; no admin shell is needed.

**b) Visual Studio Code extension "Power Platform Tools".** pac works in the VS Code terminal only, unless the extension is enabled for CMD/PowerShell.

**c) Windows MSI.** Windows only; may need admin rights.

**Verify:** run `pac` (it prints the version) or `Get-Command pac`.
"pac is not recognized" means it is not installed, or the terminal was not restarted.
Then run `pac copilot help` and confirm it lists init, push, clone, pull and pack.
The copilot commands are new: update the CLI if they are missing.

Note: the exact dotnet package name comes from tool knowledge, not the Learn page. Re-verify if this note is older than 90 days.

**If a government laptop blocks installs:** ask IT or desktop support for the .NET SDK and the Power Platform CLI, or ask a colleague who has pac to run the steps. The fallback is building by hand in Copilot Studio from the design file (ask for a click-by-click guide).

## 4. Deploy steps

Diagram of the steps (with the failure paths). Blue = local only, amber = changes the environment. Give the owner ONE step at a time and wait for their output.

```mermaid
%% Deploy the factory zip with pac (Option A). Matches references/deploy-with-pac.md section 4.
%% Each step is run by the sandbox owner and checked before the next one.
flowchart TD
    S1["1. Unzip the bundle<br/>Expand-Archive, then open PowerShell in the bundle folder<br/>Check: dotnet --list-sdks (10.x), pac, python --version"]
    S2["2. Check sign-in<br/>pac auth list<br/>Active profile = the sandbox"]
    S3["3. Get the environment ID<br/>pac env who<br/>Copy the Environment ID line"]
    S4["4. Create the empty agent online<br/>pac copilot init --authoring-mode classic<br/>--name --publisher-prefix --schema-name --environment --project-dir workdir<br/>workdir = a DIFFERENT, empty folder"]
    S5["5. Preview the overlay (changes nothing)<br/>python scripts/apply_to_workspace.py overlay workdir --schema-name X --dry-run"]
    S6["6. Apply the overlay (local folder only)<br/>same command without --dry-run<br/>Nothing changes online yet"]
    SK["6b. Knowledge files (if the bundle has knowledge-documents/)<br/>pac copilot pull, then copy the files into workdir/knowledge/files<br/>Without this the agent has NO knowledge"]
    S7["7. Validate the workspace<br/>python scripts/validate_agent.py workdir --schema-name X<br/>Need 0 errors"]
    S8["8. Push to the sandbox<br/>pac copilot push --project-dir workdir<br/>Uploads topics AND knowledge files; check N change(s) pushed"]
    S9["After the push, in Copilot Studio<br/>Knowledge tab: every file Ready (indexed)<br/>Pick the model, run tests.csv, then Publish<br/>Operational only when all five deployment states are met"]
    F1{{"Push stops: server changed"}}
    F2{{"Validation errors"}}
    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> SK --> S7
    S7 -->|"0 errors"| S8
    S7 -->|"errors"| F2
    F2 -->|"fix the design, rebuild, restart at step 5"| S5
    S8 -->|"ok"| S9
    S8 -->|"server changed"| F1
    F1 -->|"pac copilot pull, re-apply overlay (step 6), push"| S6
    classDef local fill:#e8f0fb,stroke:#003366,color:#003366;
    classDef online fill:#fff3d6,stroke:#8a6d00,color:#4a3a00;
    class S1,S2,S3,S5,S6,SK,S7 local;
    class S4,S8,S9 online;
```

### Option A (recommended): live agent first, then push
1. Unzip to a folder and open PowerShell there.
2. Sign in: `pac auth create`
   - Optional: `--environment <ENV-ID>`.
   - Use `--deviceCode` if there is no interactive browser.
   - With several profiles: `pac auth list`, then `pac auth select --index N`.
3. Create the agent:
   ```powershell
   pac copilot init --authoring-mode classic --name "<Agent Name>" --publisher-prefix <prefix> --schema-name <schema> --environment <ENV-ID> --project-dir .\<workdir>
   ```
   `<workdir>` must be a DIFFERENT, empty folder from the unzipped bundle folder, to avoid a name clash.
4. From the unzipped bundle folder, apply the overlay (add `--dry-run` first to preview):
   ```powershell
   python scripts\apply_to_workspace.py overlay .\<workdir> --schema-name <schema>
   ```
5. If the design has uploaded-file knowledge (the bundle has a `knowledge-documents/` folder): pull, then copy the files into the workspace (VERIFIED 2026-12-07, see knowledge-sources.md):
   ```powershell
   pac copilot pull --project-dir .\<workdir>
   New-Item -ItemType Directory -Force .\<workdir>\knowledge\files | Out-Null
   Copy-Item .\knowledge-documents\*.md .\<workdir>\knowledge\files -Force
   ```
   Skip this and the agent is imported but has NO knowledge: it is not operational.
6. Optional check:
   ```powershell
   python scripts\validate_agent.py .\<workdir> --schema-name <schema>
   ```
7. Push (uploads the knowledge files too; the output should say how many changes were pushed):
   ```powershell
   pac copilot push --project-dir .\<workdir>
   ```
8. In Copilot Studio: open the agent, open **Knowledge** and confirm every file shows **Ready** (indexing complete), then confirm the orchestration, general knowledge and authentication settings. Run `tests.csv` in the test pane, then Publish and add the channel.

### What you see in Copilot Studio at each stage

The designed topics do NOT appear after `init`. This is expected, not a failure.

| Stage | Where the change is | What Copilot Studio shows |
|---|---|---|
| After `pac copilot init` | Online (empty agent created) and local project | The agent exists and is already published, with the template's default Custom topics (Goodbye, Greeting, Start Over, Thank you), 9 System topics, blank Instructions, no description and the default greeting. None of the designed topics are there. |
| After `apply_to_workspace.py ... --dry-run` | Nowhere | Nothing. It only lists the changes. |
| After `apply_to_workspace.py` (overlay, no `--dry-run`) | Local project folder only | Nothing changes online yet. |
| After `pac copilot push` | Online | Open **Topics** and refresh the page (refresh icon beside "Last refreshed"). The designed topic appears under **Custom** (for Hello World: "Hello world", Custom count 4 to 5). Instructions, conversation starters and the Generative AI settings are filled in. |

Notes after the first push:
- The template's default Custom topics (Greeting, Goodbye, Start Over, Thank you) and the default **Search** unknown-intent topic stay in place. The overlay only replaces the four system topics it generates (ConversationStart, Escalate, Fallback, OnError). If a default topic answers a message that a designed topic should answer (for example Greeting answering "hello"), turn it off with the **Enabled** toggle on its row, or add it to the design as a topic.
- To see a topic's flow, open **Topics > Custom > <topic name>**. The canvas shows the same steps as the design's Mermaid diagram (flow.mmd), drawn as stacked cards.

Other ways to publish or distribute (pac publish, browser solution import, the admin-centre "Upload agent" manifest screen) are in [publish-paths.md](publish-paths.md).

### Option A, scripted: one command (`deploy_agent.py` / `redeploy_existing.py`)

`scripts/deploy_agent.py` runs pre-flight validation (before `init` so a bad bundle never leaves an empty agent online), `init`, `pull` (prevents "server changed" on first push), overlay, knowledge copy, workspace validation, push, and optional publish. It is copied into every bundle's `scripts/` folder. Run it from the unzipped bundle folder, with `--workdir` a DIFFERENT, empty folder:

```powershell
# dry run: validates overlay/ and prints the plan
python scripts\deploy_agent.py . --environment <ENV-ID> --name "<Agent Name>" --publisher-prefix <prefix> --schema-name <schema> --workdir ..\workdir

# live (changes the environment; the sandbox owner runs this)
python scripts\deploy_agent.py . --environment <ENV-ID> --name "<Agent Name>" --publisher-prefix <prefix> --schema-name <schema> --workdir ..\workdir --execute --confirm-token PUSH-COPILOT-AGENT
```

- **Agent already exists online (or redeploying / "server changed"):** use `scripts\redeploy_existing.py` instead — it runs pre-flight validate → `pull` (or `clone`) → conflict/stale check → overlay → validate → `push` → optional `publish` using `AgentId` from `.mcs\conn.json`:
  ```powershell
  python scripts\redeploy_existing.py . --workdir ..\workdir --execute --confirm-token PUSH-COPILOT-AGENT --publish
  ```
- Add `--publish` to run `pac copilot publish` after the push; add `--login` to sign in first.
- `apply_to_workspace.py` strips any inherited retired `aISettings.modelNameHint` (e.g. `GPT5Chat`) from `agent.mcs.yml` and reports stale files in `actions/` or `knowledge/` with `Remove-Item` commands.
- It stops before `init` and before `push` if validation shows errors. After it finishes, still do step 8 (Knowledge tab Ready, select model in Studio, run `tests.csv`); its output alone never proves the agent is operational.
- To fetch agents back down (backup, patterns, re-sync) or to push hand-edited clones back up (`push_agents.py`, no overlay step) see [download-agents.md](download-agents.md). `deploy_agent.py` is for NEW agents from a bundle; `redeploy_existing.py` is for redeploying a bundle over an existing agent; `push_agents.py` is for existing clones without a bundle.

### Option B: solution zip
1. Run `init` without `--environment`.
2. Apply the overlay.
3. Pack and import:
   ```powershell
   pac copilot pack --publisher-prefix <prefix> --project-dir .\<workdir> --output-path .\out
   pac solution import --path .\out\<solution>.zip --environment <ENV-ID>
   ```

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `pac` is not recognized | Install pac (section 3) or open a NEW terminal. |
| `dotnet tool install` fails: "Settings file 'DotnetToolSettings.xml' was not found in the package" | A missing .NET runtime can show up this way (Microsoft Learn, CLI troubleshooting). Confirmed on first run (2026-12-07): the machine had the .NET 10 runtime but only the .NET 8 SDK; installing the .NET 10 SDK (10.0.404) fixed it and `pac` 2.16.1 installed. Run `dotnet --list-sdks` and `dotnet --info`. Install the .NET SDK/runtime the CLI needs (10 for pac 2.x+, 9 for pac 1.x). Check whether a `global.json` in the current folder tree pins an older SDK; run from a folder without one, for example `C:\Users\<name>`. Update old SDK patches. Open a NEW terminal and retry. Run from a normal user folder, not `C:\Windows\system32`; no admin shell is needed. If it still fails, use the VS Code "Power Platform Tools" extension or the Windows MSI. |
| `pac copilot` or `--authoring-mode` is unknown | Update pac and capture the exact error. |
| Agent already exists on init / empty online agent | Use `redeploy_existing.py` (do not run `init` again). See [recovery-runbook.md](recovery-runbook.md) §1. |
| Push stops because the server changed | Run `redeploy_existing.py` (or `pac copilot pull`, re-apply overlay, push). See [recovery-runbook.md](recovery-runbook.md) §2. |
| Pull conflicts (`<<<<<<<` markers) | `apply_to_workspace.py` stops with a plain message. Re-clone into a fresh folder using the Agent ID (GUID). See [recovery-runbook.md](recovery-runbook.md) §3. |
| `publish` or `clone` by schema name fails | Pass `AgentId` (GUID) from `.mcs\conn.json` instead of schema name (or retry once if `publish` faults right after `push`), or publish in Studio. See [recovery-runbook.md](recovery-runbook.md) §5. |
| `deploy_agent.py` says `--execute needs --confirm-token` | The live run needs `--execute --confirm-token PUSH-COPILOT-AGENT`; without them it is a dry run. |
| Python or PyYAML missing | Install Python 3, then `pip install pyyaml`. |
| Wrong publisher prefix | Fix it in the design and rebuild. |

## 6. Experience note

Copilot Studio home may show "Microsoft Copilot" in the Agent harness column for newer agents.
The factory builds only classic (standard harness) agents.
If push does not match the environment, capture the exact error and report it. Do not work around it.

## 7. First-run result log

First run, 2026-12-07 (Hello World Agent, sandbox environment):
- `dotnet tool install --global Microsoft.PowerApps.CLI.Tool` failed with the DotnetToolSettings.xml error on SDK 8.0.428 (runtime 10 present). After installing the .NET 10 SDK it succeeded: pac 2.16.1.
- `pip install pyyaml` already satisfied (PyYAML 6.0.4, Python 3.14).
- `pac copilot help` listed init, push, clone, pull, pack, publish and more (pac 2.16.1).
- `pac auth create --environment <ENV-ID>` signed in and connected to the sandbox.
- `pac copilot init --authoring-mode classic ...` worked: solution imported, agent created, workspace bootstrapped. The empty agent appeared in Copilot Studio straight away with only the default topics (this surprised the user; see "What you see" above).
- Overlay: `--dry-run` listed 9 changes; the real run applied the same 9 changes to the local folder. Note: the project already had a second unknown-intent topic (Search), left in place.
- `pac copilot push`: run; the **Hello world** topic then appeared under Topics > Custom (5 topics). The push output was not pasted, so exact wording is not recorded.
- Still to confirm: test-pane results for each question in tests.csv, whether the default Greeting topic intercepts "Hello", the Search topic's behaviour, and `pac copilot publish` (or the Publish button).

Second run, 2026-12-07 (Court Services Procedure Assistant, uploaded-file knowledge):
- Init, dry-run (13 changes), overlay, validate (0 errors) and push of the topics worked. The first test showed the Knowledge tab EMPTY: the zip carried the documents but nothing attached them (factory gap, fixed in v1.9 docs).
- `pac copilot pull` then copying three `.md` files into `workdir\knowledge\files` and `pac copilot push` printed "3 change(s) pushed". Knowledge tab: all three files Ready (checked straight after the push). No sidecar was written by us.
- First functional test (grounding): "I need to submit a new court filing. Can you walk me through the process?" now returns 5 numbered steps with Registry Filing Procedures RF-1 to RF-4 citations; the Activity map shows the knowledge files searched. Before the upload the same question returned "I couldn't find...". 1 of 9 tests run.
- Still to confirm: the other eight answer tests in tests.csv, source descriptions, and re-push behaviour.
