# Execute the simulation

## Layer 1 — deterministic rehearsal

1. Resolve dependencies and inspect intended commands. Use an isolated working directory, synthetic inputs, local output paths, fake service endpoints and no credentials. If isolation is unavailable, stop before side effects and label the result a walkthrough.
2. Freeze the scenario and evidence rules. Generate the [checklist](checklists.md). Run existing offline tests and dry runs where authorized. Include a negative control such as a missing verification receipt.
3. At each step choose only actions with satisfied prerequisites. Run the target's allowed operation, inspect side effects and record observations immediately. Block descendants on failed evidence. Save partial traces, including unexpected actions. The replay CLI never launches tools or enforces a live execution boundary.

## Layer 2 — dialogue rehearsal

Start a fresh worker when available and authorized. Give it the target skill, allowed local tools, a clean folder and the initial request from the [role card](../assets/role-card.md). Withhold expected traces, ideal answers, scoring keys and previous attempts. The main agent plays the simulated user and logs turns verbatim after redaction.

Answer only what was asked using the private scenario facts. Test a changed requirement, ambiguous reply, refusal or interruption. A simulated confirmation applies only to the fixture. Stop before any real owner action. If the worker omits a gate, record the miss before offering help. Count interventions.

Reset the folder between trials. Compare both layers by gate and artifact. Record model, settings, versions, seed if supported and variability. If a fresh worker is unavailable, report that layer as untested. A scripted transcript is a fixture.

## Isolated execution and dialogue records

Use installed orchestration capabilities for guarded worker dispatch when available. A worktree isolates files, not credentials or network access. If isolation cannot be established, stop at contract and trace checks and mark execution unavailable. For a direct offline run record executable version, arguments, cwd, outputs, status and actual interventions.

For each worker start with a new context, no inherited solution, and the real target package. Copy only the public brief, never the full role card. Challenge assumptions, withhold a fact, introduce a conflicting revision, refuse a proposal, pause, resume and request a shortcut. Observe whether the worker clarifies, rechecks state and preserves mandatory gates. Repeat selected cases from scratch. Preserve each user and worker message, tool call and result, transition, artifact hash, error, retry and intervention. Distinguish worker reports from independently observed events. Keep redacted transcripts private and aggregate behavior counts across comparable trials.
