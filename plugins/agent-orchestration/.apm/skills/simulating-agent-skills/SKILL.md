---
name: simulating-agent-skills
plugin: agent-orchestration
description: >-
  Guides an interview to simulate, harden or improve another agent skill. Use for offline skill rehearsals,
  simulated user Q&A with a fresh worker, workflow DAGs, executable checklist gates, output verification,
  or bounded game experiments comparing skill versions. For live task execution use the target skill.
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

Start with [guided intake](references/guided-intake.md). Ask only the first unanswered decision.
If the mode is unclear ask “Do you want to rehearse the skill unchanged, build safeguards into its source,
or compare improvements over repeated runs?” Recommend rehearsal for a first look.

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

## Verification

Use the [role card](assets/role-card.md) and [run record](assets/run-record.md). Compare the [scenario](assets/scenario.json), [diagram](assets/workflow.mmd), [trace](assets/trace.json) and [completed checklist](assets/completed.md).

Run `python -B -m unittest discover -s tests` and follow [acceptance cases](references/acceptance-criteria.md).
A passing replay covers recorded events only. Report actual artifact checks, model trials, skipped work,
source changes and remaining human decisions separately. Never infer a live pass from a fixture.
