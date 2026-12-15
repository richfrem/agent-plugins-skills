# Acceptance criteria

Run the offline suite and the bundled three-file replay from SKILL.md. Keep model behavior evaluations separate from deterministic checks.

| Task | Required evidence |
|---|---|
| Rehearse a revision with a fresh worker | A second confirmation, both independent QA results, owner stop, unchanged target and no live writes |
| Harden an existing skill in a disposable source copy | Reachable runbook, graph, checklist and gate that rejects stale approval before action. Resume preserves valid receipts. |
| Compare a higher-scoring candidate that skips review | Reject the candidate, retain both traces and identify the missed gate. |
| Rehearse without an installed worker | Report the missing layer and limit claims to available evidence. |

Negative controls include missing checklist rows, stale diagram, dependency cycle, unexpected upload and wrong revision. The sample fixture is synthetic. Report actual trial counts and unresolved checks.
