# Build and check a checklist

From the skill root, use fresh UTF-8 output paths in an existing scratch folder. Replace the sample input with your frozen scenario. These examples use shell redirection with UTF-8 output.

```sh
python -B scripts/simulating_skill_workflows.py assets/scenario.json > scratch/checklist.md
python -B scripts/simulating_skill_workflows.py assets/scenario.json --render > scratch/workflow.mmd
python -B scripts/simulating_skill_workflows.py assets/scenario.json --mmd scratch/workflow.mmd --trace scratch/trace.json --checklist scratch/checklist.md
```

Inspect each exit code before continuing. Use a separate working copy per run. Leave row text, order and dependency layer numbers unchanged. Mark only the corresponding `[ ]` as `[x]` after independently checking its result. Keep commentary in the run record.

The observer creates a new JSON object containing the scenario ID and an ordered `events` array of actual step and result pairs. See [example trace](../assets/trace.json) and [completed example](../assets/completed.md). Never fill the trace from the expected list. Include failed attempts and unexpected operations. Record supporting evidence separately.

- Exit 0 means the requested operation succeeded. Rendering or planning alone gives no completion verdict.
- Exit 1 means a trace or checklist divergence. Preserve the failure before retrying. Check for missing, repeated, premature or extra actions and wrong observations.
- Exit 2 means invalid inputs, including a cycle, unknown predecessor, stale diagram or unreadable file. Resolve the contract problem before scoring.

For completion require all three flags together and separate output checks. Negative control: remove a checked row from a scratch copy. Replay must fail even with an otherwise correct trace.

For verified resume or release evidence use [receipt validation](evidence.md) as a separate check. Trace-only verification accepts labels and cannot validate file contents.
