# Agent Orchestration & Multi-LLM Routing

A framework-agnostic execution and routing suite for AI agents. Combines structural execution topologies (deterministic state machines, DAG workflows, supervisor/worker loops, and parallel swarms) with multi-backend LLM task routing, governance sandboxing, and expert persona delegation.

---

## Skills

| Skill | Role | Description |
|---|---|---|
| [`orchestrating-agent-work`](.apm/skills/orchestrating-agent-work/SKILL.md) | Master Orchestrator | Interactive intake and execution planner for DAGs, supervisor/worker loops, and parallel swarms. Analyzes incoming tasks, determines topology, plans artifacts, and coordinates execution. |
| [`simulating-agent-skills`](.apm/skills/simulating-agent-skills/SKILL.md) | Guided skill rehearsal | Choose external or built-in checks, rehearse with fresh workers, verify file-bound receipts and compare versions using a frozen policy. See [trial results](.apm/skills/simulating-agent-skills/references/validation-report.md). |
| [`evaluating-agent-outcomes`](.apm/skills/evaluating-agent-outcomes/SKILL.md) | Shared Evaluator | Repository-independent findings for a work contract: criterion-level acceptance, validity gates, measured cost with unknowns, human-intervention classes, repair recurrence, profile-driven scoring (`scoring.py`), cost tiers and usage-ledger arithmetic (`accounting.py`), zero-token usage measurement (`usage_measure.py`), and specific lessons on an explicit repo-local store. Never grants authority. |
| [`cli-agent`](.apm/skills/cli-agent/SKILL.md) | Multi-LLM Router | Dispatches bounded tasks to six backends (`--cli claude\|codex\|copilot\|agy\|gemini\|llama`) via `run_agent.py`. Manages local llama-server setup, canonical model catalogs, project capability setup, and KV cache optimization. |
| [`managing-local-models`](.apm/skills/managing-local-models/SKILL.md) | Local Model Manager | Lists, hashes, downloads (pinned; excludes `*.py` for MLX), safely removes, switches, and chats with local GGUF/MLX models across `llama-server`, `splash`, and `mlx_lm.server`, with or without `cli-agent`. Aware of `secure-agent-host` (`running-agent-sandboxes`) and `using-digital-brain`. |
| [`agt-security`](.apm/skills/agt-security/SKILL.md) | Governance & Sandboxing | Microsoft Agent Governance Toolkit (AGT) sandbox validation, boundary verification, and HMAC key rotation. |
| [`maf-adapter`](.apm/skills/maf-adapter/SKILL.md) | Framework Adapter | Microsoft Agent Framework (MAF) manifest validation, adapter bindings, and local simulation harness. |

---

## Architecture & Execution Modes

### 1. Structural Orchestration (Loops & DAGs)
```
Learning loop (generic, no Sanctuary schema): work contract → retrieve lessons → `cli-agent` guarded dispatch (claim, cwd boundary, timeout, structured result) → `evaluating-agent-outcomes` findings → repair/accept → record lesson → apply and measure. See `orchestrating-agent-work/references/learning-loop.md`.

Task Trigger → orchestrating-agent-work
  ├── Topology: Directed Acyclic Graph (DAG)
  │     └── graph-manifest.json → graph_runner.py (isolated worktrees, receipts, rollback)
  └── Topology: Loop Pattern
        ├── Supervisor / Worker → agent_orchestrator.py (strategy packets, verification loop)
        └── Parallel Swarm → swarm_run.py (partitioned jobs, concurrent batching, merged results)
```

### 2. Multi-LLM Backend Routing
```
Mode A — Interactive Model Replacement (routing_proxy.py)
  Claude Code / Copilot / Agy / Codex → ANTHROPIC_BASE_URL=:4000
  → routing_proxy → llama-server :8089 (Gemma 4 12B)

Mode B — Task Delegation (run_agent.py — fast task router)
  Primary agent → run_agent.py cli=<backend>
  ├── cli=llama   → http://localhost:8089/v1/chat/completions  (direct, ~2s)
  ├── cli=copilot → GitHub Copilot CLI subprocess
  ├── cli=gemini  → Gemini CLI subprocess
  ├── cli=claude  → Claude CLI subprocess
  ├── cli=agy     → Antigravity CLI subprocess
  └── cli=codex   → Codex/OpenAI-compatible CLI subprocess
```

---

## 13 Expert Agent Personas (`.apm/agents/`)

Host sub-agents that also serve as persona templates passed to `run_agent.py`:

| Persona | Domain | Focus |
|---|---|---|
| [`architect-review`](.apm/agents/architect-review.md) | Architecture | C4/SOLID structural review, coupling, layer boundary compliance |
| [`compliance-reviewer`](.apm/agents/compliance-reviewer.md) | Governance | Repository conventions, coding standards, drift detection |
| [`critical-auditor`](.apm/agents/critical-auditor.md) | Adversarial | Failure-seeking audit of runtime contracts and assumptions |
| [`debate-synthesizer`](.apm/agents/debate-synthesizer.md) | Adversarial | Dialectical synthesis across conflicting agent proposals |
| [`output-validator`](.apm/agents/output-validator.md) | Safety | Output guardrail — hallucination, schema, and policy verification |
| [`performance-analyst`](.apm/agents/performance-analyst.md) | Performance | Bottleneck analysis — Big-O scaling, I/O amplification |
| [`pr-reviewer`](.apm/agents/pr-reviewer.md) | Code Quality | Pull request diff review — correctness, blast radius, ship/hold |
| [`red-team-reviewer`](.apm/agents/red-team-reviewer.md) | Adversarial | Exploit scenarios, privilege escalation, attack surface analysis |
| [`refactor-expert`](.apm/agents/refactor-expert.md) | Code Quality | Code smell taxonomy, refactoring safety, SOLID/DRY cleanup |
| [`security-auditor`](.apm/agents/security-auditor.md) | Security | OWASP vulnerability audit, risk severity classification |
| [`self-critic`](.apm/agents/self-critic.md) | Adversarial | Internal reflection loop — task-fit, completeness, blind spots |
| [`tdd-contract-reviewer`](.apm/agents/tdd-contract-reviewer.md) | Testing | Specification testability and Red-Green contract verification |
| [`test-writer`](.apm/agents/test-writer.md) | Testing | Test suite generation — happy paths, boundaries, edge cases |

