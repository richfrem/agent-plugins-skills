# Plan a scenario graph

Inventory the actual entry point, runbook, scripts, ledgers, acceptance tests, diagrams, dependencies and owner gates. Map each consequential action to inputs, prerequisite IDs, observable result, evidence path, allowed actor, failure response and resume rule. Resolve contradictions before freezing expectations. A diagram alone cannot establish compliance.

Use [scenario.json](../assets/scenario.json) as a shape example. The only top-level keys are `scenario` and `steps`. Each step has `requires` (unique direct predecessors) and `expect` (one observed result label). IDs start with an ASCII letter and continue with letters, digits or underscores. Store actor and evidence details in the separate [record](../assets/run-record.md).

- Treat the JSON as the executable contract for one path. Generate [Mermaid](../assets/workflow.mmd) and the checklist from it. Compare existing human diagrams edge by edge with the contract, including conditional paths. The CLI checks its own generated format only.
- Model independent reads as siblings and require every prerequisite at joins. Serialize writes to shared outputs. A layer gives a possible schedule. Any valid topological order can pass.
- Split optional paths, refusal, missing receipts and timeout into distinct cases. A blocked case ends with an observed stop and absence-of-write check. Never omit the blocked action from the observation log if it occurs.
- Bound loops by unfolding attempts into distinct nodes. The example requires a new plan and confirmation after a revision. For larger loops use a supervised outer loop with a budget and a fresh DAG per attempt.
- For a single conversational skill, use a short chain such as ask, clarify, answer, verify. Avoid inventing parallel work.

For live orchestration planning, consult an installed `orchestrating-agent-work` by name. Its execution manifest is a different format. Never submit this scenario as a runner manifest.

## Evidence before dispatch

For serious trials freeze [run bindings](evidence.md) for every step before work starts. Bind source hashes, approval subjects, artifacts and independent validation logs. Use separate IDs for each revision to preserve state. Keep the same gate requirements for both versions. A candidate that needs a different contract starts a separately reviewed experiment.
