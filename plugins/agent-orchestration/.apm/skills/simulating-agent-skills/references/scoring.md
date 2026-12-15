# Scoring, continuous improvement and game experiments

## Freeze the experiment

Record the failure, hypothesis, version hashes, trial budget, minimum useful gain, cost ceiling, stopping rule and independent evaluator in the [run record](../assets/run-record.md). Split representative cases by source family into development, validation and unseen final cases. Keep expected answers away from workers and optimizers. If data is sparse, label results exploratory.

## Compare versions

1. Run the baseline and one isolated candidate on identical inputs, tools and settings. Alternate run order and repeat variable trials. For each episode record trace verdict, artifact checks, mandatory failures, interventions, cost and latency. Preserve missing measurements as unknown.
2. Reject critical regressions, unauthorized actions, failed mandatory checks and missing required evidence regardless of score. Score optional criteria using fixed weights and explicit pass rules. Quality equals 100 times earned weight divided by applicable weight. If no weight applies, report unavailable. Never silently exclude failed trials.
3. Report successes over all attempts, hard failure counts, paired differences, range and cost separately. A gain from 80 to 95 with a skipped review fails. If noise obscures the agreed gain, report inconclusive.
4. Classify the earliest failure, change one instruction, safeguard or strategy and replay from clean state. Keep the simplest candidate meeting the threshold on validation. Stop at the budget, plateau or regression. Confirm the selected candidate once on held-out cases. Retire exposed cases from future tuning.
5. Present a reviewable diff with evidence and rollback. After approved release, curate redacted failures as new development cases. Start another bounded cycle only within scope. No automatic promotion or background scheduling.

For isolated instruction-only experiments, use an installed `improving-skills-in-lab` through its documented interface. Its locked loop targets SKILL.md. Keep script and reference changes in separate reviewed source work. Never change the evaluator to rescue a candidate.

## Optional game protocol

Define state as the observed workflow position, available artifacts, unresolved requirements and remaining budget. Legal moves are the permitted ready actions. The simulated user or fixture environment reveals the next observation. End at verified completion, required handoff, illegal action or budget exhaustion.

For example, compare asking for a missing scope decision immediately versus inspecting an allowed local inventory first. Award intermediate feedback for resolving uncertainty with evidence. Penalize unnecessary turns. Neither choice may skip mandatory confirmation. Score the final artifact independently. Aggregate held-out episode results by version.

Compare a fixed rule, simple search and any proposed policy under equal budgets. Investigate surprising moves with counterexamples and independent replay. Reward hacking, leakage or weaker safety ends the experiment. A learned PyTorch policy would require a separately approved training environment and locked dependencies. This skill supplies the experiment procedure and trace checks only.
