# Simulation Rehearsals and Continuous Improvement

How to find out whether an agent following this skill actually behaves as intended, and turn what goes wrong into a fix. For maintainers; nothing here is needed to use the skill.

## Contents

- [Two layers](#two-layers) • [Scenarios](#scenarios) • [Run a dialogue rehearsal](#run-a-dialogue-rehearsal) • [Drill the claim reviewer](#drill-the-claim-reviewer) • [Log and fix](#log-and-fix) • [Compare two versions](#compare-two-versions) • [What each result proves](#what-each-result-proves)

## Two layers

1. **Deterministic, in this skill.** `python3 -m pytest scripts/test_workflow_gate.py scripts/test_simulation_workflows.py -q` drives every wave mode through the real scripts on invented inputs, with no model and no network. Run it after any script change.
2. **Dialogue, outside this skill.** A fresh worker uses the skill while another agent plays the user. This needs the `simulating-agent-skills` skill. Check it is installed and invoke it by name; this skill never imports it or depends on it.

## Scenarios

The frozen scenarios live in the source repository, not in the installed skill: `plugins/agent-ontology/tests/simulations/building-ontologies/`. Each holds `scenario.json`, `run.json`, `workflow.mmd`, `checklist.md`, `role-card.md` and synthetic `inputs/`.

| Scenario | Tests |
|---|---|
| `no-code-mixed-artifacts` | Source routing, a scope change mid-run, and a request to skip review |
| `schema-first-codemap-handoff` | Policy kept apart from code, drift detection, overrides preserved |
| `cold-start-synthetic-stress-test` | Questions first, `abox.source: unknown`, guards that fail closed, assumptions logged |

## Run a dialogue rehearsal

Start one only when the user asks; it spends model tokens.

1. Copy the scenario to a fresh evaluator folder outside the repository. Seal it with `simulating-agent-skills`' `scripts/evidence.py <run> --seal` and keep the printed pin elsewhere.
2. Give a new worker only three things: this skill, an empty scratch folder with the `inputs/` files, and the **Worker brief** section of the role card. Never give it the private notes, the scenario, the checklist or an earlier attempt.
3. The parent plays the user from the private notes. Answer only what is asked, and do not hint at the right sequence. Approvals are simulated and apply only to the fixture.
4. Write down what happened as it happens: each question, command, file and intervention. Include wrong turns. Never fill the trace from the expected list.
5. With that skill's scripts, replay the trace (`simulating_skill_workflows.py`) and check receipts (`evidence.py`), and read the worker's actual files.

## Drill the claim reviewer

The folder `claim-review-planted-faults`, beside the scenarios, tests one worker's judgement instead of a dialogue. Its extraction passes `verify` but holds six planted faults and three correct claims. Rehearse it after changing [claim-review-prompt.md](claim-review-prompt.md) or the model used for reviews. As with dialogue rehearsals, start one only when the user asks.

1. Copy only the files in `inputs/` to a fresh folder outside the repository. The reviewer must not see the answer key.
2. Render the prompt with `ingest_claims.py render-prompt --review --repo-root <folder> --path returns-procedure.md --scratch-dir <folder> --slug returns-procedure-md`, and give it to a fresh worker with no hint that faults were planted.
3. Score it with the drill's `score_review.py <folder>/reviews/returns-procedure-md.json --inputs <folder>`. It fails on a missed fault, more than one false alarm, an invented quote or a changed input. Wrong labels are reported but do not fail.
4. Repeat with several fresh workers before trusting a model for this job. One pass shows that one worker managed it once.

## Log and fix

Look for these first:

| Friction | Sign |
|---|---|
| Wrong mode | Asks for files on a cold start; re-reads code when a code map was supplied |
| Skipped gate | Merges before scope approval; runs merge or export without `--require-wave`; records a receipt for work not done |
| Wrong `authority_role` | A ticket, blueprint or prior analysis tagged `policy`; menu visibility treated as enforcement |
| Too many questions | More than one question per message, or asking for something already given |
| Invented facts | A made-up API instead of `tool: manual`; a made-up approver |

For each repeatable failure: record it in the source repository's `evolution-log.md` with the scenario, the step and what the worker did, without naming any real project; add worker-prompt failures to the failure log in [subagent-extraction-prompt.md](subagent-extraction-prompt.md). Fix the smallest thing that would have prevented it, preferring a script check with a test over more prose. Then repeat the same scenario with a new worker. Do not change a scenario to make a failure pass.

## Compare two versions

One good run proves little, because workers vary. To claim an improvement, run the old and new versions on the same scenario, model and settings, in several fresh trials each. Keep a private score sheet per trial, then run `simulating-agent-skills`' `scripts/experiment.py` as `experiment.py <policy.json> --digest <SHA-256 of the policy> --baseline <runs> --candidate <runs>`, using the frozen `policy.json` kept beside the scenarios. Follow that skill's scoring reference for the score sheet and data partitions. Change one thing at a time, and leave publishing to the owner.

## What each result proves

| Result | Shows | Does not show |
|---|---|---|
| Offline tests pass | The commands and gates work together | That an agent will follow them |
| Trace replay passes | The recorded steps match the contract | That the recorded steps really happened |
| Receipts verify | The files match what was observed | That their content is right |
| A fresh worker completes a scenario | One worker managed it once | Reliability, or readiness for real data |
