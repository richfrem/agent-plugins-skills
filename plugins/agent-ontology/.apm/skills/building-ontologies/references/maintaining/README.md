# Maintain a knowledge area

## Contents

[Constraints](#constraints) · [Quick start](#quick-start) · [Workflow](#workflow) · [Verification](#verification)

For a full update, follow [full-cycle.md](../full-cycle.md). This page covers single changes.

## Constraints

Start with detection only. Never infer an expert decision, overwrite an override, drop dissent or mark a baseline current before a completed refresh.

## Quick start

Run these commands from the building-ontologies directory. Use the current manifest. For a known change compare the incoming revision first. For unknown changes start with status alone.

```sh
python3 scripts/workspace.py status --manifest "$manifest"
python3 scripts/workspace.py check-revision --manifest "$manifest" --source-id "$source_id" --new-revision "$revision"
```

## Workflow

1. Separate a source change from a request to render existing data. If “update” is ambiguous, clarify the area and intended change before writing.
2. Use only the relevant core guide. Choose refreshing-knowledge for source changes, correcting-knowledge for disputed facts, managing-aliases for synonyms or user-refinements for recorded overrides. Check direct dependents, downstream claims and unresolved citations.
3. Agree on affected scope. Re-extract changed passages, retain prior IDs and record revisions and supersession. Reconcile differences with the owner. Apply only explicit decisions through the existing review process. Keep unresolved differences visible.
4. After an authorized merge run the existing workflow gate finalize on the same manifest. Recheck stale references and discovery annotations separately. Rebuilds alone do not refresh evidence.

## Verification

Repeat the original question and confirm both the effective answer and its history. Verify active overrides still apply, unrelated records are unchanged and changed claims are flagged until reviewed. Report any remaining conflicts.
