# Reconcile policy and implementation

## Contents

[Constraints](#constraints) · [Discovery interview](#discovery-interview) · [Quick start](#quick-start) · [Workflow](#workflow) · [Verification](#verification)

## Constraints

Never treat a declaration, test plan or code path as proof of production behavior. No live data is needed. Keep recommendations pending.

## Discovery interview

Skip this interview for simple factual questions—run `scripts/query_ontology.py` immediately. For complex investigations, ask one question at a time, skipping anything already answered by the prompt, manifest or prior decisions:

1. What question, decision or modernization objective is being investigated?
2. Which ontology areas, systems, processes or organizational boundaries are in scope?
3. Which competency questions apply?
4. Are we examining policy, procedure, reported behavior, implemented logic or directly observed runtime behavior?
5. What evidence is available, and what evidence is missing?
6. What depth of investigation is required?
7. What output is needed (evidence-backed answer, business-rule inventory, workflow reconstruction, dependency map, discrepancy report or modernization assessment)?

If the user is unsure what to ask, suggest candidate questions from the existing ontology without silently expanding the approved scope. Stay read-only on authoritative facts.

## Quick start

Run these commands from the `querying-ontologies` skill directory (`scripts/modernization.py`; shared core modules resolve automatically from sibling `../building-ontologies/scripts/`). Do not load `building-ontologies/SKILL.md` merely to run a utility. Use [operational-discovery.md](../operational-discovery.md). Reuse the area, jurisdiction, dates and release. For an annotated area the command retrieves evidence before comparing it. Omit --trace for a full review.

```sh
python3 scripts/modernization.py "$area" --trace "$source_id" --markdown
```

## Workflow

1. Frame a counterexample with one actor, trigger and starting state. Record what legislation requires, procedures instruct, staff believe, code implements and independent observation demonstrates. Keep missing layers unknown.
2. For each entry follow configuration, calls, alternate branches, shared logic, writes and constraints. Seek positive evidence that the event reaches the write. Mark unresolved dependencies. A missing check in one file is insufficient.
3. Inspect coverage and stale citations before comparing matched scopes. Trace forward from policy or backward from code. For a revised release supply --previous with the earlier report. Keep both reports outside legacy publication directories.
4. State the conditional finding, path-specific citations, confidence rationale and next discriminating question. Separate current characterization from proposed Given/When/Then behavior. Require owner disposition before assigning requirements.

## Verification

Confirm every claimed transition has evidence and every unsupported conclusion remains open. If a report is requested, carry the reviewed revision and intended audience into publication. Never distribute automatically.
