---
name: simulating-agent-skills
plugin: agent-orchestration
description: >-
  Guides an interview to simulate, harden or improve another agent skill. Use for offline skill rehearsals,
  simulated user Q&A with a fresh worker, workflow DAGs, executable checklist gates, output verification,
  paired training and test datasets, external sidecar evaluation or bounded game experiments comparing skill versions. For live task execution use the target skill.
argument-hint: "[simulate|harden|improve] [skill name or source path]"
---

# Simulating agent skills

## Constraints

Guide the user in the main conversation. Identify the target and read its entry point first.
Default to an external, read-only rehearsal. Keep runs in fresh scratch space outside the target.
Use synthetic data, local stubs and dry runs. Never grant real approvals, sign, publish or train on private traces.

## Contents

- [Interview](#interview) · [Workflow](#workflow) · [Quick start](#quick-start) · [Verification](#verification)

## Interview

Follow [guided intake](references/guided-intake.md) one unresolved decision at a time.
Start with “Which skill do you want to test or improve, and what should change?”
Inspect it, then recommend an external rehearsal, built-in safeguards or a hybrid.
Explain graph planning, deterministic checks, two-phase simulation, paired trials and optional game search
only where useful. Treat reinforcement learning as a feasibility discussion.
For optimization ask whether [paired datasets](references/datasets.md) exist and where each partition lives.
Present a [configuration](assets/configuration.md) with the proposed checks, edit scope, budget and stop rules.

| Mode | Deliverable |
|---|---|
| simulate | External scenario, diagram, checklist, observed trace and findings. Leave the target untouched. |
| harden | Baseline plus authorized source changes that make the target independently runnable and verifiable. |
| improve | Bounded baseline and candidate trials, evidence, recommendation and proposed diff. |

## Workflow

Follow [the interview and experiment flow](simulating-agent-skills-flow.mmd). Resume from the last evidenced gate.

1. Inventory the target, its dependencies, existing checks and owner decisions. Verify installation before invoking any skill. Source alone supports inspection and fixture design. Report missing runtime coverage.
2. Use [graph planning](references/graph-planning.md) to select a real task, expected outputs, branches and stop points. Freeze one scenario per path before handing out work.
3. Use [graph execution](references/graph-execution.md) to run the offline layer and the fresh-worker dialogue. The parent plays the user. Keep expected results private.
4. Apply [checklist verification](references/checklists.md) and [output validation](references/output-validation.md). Record the earliest divergence and preserve failures.
5. In harden mode use [target integration](references/hardening.md). In improve mode use [scoring and experiments](references/scoring.md). Repeat both layers after each candidate.
6. Return the evidence and recommendation. Stop at the user's authority boundary. See [protocol catalogue](references/protocol-catalogue.md) for design rationale and proposed research.

## Quick start

Run from this skill directory with Python 3.9+ and the standard library. These commands replay synthetic fixtures.

```sh
python -B scripts/simulating_skill_workflows.py assets/scenario.json
python -B scripts/simulating_skill_workflows.py assets/scenario.json --render
python -B scripts/simulating_skill_workflows.py assets/scenario.json --mmd assets/workflow.mmd --trace assets/trace.json --checklist assets/completed.md
```

## Evidence and comparisons

For defensible resume and completion use [evidence verification](references/evidence.md).
Keep the frozen [points policy](assets/policy.json) and [private judge sheet](assets/judge-template.json)
outside the worker folder. See [trial findings](references/validation-report.md) for demonstrated coverage.
Use the original commands for trace-only compatibility. Neither CLI launches target tools.

## Verification

Use the [role card](assets/role-card.md) and [run record](assets/run-record.md). Compare the [scenario](assets/scenario.json), [diagram](assets/workflow.mmd), [trace](assets/trace.json) and [completed checklist](assets/completed.md).

Run `python -B -m unittest discover -s tests` and follow [acceptance cases](references/acceptance-criteria.md).
A passing replay covers recorded events only. Report actual artifact checks, model trials, skipped work,
source changes and remaining human decisions separately. Never infer a live pass from a fixture.
