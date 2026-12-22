# Rehearsal scenarios for building-ontologies

Maintainer-only material, kept outside `.apm/` so it is never installed with the skill. How to run a rehearsal is described in the skill's `references/simulation-rehearsals.md`.

| File | Purpose | May the worker see it? |
|---|---|---|
| `inputs/` | Synthetic source files | Yes |
| `role-card.md` | Worker brief, private user notes, observer notes | **Worker brief section only** |
| `scenario.json` | Frozen step contract | No |
| `run.json` | Input hashes and the evidence each step needs | No |
| `workflow.mmd`, `checklist.md` | Generated from `scenario.json`; do not edit | No |
| `fixture/trace.json` | Matches the contract, to test the replay tool | No |
| `policy.json` (this folder) | Frozen scoring policy for paired trials | No |

`claim-review-planted-faults/` is a different kind of rehearsal: a single-worker drill with `inputs/` (may be seen), `answer-key.json` (private) and `score_review.py`. It has no step contract.

`fixture/trace.json` was written from the contract. **It is not a rehearsal result** and says nothing about how an agent behaves. Save observed traces in a private run folder, not here.

Everything here is invented. Check that the scenarios and generated files still agree:

```bash
python3 -m pytest plugins/agent-ontology/tests/simulations -q
```

If you change a scenario, regenerate its diagram and checklist with `simulating-agent-skills`' `scripts/simulating_skill_workflows.py`, and update the input hashes in `run.json`. Never change one to make a failed rehearsal pass.
