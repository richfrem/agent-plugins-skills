# Agent Skill Protocol Patterns

**Status:** Architecture catalogue with partial implementation and offline validation
**Scope:** Reusable agent skills, execution harnesses, evaluation harnesses, and skill optimization
**Reference implementation:** `plugins/sp-migration/.apm/skills/sp-converting-manuals/`
**Related experimental design:** Adobe Forms Modification Skill Optimization and Move 37-inspired skill learning

## Contents

- [Current implementation](#execution-guide-for-this-implementation)
- [Overview](#purpose-and-distinction)
- [Execution](#pattern-a-guided-stage-gated-skill-execution-protocol)
- [Optimization](#pattern-b-evidence-driven-skill-optimization-protocol)
- [Lifecycle](#pattern-c-closed-loop-governed-skill-lifecycle-protocol)
- [Choosing a pattern](#how-to-use-these-patterns-elsewhere)
- [Provenance](#source-and-provenance)


## Execution guide for this implementation

**Implemented** — Pattern A supports [bounded graph planning](graph-planning.md) and [receipt checks](evidence.md). Pattern B supports [scoring and comparison](scoring.md). Pattern C links private evidence to human review. The original catalogue below describes the wider design and its historical evidence.
**Validated** — see [observed trials](validation-report.md). **Experimental** — supervised game search. **Proposed** — learned policies and automatic lifecycle integration.

## Purpose and distinction

This catalogue describes **two complementary patterns** and their **combined pattern**:

1. **Pattern A: Guided, Stage-Gated Skill Execution Protocol.** Make an agent skill reliably executable through interactive orchestration, graph-defined workflow, persisted state, checklists, deterministic verification, non-deterministic simulation, and human approval gates.
2. **Pattern B: Evidence-Driven Skill Optimization Protocol.** Improve the skill itself through versioned scenarios, objective evaluation, action/episode/skill-level scoring, candidate experiments, regression gates, and optionally game-based policy learning.
3. **Pattern C: Closed-Loop, Governed Skill Lifecycle Protocol.** Combine A and B so real executions generate structured evidence, the optimization harness proposes and tests changes, and only reviewed, regression-safe skill versions are promoted.

**Terminology:** These are *architecture/protocol patterns*, not claims of a published standard or implemented reinforcement learning. Pattern A is evidenced by the supplied `sp-converting-manuals` bundle. Patterns B and C are design proposals derived from the Adobe Forms and Move 37 discussions, not demonstrated implementations.

## Pattern catalogue at a glance

| Dimension | A. Guided execution | B. Skill optimization | C. Governed lifecycle |
|---|---|---|---|
| Primary question | Did the agent execute the skill correctly? | Does a candidate skill perform better? | Can the skill improve safely over time? |
| Unit of work | One user-requested run | One experiment across scenarios | Repeated runs, experiments, and releases |
| Orchestration | Interactive runbook and stage graph | Evaluation and experiment scheduler | Production execution plus isolated optimization |
| Evidence | Ledgers, receipts, checklists, test results | Scores, traces, regressions, candidate diffs | Provenance linking run to experiment to approved release |
| Gates | Required stages, human confirmation, deterministic pass/fail | Critical defects, held-out tests, acceptance criteria | Both, plus release approval and rollback |
| Learning | None required | Skill artifact search; optional learned policy | Controlled feedback loop, not automatic self-modification |
| Maturity | Concrete reference implementation | Proposed research/implementation | Proposed integrated architecture |

---

# Pattern A: Guided, Stage-Gated Skill Execution Protocol

## Value in practice

Use **simulate** to discover where a workflow can go wrong and **harden** to enforce its gates. A user who revises the topic list should see the new plan before any build. The graph makes that dependency visible and the evidence shows whether the worker respected it. The process can loop. Each replay covers one bounded path.

## A. Stage-gated execution

```mermaid
flowchart TD
  I[User request] --> R{Existing run?}
  R -->|Yes| L[Load ledger and resume]
  R -->|No| Q[Interactive intake]
  Q --> P[Plan dependency graph]
  L --> P
  P --> G{Prerequisites and approval met?}
  G -->|No| H[Clarify or await human approval]
  H --> G
  G -->|Yes| E[Execute supported skill operation]
  E --> V[Deterministic validation and evidence]
  V -->|Fail| F[Record failure, recover or retry]
  F --> G
  V -->|Pass| N{More stages?}
  N -->|Yes| G
  N -->|No| C[Reconcile receipts and close]
```

## Intent

Wrap a domain skill in a **persistent, interactive, verifiable execution protocol**. The agent can ask targeted questions, resume work, delegate to existing skills/tools, and recover from failure, but cannot silently skip mandatory gates or claim success without evidence.

## Forces addressed

- A Markdown checklist alone does not prove an action occurred.
- Multi-stage work spans user decisions, external services, retries, and sessions.
- Some steps are deterministic; others require interpretation or human judgement.
- Production writes and authentication may be restricted to an owner.
- A new agent or subagent should follow the same protocol without prior chat memory.

## Roles and components

- **Domain skill:** `SKILL.md`, scripts, references, templates, dependencies.
- **Interactive orchestrator:** intake, targeted clarification, resume, recap-before-act, skill/tool selection.
- **Workflow graph:** explicit stages, transitions, prerequisites, retry/recovery edges, optional branches.
- **State ledger:** durable structured status, input/output paths, evidence references, decision history.
- **Checklist contract:** human-readable stage completion criteria mirrored by machine-verifiable gates.
- **Validation layer:** deterministic scripts, dry-run checks, artifact comparisons, and independent acceptance tests.
- **Simulation layer:** offline deterministic tests, end-to-end dry-run, fresh-agent/non-deterministic Q&A scenarios.
- **Human approval boundary:** explicit confirmation before consequential external changes.

## Protocol

1. **Discover/resume:** Load the skill, existing state, artifacts, and previous decisions. Ask only for missing information.
2. **Interpret and plan:** Resolve user intent; construct a stage graph with dependencies and completion criteria.
3. **Gate each stage:** Check prerequisites; execute approved tools; record outputs, validation evidence, and decisions.
4. **Simulate before mutation:** Run deterministic tests and dry-run operations. Use agent/Q&A simulations to test ambiguous instructions and process adherence.
5. **Pause at human gates:** Present a concise recap, proposed action, and consequences; record approval or revision.
6. **Execute and verify:** Perform allowed action, verify actual outcome, and reconcile state with receipts.
7. **Recover/resume:** Failed gates remain failed; preserve diagnostics and retry safely from the earliest valid stage.
8. **Close:** Require all applicable gates to pass, report exceptions, and archive a traceable evidence bundle.

### Example machine-readable stage record

```json
{
  "run_id": "run-001",
  "stage_id": "publish-verify",
  "status": "blocked",
  "prerequisites": ["build-qa:passed", "publish-dry-run:passed"],
  "evidence": ["publish-plan.json"],
  "missing_evidence": ["online.json"],
  "approval": {"required": true, "state": "pending"},
  "retry_count": 0
}
```

A stage can be `pending`, `running`, `blocked`, `passed`, `failed`, or `skipped-with-reason`; never infer `passed` from a narrative assertion.

## Concrete evidence from `sp-converting-manuals`

The filenames below belong to the external manuals skill. Its runbooks and diagram are in its references folder and the checklist template is in its assets folder.

The supplied 19-file skill bundle demonstrates much of Pattern A:

| Capability | Reference artifact | Observed behavior |
|---|---|---|
| Interactive orchestration | `guided-runbook.md` | Resume from existing ledgers, ask four missing inputs, recap before action, three-file pilot |
| Workflow graph | `manuals-workflow.mmd` | Inventory → triage → link remediation → topic confirmation → build/QA → stage/upload/verify → optional agent wiring |
| Checklists | `division-checklist-template.md` | Five-phase completion checklist |
| Persistent state | `scripts/manual_ledger.py`; CSV/JSON templates | Classification, conversion and upload statuses, dry-run mark, summary |
| Deterministic gates | `scripts/check_manual_process.py`; `scripts/batch_verify_manuals.py` | Reject incomplete ledgers/checklists/receipts; verify staged upload results |
| Deterministic simulation | `scripts/test_sp_converting_manuals.py` | `pytest` tests of classification, non-mutation, receipt and gate behavior |
| End-to-end dry run | `simulation-and-testing.md` | `sim-reupload` tests conversion/publish path without tenant writes |
| Fresh-agent simulation | `simulation-and-testing.md` | Subagent with only skill/reference context must respect owner-auth gates |
| Human authorization | `SKILL.md`, `guided-runbook.md` | User confirms `topics.xlsx`; owner executes live SharePoint/Copilot Studio operations |
| Acceptance contract | `acceptance-criteria.md` | Explicit zero-broken-link, zero-unchecked-item, receipt, and tenant-write constraints |
| Trigger/behavior evals | `evals/evals.json`, `evals/task-success.json` | Positive/negative skill routing and expected task behavior |

**Boundary of evidence:** The bundle defines a fresh-subagent simulation protocol and Teams Q&A checks; it does **not** establish that a full stochastic multi-turn agent evaluation platform, learned policy, or automatic optimization loop is implemented. The workflow diagram is a directed process graph, not evidence of a general-purpose graph planner. Treat graph planning as an extension: represent dependencies and conditional edges explicitly, then test that the executor follows them.

## Pattern A acceptance tests

- A resumed run does not ask for already-recorded inputs.
- A missing receipt or unchecked required checklist item blocks closure.
- Dry runs produce no external mutation.
- An ambiguous or conflicting request triggers clarification rather than fabricated completion.
- Fresh agents follow the same gates and owner-authorization boundaries.
- Failed steps can be retried without corrupting source artifacts or ledger state.

---

# Pattern B: Evidence-Driven Skill Optimization Protocol

## Value in practice

Use **improve** when you can compare alternatives on the same tasks. This separates a lucky run from a change worth keeping. For example, a shorter interview that misses a mandatory review loses even if it saves ten turns. Return to development cases after rejection and reserve fresh unseen cases for final confirmation.

## B. Skill optimization

```mermaid
flowchart TD
  B[Freeze baseline skill, dataset and evaluator] --> T[Run deterministic tests]
  T --> S[Multi-turn simulation and artifact evaluation]
  S --> D[Score, trace and diagnose]
  D --> X[Propose isolated candidate]
  X --> R[Re-run deterministic and regression tests]
  R --> H[Held-out comparison]
  H --> G{Hard gates pass and generalize?}
  G -->|No| J[Reject and record evidence]
  G -->|Yes| A[Request human approval]
  A -->|Approved| P[Versioned release]
  A -->|Not approved| J
  J --> D
```

## Intent

Treat a skill as a **versioned, testable software artifact**. Run controlled scenarios, score outcomes, identify failure causes, propose isolated changes to instructions/scripts/workflows, and retain only improvements that generalize and pass hard gates.

## Roles and components

- **Skill under test:** the real skill and its dependencies, not a simplified mock.
- **Scenario corpus:** original artifact, user requirements, expected changes, constraints, provenance; split training/validation/held-out tests.
- **Execution harness:** Pattern A, reused to collect traces and enforce gates.
- **Independent evaluator:** deterministic structural/functional tests, visual comparisons, requirements checks, process compliance, and carefully bounded LLM judging.
- **Scoring/reward service:** shared policy for action rewards, final artifact scores, hard failures, and skill-level metrics.
- **Experiment manager:** baseline/candidate isolation, seeds/configuration, versioned datasets, repeatable runs.
- **Optimizer:** root-cause classification and candidate changes to `SKILL.md`, scripts, references, tool choice, or strategies.
- **Optional game/RL research component:** bounded states/actions, environment rewards, rule-based baseline, then PyTorch policy only if justified.

## Two different optimization targets

**Artifact-level optimization:** Evaluate candidate changes to a skill's instructions, scripts, and validation rules. This is search/black-box optimization; it is **not** model-weight reinforcement learning.

**Policy-level optimization:** Learn an action-selection policy over a bounded state/action environment, potentially with PyTorch and genuine reinforcement learning. It may recommend operations executed by the same deterministic scripts. Neither approach should silently alter production artifacts.

## Scoring contract

Illustrative 100-point quality model (versioned and adjustable):

| Dimension | Points |
|---|---:|
| Requirements satisfied | 30 |
| Structural correctness | 20 |
| Functional correctness | 20 |
| Visual/layout quality | 15 |
| Preservation of existing functionality | 10 |
| Execution efficiency | 5 |
| **Total** | **100** |

**Hard failures override numerical scores:** invalid XFA/PDF, broken required calculation, unmet mandatory requirement, corrupted binding, destructive change, or skipped mandatory workflow stage. A score of 95/100 is not a pass if a critical defect exists.

Maintain **three distinct measures**:

1. **Action reward:** Feedback for a legal operation and resulting state. Intermediate reward is not proof of success.
2. **Episode quality:** Independently assessed final artifact and process compliance for one scenario.
3. **Skill-version performance:** Aggregate success, failure, score distribution, regressions, cost, and generalization over a fixed dataset.

Candidate improvement can be expressed as `candidate metric − baseline metric`, but acceptance must also satisfy critical-failure, regression, and held-out gates.

## Optimization protocol

1. Freeze skill, dataset, evaluator, and scoring-policy versions.
2. Establish baseline results on representative scenarios.
3. Execute deterministic tests first; fail closed on structural/functional defects.
4. Run real multi-turn agent simulations (ambiguity, conflict, changing requirements, recovery).
5. Capture prompts, tool calls, states, artifacts, evaluator evidence, timing, and cost.
6. Diagnose failures; prefer deterministic script fixes over prompt edits when appropriate.
7. Generate one or more targeted candidate changes in isolated worktrees/sandboxes.
8. Re-run deterministic tests, simulations, and regression cases under comparable conditions.
9. Evaluate on held-out scenarios without leaking expected answers to the optimizer.
10. Accept candidates only when objective gates pass and improvements generalize; record rejected candidates.
11. Request human review before promotion; preserve rollback to previous skill version.

## Move 37-inspired extension

Use a bounded Adobe XFA proof of concept rather than assuming Go-style self-play transfers directly:

- **State:** form structure, requirements, bindings, layout, history, validation state.
- **Legal actions:** approved add/rename/update/bind/layout/validate/undo operations implemented by existing scripts.
- **Environment:** `reset`, `step`, `observe`, `get_valid_actions`, `evaluate`; operate on disposable copies.
- **Terminal conditions:** all mandatory gates pass; unrecoverable defect; time/action budget exhausted.
- **Baselines:** random legal-action, rule-based, existing skill, historical replay.
- **Experiment:** compare imitation learning, search/planning, and optionally PyTorch RL on held-out forms.
- **Safety:** action masking, hard gates, protected evaluation criteria, no arbitrary code execution, no automatic production promotion.

The novelty criterion is **a previously unprogrammed strategy that improves validated performance on unseen forms**, not novelty for its own sake.

## Pattern B acceptance tests

- Scores have traceable evidence and versioned evaluation policies.
- Identical failures are not scored differently because the agent describes them differently.
- Candidate improvements are tested on unchanged held-out scenarios.
- Higher reward without better artifact quality is detected as reward hacking.
- Any critical regression rejects a candidate despite a higher mean score.
- Repeated trials separate stochastic variance from real improvement.
- RL adoption is rejected or deferred if simpler baselines perform as well or better.

---

# Pattern C: Closed-Loop, Governed Skill Lifecycle Protocol

## Value in practice

Combine all three modes when a released skill will evolve. A sanitized failure becomes a regression case, an isolated candidate is tested, and the owner decides whether to release it. Keep the last approved version available for rollback. A successful rehearsal alone grants no authority to deploy.

## C. Combined execution and optimization lifecycle

```mermaid
flowchart LR
  U[User] --> E[Execution harness]
  K[Approved domain skill] --> E
  E --> V[Independent validation]
  V --> O[Evidence store]
  O --> D[Curated scenario dataset]
  D --> X[Optimization harness]
  K --> X
  X --> C[Candidate skill or policy]
  C --> T[Deterministic, simulation and held-out tests]
  T --> A{Human release approval}
  A -->|Approved| K
  A -->|Rejected| X
  E --> H[Human gates for consequential actions]
```

## Intent

Unify **reliable execution** and **controlled optimization** into one lifecycle without conflating the production executor, evaluator, and optimizer.

## Architectural separation

1. **Domain skill:** instructions, tools, scripts, references, templates.
2. **Execution harness (Pattern A):** graph/state, interactive Q&A, checklists, deterministic gates, human approvals, evidence receipts.
3. **Optimization harness (Pattern B):** datasets, simulation, independent evaluation, rewards, candidate experiments, regression testing.
4. **Experimental policy learner (optional):** learns legal action selection, but cannot bypass the execution harness.
5. **Release controller:** versioning, approval, provenance, rollback, and monitoring.

## Combined lifecycle

1. **Execute:** Run an approved skill version under Pattern A.
2. **Observe:** Store sanitized execution traces, outcomes, failure reasons, and artifact references.
3. **Curate:** Select consented/approved scenarios; protect sensitive form content; label synthetic examples.
4. **Evaluate:** Reproduce failures and score with independent deterministic and non-deterministic tests.
5. **Improve:** Propose a focused skill or policy candidate in isolation.
6. **Challenge:** Compare candidate and baseline on the same validation and held-out cases.
7. **Approve:** Human reviews evidence, residual risks, and compatibility.
8. **Release:** Promote versioned skill with rollback capability.
9. **Monitor:** Compare subsequent production evidence against the approved baseline and repeat only when justified.

## Shared data contract

Use stable identifiers and version references to join the two patterns:

```json
{
  "run_id": "run-001",
  "scenario_id": "xfa-add-field-001",
  "skill_version": "1.2.0",
  "workflow_version": "1",
  "evaluation_policy_version": "1",
  "dataset_partition": "held-out",
  "stages": [{"id": "validate", "status": "passed", "evidence_uri": "reports/validate.json"}],
  "quality": {"score": 92, "hard_failures": [], "success": true},
  "experiment_id": "exp-017",
  "candidate_version": "1.3.0-rc1",
  "promotion": "pending-human-approval"
}
```

Persist actual evidence and hashes separately; the example is a schema illustration, not an observed result. Keep private forms and tenant data in approved storage, with access controls and retention rules.

## Required boundaries

- **No evaluation leakage:** held-out expected answers are unavailable to the optimizer and scenario generator.
- **No silent gate changes:** scoring and acceptance policy changes are reviewed and versioned.
- **No self-certification:** independent evaluator checks actual artifacts and process evidence.
- **No unsafe autonomous promotion:** production changes require explicit human approval.
- **No conflation of scores:** action reward, artifact quality, and skill improvement remain distinct.
- **No synthetic-as-real data:** simulated requests and reconstructed action sequences are labeled.
- **No unnecessary framework duplication:** reuse existing repository scripts and harnesses.

## Suggested implementation roadmap

| Step | Deliverable | Gate |
|---|---|---|
| 0 | Inventory existing skill, tests, datasets, workflow state, and tools | Reuse/gap assessment reviewed |
| 1 | Normalize Pattern A stage/state/evidence contracts | Missing mandatory evidence blocks completion |
| 2 | Deterministic test harness and baseline scenarios | Repeatable positive and negative tests |
| 3 | Multi-turn agent simulation and independent evaluation | Traceable expected vs. observed results |
| 4 | Shared scoring and experiment persistence | Scores reproducible; hard failures override |
| 5 | Candidate skill optimization and held-out regression | No critical regression; measured improvement |
| 6 | Optional Move 37 bounded game/RL experiment | Beats or justifies cost relative to baselines |
| 7 | Human-controlled promotion and monitoring | Approval, provenance, rollback tested |

---

# How to use these patterns elsewhere

**Apply Pattern A** when an agent skill spans multiple dependent steps, human choices, external mutations, or audit requirements. Examples: SharePoint manual conversion, document migration, infrastructure deployment, form modification.

**Apply Pattern B** when a skill is executed repeatedly and correctness can be evaluated on representative scenarios. Examples: Adobe XFA modifications, document extraction, conversion quality, agent grounding and citation behavior.

**Apply Pattern C** when the same skill needs both dependable production execution and systematic, evidence-backed improvement. Start with A and deterministic evaluation before adding optimization; introduce learned policies only if a bounded experiment demonstrates value.

## Recommended repository placement

Keep these as **shared architecture patterns**, not copied into each `SKILL.md`:

```text
docs/architecture/patterns/agent-skills/
  README.md
  guided-stage-gated-execution.md
  evidence-driven-skill-optimization.md
  governed-skill-lifecycle.md
  diagrams/
    guided-execution.mmd
    skill-optimization.mmd
    governed-lifecycle.mmd
```

Each skill can reference the applicable pattern and retain domain-specific procedures in its own references, assets, and scripts. If the repository already has an architecture-pattern catalogue, integrate there instead of creating a parallel hierarchy.

## Source and provenance

- **Supplied reference bundle:** `sp-converting-manuals.md`, generated 2026-12-14, containing 19 skill files including `SKILL.md`, `guided-runbook.md`, `manuals-workflow.mmd`, `simulation-and-testing.md`, ledgers, tests, and acceptance criteria.
- **User-provided design context:** Adobe Forms Modification Skill Optimization prompt; Move 37 game/RL research prompt; unified scoring/reward amendment from this conversation.
- **Evidence classification:** Pattern A is a documented reference implementation; Patterns B and C are architectural proposals requiring repository inspection, implementation, and validation.
