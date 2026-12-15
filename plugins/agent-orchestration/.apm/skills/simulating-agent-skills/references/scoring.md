# Evaluate and compare versions

## Freeze the experiment

1. Identify baseline revision, failure hypothesis, primary metric, minimum gain, trial limit, ceiling on cost and stop rules.
2. Freeze the [scenarios](graph-planning.md), dataset partition, expected behavior, tool versions, safety rules and [policy](../assets/policy.json). Keep the policy SHA-256 and each [run pin](evidence.md) independently. Separate development, validation and held-out families. Never give the optimizer test answers or control over judging.
3. Execute baseline trials from clean folders. Log real actions and artifacts, failed attempts, independent checks, model configuration and seed where available. Preserve partial failures.
4. Identify the earliest divergence. Classify it as a missing prerequisite, ambiguous instruction, tool selection, implementation defect, missing evidence or evaluator conflict.
5. Choose one change. Prefer code for deterministic faults. Other options include a workflow edge, checklist, reference, template, script, routing instruction or validation routine. Never relax a mandatory gate.
6. Apply the candidate in a separate copy with the original contract and acceptance suite. Record the diff and rollback. Keep originals untouched.
7. Repeat deterministic checks including negative controls. Repeat relevant fresh-worker trials and unchanged regression tests. Match scenarios, model settings and seeds, alternating order for variable trials.
8. Compare paired episodes. Reject a critical regression. If the apparent gain is noisy, results are incomplete or a required test is missing, record inconclusive. Confirm a selected candidate once on unseen cases.
9. Log the recommendation and separate human decision. Present the actual diff, unresolved risk, trial counts, version identifiers and rollback. No automatic promotion, deployment or scheduled retraining.

## Observer records and points

Copy the [private template](../assets/judge-template.json) to each evaluator folder as `judge.json`. Replace every null score and evidence entry with an observed rating and its supporting step ID. The template deliberately fails until complete. Use a receipt that binds the grading notes, artifact or test report to that step. Keep unavailable timing, cost and seed null. Record model configuration as a stable identifier or JSON object. Use a unique run ID per episode and a positive trial number within each scenario.

- **Action reward** is independent numeric feedback keyed by observed gate, such as +1 for resolving ambiguity. Keep it empty if unmeasured. The CLI never adds it to quality.
- **Episode quality** is the sum of earned points in an evaluator-defined 100-point allocation. Freeze concrete rating anchors before comparing runs. Award points for demonstrated requirements, correct process, valid structure, working behavior, output quality, preserved functionality, efficient execution and recovery. Record explicit reasons for zero credit. Do not invent ratings for unknown outcomes. Keep incomplete cases visible outside aggregate claims.
- **Hard failures** include any unauthorized action, missed approval, mandatory requirement failure, corrupt output or unverifiable critical result. List them explicitly even if all ratings are perfect. The CLI adds receipt and trace errors and any shortfall in mandatory dimensions. Workflow, structure, function and regression always require full credit. An invalidated score is diagnostic only.
- **Version performance** includes every submitted episode, passed count, mean quality, paired deltas and vetoes. Require the same planned roster and account for omitted trials before review. The CLI cannot detect a case omitted from both arms.

## Run and retain reports

From the skill root, replace POLICY, HASH and folder names with evaluator-controlled locations. Use a new report path for each run.

```sh
python -B scripts/experiment.py POLICY --digest HASH --baseline b1 b2 > baseline.json
python -B scripts/experiment.py POLICY --digest HASH --baseline b1 b2 --candidate c1 c2 > comparison.json
python -B scripts/experiment.py POLICY --digest HASH --baseline b1 b2 --candidate c1 c2 --later d1 d2 > history.json
```

Use SHA-256 of the exact policy bytes. The JSON report retains hashes, private ratings, action feedback, findings, costs and identity.
Exit 1 records a veto, 2 an invalid experiment, 0 a successfully evaluated report. Read the decision even on zero.
Match experiment, dataset, partition, evaluator, scenario, contract, source hashes, bindings, trial, seed and model.
A candidate can only reach human_review with a positive gain meeting the threshold outside development and no hard failures.
Use separate comparisons for validation and held-out. The history command accepts repeated later groups and emits Mermaid curve text for at least three ordered versions. Rejected iterations remain visible. Never tune on held-out data.

Keep reports in a private experiment folder. For an installed `improving-skills-in-lab`, hand off the sanitized findings via its log mode with experiment ID, target and report path. Its existing ledger and chart cover instruction-only KEEP/DISCARD iterations. Preserve its frozen scorer and historical TSV. Use `evaluating-agent-outcomes` for general work-contract ratings and cost accounting when installed. This observer adds evidence-bound point budgets and matched trials. It does not import sibling scripts.

## Move 37 research boundary

| Method | Example | Status |
|---|---|---|
| Deterministic optimization | Enforce a reviewed-plan digest before build | Native domain change, verified separately |
| Skill artifact iteration | Compare a revised runbook against the baseline | Implemented paired reporting |
| Search | Compare inventory-first and question-first legal moves | Experimental, agent-supervised |
| Reinforcement learning | Train a policy over repeated state transitions | Proposed only |

A game needs observable state, available artifacts, remaining budget, legal ready actions, deterministic validation, action rewards, independent final judgments, fixed baselines and unseen cases. Stop on illegal actions, owner handoff, completion or budget exhaustion. Reject reward hacking. Compare simple rules and bounded search before proposing separately reviewed training. No PyTorch dependency, trained model or demonstrated policy benefit.
