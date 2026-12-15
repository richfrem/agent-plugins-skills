# Publishing paths: pac or browser

"Publish" means three different things. Name the stage before choosing a path. Checked on Microsoft Learn on 2026-12-07 (refresh after 2026-03-07).

| Stage | What it means | Where |
|---|---|---|
| 1. Load | Get the factory's agent files INTO a Copilot Studio environment | Path A (pac) or Path B1 (browser solution import) |
| 2. Publish | Publish the agent inside Copilot Studio so it is live | Publish button, or `pac copilot publish` |
| 3. Distribute | Make the published agent available to users in Teams and Microsoft Copilot | Channels page, then share link, org catalog, or admin upload (Path B2) |

The factory zip is none of these packages: it is a bundle of overlay files and scripts. It is not a solution file and not an app manifest. See [deploy-with-pac.md](deploy-with-pac.md).

## Path A: pac (stages 1 and 2)
1. Load: `pac auth create`, `pac copilot init ...`, apply the overlay, `pac copilot push` (full steps and what Studio shows at each stage are in deploy-with-pac.md).
2. Publish from the command line using the **Agent ID (GUID)** from `<workdir>\.mcs\conn.json` (`AgentId`):
   `pac copilot publish --bot <AGENT-GUID> --environment <ENV-ID>`. `--bot` is required; `--environment` is optional (defaults to the signed-in profile's environment).
   **Warning:** passing a schema name (`--bot cr8c3_MyAgent`) can fail with `"No bots were found using search pattern"` or `OrganizationServiceFault`. Always prefer `AgentId` from `.mcs\conn.json`, or open the agent in Copilot Studio and click **Publish**.
3. Confirmed end-to-end (2026-12-15): `pac copilot publish --bot <AgentId> --environment <EnvId>` succeeded (`Published successfully!`). It can intermittently fault right after `push` — retry once or click **Publish** in Studio.

## Path B1: browser solution import (stage 1 without a push)
Use when you prefer to load through the browser, or when a push is blocked. It still needs `pac` once, because the solution .zip is produced by `pac copilot pack` (local only: no sign-in, no environment).
1. Locally: `pac copilot init` WITHOUT `--environment`, apply the overlay, then `pac copilot pack --publisher-prefix <prefix> --project-dir .\<workdir> --output-path .\out`. This writes the solution .zip.
2. In the browser: open the target environment's solution explorer in Copilot Studio (or Power Apps > Solutions), choose **Import solution**, upload the .zip, follow the wizard. If the import fails, **Download log file** and read the XML; the usual cause is a missing required component.
3. Open the imported solution > Objects > Agents > the agent. **Configure authentication again**, then **Publish**: an imported agent must be published before it can be shared. Its icon can take up to 24 hours to appear everywhere.
Requirements and cautions (authoring-solutions-import-export, 11/16/2026): at least the System Customizer role; import brings the instructions, but check that topics and knowledge arrived; imported agents may lack the icon and channel details; managed solutions cannot be exported; do not remove an agent's components directly from a solution.
A browser-only route with no pac at all does not exist for the factory output today. Producing the solution .zip inside the factory build would need a script change that the owner must approve.

## Path B2: browser distribution (stage 3)
Use after the agent is published. This is the "Upload agent" screen (steps: Upload agent, Publish to users, Review and finish; "Upload manifest file (.zip)").
1. In Copilot Studio: agent > **Channels** > **Microsoft 365 and Microsoft Teams** (Teams and Microsoft Copilot) > Add channel (leave "Make agent available in Microsoft Copilot" ticked if wanted) > **Availability options** > **Download .zip**. This zip is the agent's app manifest package that Copilot Studio generates; it is not the factory bundle and not a solution.
2. Either upload it yourself in Teams (Apps > Manage your apps > Upload an app, if policy allows custom apps), or hand it to an admin to upload in the Microsoft 365 admin center: Copilot controls > **Agents** > **Upload custom agent** > Choose file > verify name, icon, host products > Next > choose users (for testing pick **Just me** or one test group) > Next > review permissions > **Finish deployment**. (agent-upload-agents, 09/09/2026)
3. Admin role needed for the admin center upload: not stated on that page: UNVERIFIED; ask the tenant admin.
Other distribution options on the same Availability options menu: copy an install link (only people with access can use it), show to teammates and shared users (Shared with you section of the Microsoft 365 Agent Store), or submit to the org catalog for admin approval ("Show to everyone in my org"). Changing the icon or descriptions of an approved agent needs a new approval; content changes only need a republish. (publication-add-bot-to-microsoft-teams, 11/19/2026)

## Which path
| Situation | Use |
|---|---|
| pac works and you can sign in | Path A (push, then publish) |
| pac works locally but push is blocked | Path B1 (pack, browser import, publish) |
| Agent is already published and users need it | Path B2 (channel, then link, catalog or admin upload) |
| No pac and no way to get it | Build by hand in Copilot Studio from the design file |

## After publishing: known gotchas (publication-add-bot-to-microsoft-teams, 11/19/2026)
- Publish at least once before installing in Teams or Microsoft Copilot. In an open chat type "start over" to see new content.
- The Microsoft Copilot channel does not support the Conversation Start topic, so a custom greeting does not show there; use conversation starters instead. Teams does show it.
- Group chats and channels cannot use knowledge that needs end-user sign-in (for example SharePoint): 1:1 chats only.
- A generic SystemError after republishing: turn the app off and on in the Teams admin center, or toggle the Teams channel off and on, then republish.
- Teams allows custom app uploads only if the organization's policy permits it.

## Result log
- Confirmed 2026-12-15: `pac copilot publish --bot <AgentId> --environment <EnvId>` succeeded for `CSB Criminal Agent (Std)` (`Published successfully!`). Schema-name `publish` faulted with `OrganizationServiceFault`.
- Still to confirm: pack-and-import (Path B1) and manifest upload (Path B2).