---

## Directory Structure

```text
agent-orchestration/
├── .claude-plugin/              # Claude Code plugin manifest
├── .apm/hooks/                  # Lifecycle hooks (closure enforcement via closure_guard.py)
├── apm.yml                      # APM package metadata
├── requirements.in / .txt       # Standard library dependencies
├── README.md                    # This file
├── .apm/agents/                 # 13 host sub-agents & persona templates
├── references/                  # Plugin-wide acceptance criteria, fallback trees, evolution log
├── tests/                       # Plugin-level authoring and execution contract tests
└── .apm/skills/
    ├── orchestrating-agent-work/ # Unified DAG and loop orchestrator
    │   ├── SKILL.md             # Master router and execution planner
    │   ├── scripts/             # swarm_run.py, agent_orchestrator.py, graph_runner.py, etc.
    │   ├── assets/templates/    # Job, strategy packet, and retrospective templates
    │   └── references/          # Pattern guides, schemas, and architecture diagrams
    ├── simulating-agent-skills/ # Guided intake, DAG rehearsal, checklist and trace validation
    ├── evaluating-agent-outcomes/ # Shared evaluator: contracts, findings, gates, lessons
    ├── cli-agent/               # Multi-LLM task router, local llama-server, and model catalog
    │   ├── SKILL.md             # Central dispatcher across 6 CLI backends
    │   ├── scripts/             # run_agent.py, run_server.py, routing_proxy.py, kv_cache_orchestrator.py
    │   └── references/          # Backend dispatch guides, catalogs, setup guides
    ├── agt-security/            # Microsoft Agent Governance Toolkit (AGT) sandboxing & HMAC
    └── maf-adapter/             # Microsoft Agent Framework (MAF) adapter & test harness
```

---

## Testing & Verification

Hook interpreter (`closure_guard.py` Stop hook, needs PyYAML): hooks run `$APM_HOOK_PYTHON` when it is set, otherwise the first of `python3` or `python` on PATH. Each hook runs once, and a failing script is not re-run under a second interpreter. To pin an interpreter (for example a venv that has the dependencies installed), set `APM_HOOK_PYTHON` in the agent's settings `env` block, not in a shell profile.

```bash
# Plugin structure audit
python3 plugins/agent-extension-authoring/.apm/skills/authoring-plugins/scripts/audit_plugin_structure.py plugins/agent-orchestration

# Skill audits
python3 plugins/agent-extension-authoring/.apm/skills/authoring-skills/scripts/audit_skill.py plugins/agent-orchestration/.apm/skills/simulating-agent-skills --mode source
python3 plugins/agent-extension-authoring/.apm/skills/authoring-skills/scripts/audit_skill.py plugins/agent-orchestration/.apm/skills/orchestrating-agent-work --mode source
python3 plugins/agent-extension-authoring/.apm/skills/authoring-skills/scripts/audit_skill.py plugins/agent-orchestration/.apm/skills/cli-agent --mode source

# Sub-agent audits
python3 plugins/agent-extension-authoring/.apm/skills/authoring-subagents/scripts/audit_sub_agent.py plugins/agent-orchestration --all

# Unit tests
python3 -B -m unittest discover -s plugins/agent-orchestration/.apm/skills/simulating-agent-skills/tests
python3 -m pytest plugins/agent-orchestration/.apm/skills/cli-agent/scripts -v
```

## Consumers

Project Sanctuary consumes `orchestrating-agent-work`, `cli-agent` and `evaluating-agent-outcomes` through thin adapters (`evaluating-agent-work/scripts/eval_gate.py`, `sanctuary_adapter.py`). Interface changes need a compatibility shim or same-change caller updates, an `evolution-log.md` entry, and a global `apm update --global` with installed-file verification. `dispatch_guard.py` now lives in `cli-agent/scripts/` (a shim remains in `orchestrating-agent-work/scripts/`).

## Execution and accounting model (summary)
`orchestrating-agent-work/scripts/work_loop.py run` is the supported single-item loop: claim-first dispatch, atomic per-work-item budget admission, immutable attempt ids and artifacts, bounded lesson briefs, repair within budget. `cli-agent` enforces launch boundaries (process-group timeout with confirmed cleanup, claim tokens, readiness probes) and returns per-backend attempts with usage-or-null. `evaluating-agent-outcomes` owns the arithmetic (attempt ledger folding, budget validation/admission, claim-specific validity). See `orchestrating-agent-work/references/learning-loop.md` for what is enforced and what stays agent-supervised.
