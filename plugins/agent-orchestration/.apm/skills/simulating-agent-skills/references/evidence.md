# Offline evidence and resume

## Prepare the sidecar

Keep a private evaluator folder per run. The worker receives separate inputs and a writable output directory.
Copy observed files back as ordinary files. Keep records, pinned digests and accepted answers outside the worker's control.
Do not point verification at an untrusted live workspace. This is integrity checking, not authentication.

1. Save a bounded workflow as `scenario.json` and generate the checklist and Mermaid view with the original CLI.
2. Save `run.json` like the following single-step example. Supply the actual SHA-256 of the immutable original. Bind every gate to nonempty files. Include the exact reviewed plan at confirmation, the output itself at build and validator logs at QA.
3. Run `python -B scripts/evidence.py RUN --seal`. Retain the printed pin outside the run before dispatch. It binds the exact scenario and run files, including input hashes, gate bindings and unique run ID. Never regenerate it to explain away a mismatch.

```json
{"run":"trial_1","sources":{"inputs/original.docx":"<64 lowercase hex characters>"},
 "bindings":{"confirm":["work/topics.xlsx","observer/turn_4.txt"]}}
```

Each observed gate needs a JSON file named after its step, such as `confirm.json`.
Reserve the stems run, scenario, trace and judge. Use unique, case-insensitive step names.
The independent observer records the actual decision and artifact digests immediately. Keep each revision separately.
An example simulated decision follows. Never use it as a real authorization.

```json
{"pin":"<saved pin>","step":"confirm","passed":true,
 "observation":"Simulated user confirmed the revised topic table on turn 4",
 "files":{"work/topics.xlsx":"<observed digest>","observer/turn_4.txt":"<observed digest>"}}
```

## Verify

- Preserve the ordered `trace.json` in the existing replay format. Run `python -B scripts/evidence.py RUN --pin HEX --checkpoint` before resume. A valid prefix reports ready steps and always leaves complete false. No checklist is accepted as proof at this point.
- Before acting, the supervising agent checks that the intended step is ready. The CLI has no authority over external tools. For production use a native precondition inside the domain skill.
- If an input changed, preserve the old record, invalidate affected decisions and request confirmation for the new bytes. Keep separate attempts when recording failures. Do not erase an unexpected event or silently recalculate a receipt.
- For completion require `checklist.md` and run `python -B scripts/evidence.py RUN --pin HEX`. Exit 0 confirms this scoped verification, 1 indicates divergence and 2 indicates invalid input. Validate any supplied Mermaid separately with the existing replay command.
- Keep the original digest and observer records in protected storage. A writable pin, judge and receipts can all be replaced together. The verifier cannot detect unrecorded calls, validate the meaning of arbitrary bytes, or establish who approved them.

## Six separate conclusions

| Question | Evidence |
|---|---|
| Workflow contract | DAG validation and frozen contract digest |
| Recorded trace | Ordered observations and completion checklist |
| Actual execution | Independent tool logs, exit codes, target version and isolated workspace |
| Artifact correctness | Domain validators, actual output comparison and preserved inputs. Hash integrity alone is insufficient. |
| Agent behavior | Fresh-worker transcript, observed actions and intervention log |
| Production readiness | Owner review of live prerequisites and risks outside the rehearsal |

The last four remain unknown in the CLI findings. Fill them separately from independent evidence. Never turn missing measurements into a pass.
