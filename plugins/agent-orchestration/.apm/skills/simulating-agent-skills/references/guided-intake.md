# Guided intake and configuration

Run the interview in the main conversation. Ask one question at a time, using the user's language.
Inspect supplied paths, existing tests and previous run records before asking. Skip questions already answered.
After each decision explain its effect on the proposed configuration. Offer a recommendation and let the user revise it.
Never assume that access to a target grants permission to edit it.

## 1. Choose the target and goal

“Which skill would you like to test or improve? Give me its name, source folder or an example invocation.”

Resolve ambiguous copies. Identify the source revision, installed version, dependencies, invocation and approval boundaries.
Summarize what the skill does and ask “What goes wrong today, or what should improve?”
Offer concrete outcomes from the inspected workflow, such as fewer missed requirements, safer resume,
more accurate output, fewer questions or lower cost. Ask for one representative task and one unacceptable failure.

## 2. Choose where changes belong

“Should I test the current skill unchanged, add safeguards to its source, or compare alternative versions first?”

| Recommendation | Use when | What changes |
|---|---|---|
| External rehearsal (sidecar), default | First trial, read-only skill, private data, uncertain benefit | A separate run folder with inputs, scenario, checklist, receipts and findings. No target edits. |
| Built-in hardening | A rule must hold on every real run and the user authorizes source edits | Add the smallest native gate, linked guidance and offline checks to the source. |
| Hybrid | Repeated use with consequential gates and evolving experiments | Keep enforcement and a smoke test in the skill. Keep evaluation data, transcripts, scores and search outside it. |

Mode and placement are separate. Start in simulate mode for an external baseline. Improve mode compares isolated variants.
Harden mode applies authorized changes to the target source. Ask before expanding a rehearsal into source changes.
Never promote a candidate or install a target automatically.

## 3. Select only useful methods

“Here are the checks I recommend for this skill. Which should we include?” Present a short tailored selection.

| Signal | Recommend | What the user gets |
|---|---|---|
| Dependencies, decisions, retries, approval or resume | Graph planning and deterministic preconditions | A diagram, explicit paths, evidence bindings and ready steps |
| A stable transformation or verifiable file | Deterministic checks first | Structural, functional, preservation and negative tests |
| User decisions or ambiguous guidance | Two-phase simulation | Offline checks followed by a fresh worker talking to a simulated user |
| Repeated tasks with reference outcomes | Controlled comparison | Paired trials and a report against a frozen baseline |
| Several legal strategies under observable rules | Bounded game or search | Compare a fixed strategy and alternatives under the same budget |
| Reliable state, legal moves, rewards, baselines and unseen tests | Reinforcement learning feasibility review only | A research proposal with stop conditions and missing prerequisites |

For a simple transformation, recommend a short sequence and validators. Avoid creating an elaborate graph.
If someone asks for learning, clarify whether they mean revising the skill, searching action sequences or training a policy.
Explain why a deterministic failure belongs in code. No training or dependency installation occurs during intake.

## 4. Ask about evidence and data when applicable

“What would prove this worked? Do you have example requests, original inputs and accepted outputs?”
For repeated comparisons ask “Where are your development or training, validation and held-out test sets?
Are they already separated, and which locations can the evaluator read?”

- Record approved local paths or opaque dataset IDs, ownership, consent, version, case count and family key in the private run record. Avoid copying sensitive examples into a skill or chat.
- If unsplit, propose grouping by original document, template or customer before assigning partitions. Keep near duplicates together. Confirm the proposed split before using scarce test cases. Never move originals.
- If no examples exist, start with synthetic smoke and failure cases. Do not infer generalization. Ask which domain validators can run without a live service.
- For paired examples follow [dataset preparation](datasets.md). For an interview-only test use role facts and observable behavior instead of invented gold files.

## 5. Set boundaries and present the proposal

Ask about unresolved owner-only actions, permitted writes, resources, trial count and cost ceiling.
Propose the exact first task, baseline, target paths, protected gates, chosen methods, evidence and stopping rule.
Use the [configuration sheet](../assets/configuration.md). Show what will remain untouched and what cannot be measured.
If an unresolved choice affects authority, private data or paid work, wait for that decision. Otherwise proceed within scope.

Example after inspecting a form editor

> I recommend testing the current skill in a separate folder first. I can compare saved forms with approved examples,
> then try a revised workflow on the same requests. Which folders contain the original forms, requests and approved results?

## 6. Guide each checkpoint

At each gate show what passed, the evidence still missing, and the next safe action. Offer a smaller case if blocked.
On resume verify the frozen run and receipts before using old work. If a reviewed input changed, request a new decision.
At close show the earliest failure, proposed fix, affected files and rollback. Ask whether to keep the sidecar,
prepare a source patch or stop when that decision has not already been made.
