# Triggers (autonomous runs)

Checked on Microsoft Learn on 2026-12-07 (refresh after 2026-03-07). Pages: authoring-trigger-event (09/09/2026), authoring-triggers-about (11/04/2026) under https://learn.microsoft.com/en-us/microsoft-copilot-studio/ . Classic agents only; the Microsoft Copilot harness has a different, preview trigger experience.

- A trigger makes the agent act without a user message: for example a SharePoint item or OneDrive file created, a Planner task completed, a new email, a Dataverse row change, or a **Recurrence** (schedule). Needs generative orchestration; built on Power Automate triggers; which ones appear depends on the organization's data policies.
- Add: agent > **Overview** > Triggers > **Add trigger** > choose > sign in > Next > set parameters and payload. The agent needs tools or topics to call and instructions saying which to use.
- Payload: JSON or text sent to the agent like a user message. Add trigger-specific instructions in it. Edit later with the trigger's three dots > Edit in Power Automate.
- **Run-as identity: the trigger connector uses the maker's account.** On publish a warning says users could reach data they should not through the agent. Use a dedicated least-privilege service account rather than a personal one, and keep trigger filters narrow.
- Instructions for triggered runs should limit which tools may be called after reading data (guards against injected content in payloads). Keep chains under 15 actions.
- Test with the Test trigger icon (pick a recent event) and the activity map. The agent reacts automatically only once published; republish after changes.
- **Cost:** each payload bills like a user message; agent actions are 5 credits each; agent-flow actions 13 credits per 100. Autonomous runs are always charged, even for Microsoft 365 Copilot-licensed users. A recurrence every 10 minutes means a payload every 10 minutes. Very frequent triggers can hit quotas and throttling. Admins can block event triggers per environment.
- Not verified: the exact name of a "when a new email arrives" trigger, and availability of each trigger in GCC. UNVERIFIED.
- The factory does not generate triggers: create them in the Studio UI after the push, and record them in the design's guardrails and billing sections.
