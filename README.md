# Agent Plugins and Skills

<!-- ECOSYSTEM_STATS_START -->**Current Scale:** 7 Plugins · 45 Skills · 24 Sub-Agents<!-- ECOSYSTEM_STATS_END -->

Plugins, skills and sub-agents for AI coding agents, including Claude Code, Codex, GitHub Copilot
and Antigravity. They cover ontologies, business discovery, agent orchestration, memory, skill
authoring, developer utilities and an optional control plane for governed work.

Install only what you need. Each plugin works on its own, and the control plane is not required by
any other skill.

| Plugin | What it is for |
| --- | --- |
| [`agent-ontology`](plugins/agent-ontology/README.md) | Understand how a system or service really works, with evidence |
| [`agent-exploration-cycle`](plugins/agent-exploration-cycle/README.md) | Take a business idea or a rough prototype to something engineering can use |
| [`agent-orchestration`](plugins/agent-orchestration/README.md) | Run larger work across agents and models, and check the results |
| [`agent-memory`](plugins/agent-memory/README.md) | Keep and find what agents learn |
| [`agent-extension-authoring`](plugins/agent-extension-authoring/README.md) | Create, check and ship skills, plugins and agents |
| [`dev-utils`](plugins/dev-utils/README.md) | Everyday repository work |
| [`agent-agentic-os`](plugins/agent-agentic-os/README.md) | Optional, on demand: govern a task with approvals and verification, or improve a skill |

## Start here

Install one plugin into your project, or globally for all your agents:

```bash
apm install richfrem/agent-plugins-skills/plugins/agent-ontology --target claude,copilot,codex,agy
apm install richfrem/agent-plugins-skills/plugins/agent-ontology --global --target claude,copilot,codex,agy
```

Swap `agent-ontology` for any plugin above, or install everything with
`apm install https://github.com/richfrem/agent-plugins-skills`. See [INSTALL.md](INSTALL.md) for
single skills, Windows and local clones.

Contributing? Follow [START_HERE.md](START_HERE.md), then read [architecture.md](architecture.md) and
the [ADRs](docs/ADRs/).

## Plugins and skills

### [agent-ontology](plugins/agent-ontology/README.md)

Understand how a system or service really works, with evidence.

| Skill | Use it to |
| --- | --- |
| [`building-ontologies`](plugins/agent-ontology/.apm/skills/building-ontologies/SKILL.md) | Build and maintain a knowledge area: questions, entities, rules, guards and human review |
| [`querying-ontologies`](plugins/agent-ontology/.apm/skills/querying-ontologies/SKILL.md) | Ask questions, find business rules, and compare policy with what the code does |
| [`publishing-ontologies`](plugins/agent-ontology/.apm/skills/publishing-ontologies/SKILL.md) | Publish HTML and graph views, and share approved vocabulary |

### [agent-exploration-cycle](plugins/agent-exploration-cycle/README.md)

Take a business idea or a rough prototype to something engineering can use.

| Skill | Use it to |
| --- | --- |
| [`running-exploration-cycle`](plugins/agent-exploration-cycle/.apm/skills/running-exploration-cycle/SKILL.md) | Guide the whole cycle from intake to handoff |
| [`capturing-business-requirements`](plugins/agent-exploration-cycle/.apm/skills/capturing-business-requirements/SKILL.md) | Requirements, user stories and process diagrams |
| [`building-interactive-prototypes`](plugins/agent-exploration-cycle/.apm/skills/building-interactive-prototypes/SKILL.md) | Layout options and a clickable prototype |
| [`handing-off-to-engineering`](plugins/agent-exploration-cycle/.apm/skills/handing-off-to-engineering/SKILL.md) | Risk tier, handoff package and codebase diagnosis |
| [`reengineering-vibe-code`](plugins/agent-exploration-cycle/.apm/skills/reengineering-vibe-code/SKILL.md) | Harden an existing prototype and extract its domain logic |

### [agent-orchestration](plugins/agent-orchestration/README.md)

Run larger work across agents and models, and check the results.

| Skill | Use it to |
| --- | --- |
| [`orchestrating-agent-work`](plugins/agent-orchestration/.apm/skills/orchestrating-agent-work/SKILL.md) | Choose and supervise a loop or a task graph |
| [`cli-agent`](plugins/agent-orchestration/.apm/skills/cli-agent/SKILL.md) | Send bounded tasks to Claude, Codex, Copilot, Agy or a local model |
| [`managing-local-models`](plugins/agent-orchestration/.apm/skills/managing-local-models/SKILL.md) | List, hash, download, remove, switch, and chat with local GGUF/MLX models |
| [`evaluating-agent-outcomes`](plugins/agent-orchestration/.apm/skills/evaluating-agent-outcomes/SKILL.md) | Check a delivery against its work contract |
| [`simulating-agent-skills`](plugins/agent-orchestration/.apm/skills/simulating-agent-skills/SKILL.md) | Rehearse and harden a skill |
| [`agt-security`](plugins/agent-orchestration/.apm/skills/agt-security/SKILL.md) | Sandbox and boundary checks |
| [`maf-adapter`](plugins/agent-orchestration/.apm/skills/maf-adapter/SKILL.md) | Run skills in the Microsoft Agent Framework |

### [agent-memory](plugins/agent-memory/README.md)

Keep and find what agents learn.

| Skill | Use it to |
| --- | --- |
| [`memory-management`](plugins/agent-memory/.apm/skills/memory-management/SKILL.md) | Three-layer memory in plain files |
| [`managing-rlm-cache`](plugins/agent-memory/.apm/skills/managing-rlm-cache/SKILL.md) | Summaries of files for fast lookup |
| [`managing-vector-db`](plugins/agent-memory/.apm/skills/managing-vector-db/SKILL.md) | Choose and operate NumPy, SQLite or ChromaDB retrieval |
| [`managing-obsidian-vaults`](plugins/agent-memory/.apm/skills/managing-obsidian-vaults/SKILL.md) | Vaults and linked wikis |
| [`using-digital-brain`](plugins/agent-memory/.apm/skills/using-digital-brain/SKILL.md) | Partitioned SQLite Digital Brain (`knowledge` & `personal`) linked to `richfrem/secure-agent-host` |

### [agent-extension-authoring](plugins/agent-extension-authoring/README.md)

Create, check and ship skills, plugins and agents.

| Skill | Use it to |
| --- | --- |
| [`authoring-skills`](plugins/agent-extension-authoring/.apm/skills/authoring-skills/SKILL.md) | Create and audit skills |
| [`authoring-plugins`](plugins/agent-extension-authoring/.apm/skills/authoring-plugins/SKILL.md) | Scaffold, audit, name and merge plugins |
| [`authoring-subagents`](plugins/agent-extension-authoring/.apm/skills/authoring-subagents/SKILL.md) | Sub-agent definitions |
| [`authoring-instructions`](plugins/agent-extension-authoring/.apm/skills/authoring-instructions/SKILL.md) | Rules, `AGENTS.md` and hooks |
| [`authoring-github-workflows`](plugins/agent-extension-authoring/.apm/skills/authoring-github-workflows/SKILL.md) | CI workflows and GitHub agents |
| [`authoring-copilot-studio-agents`](plugins/agent-extension-authoring/.apm/skills/authoring-copilot-studio-agents/SKILL.md) | Microsoft Copilot Studio agents |
| [`authoring-skills-cowork`](plugins/agent-extension-authoring/.apm/skills/authoring-skills-cowork/SKILL.md) | Microsoft 365 Copilot Cowork skills |
| [`packaging-with-apm`](plugins/agent-extension-authoring/.apm/skills/packaging-with-apm/SKILL.md) | Package and install with APM |
| [`packaging-copilot-cowork-plugins`](plugins/agent-extension-authoring/.apm/skills/packaging-copilot-cowork-plugins/SKILL.md) | Cowork app packages |
| [`converting-marketplace-skills`](plugins/agent-extension-authoring/.apm/skills/converting-marketplace-skills/SKILL.md) | Convert skills for `bcgov/agent-marketplace` |

### [dev-utils](plugins/dev-utils/README.md)

Everyday repository work.

| Skill | Use it to |
| --- | --- |
| [`managing-github-issues`](plugins/dev-utils/.apm/skills/managing-github-issues/SKILL.md) | Log, rank and audit issues |
| [`resolving-github-issues`](plugins/dev-utils/.apm/skills/resolving-github-issues/SKILL.md) | Take an issue to a pull request in a worktree |
| [`bundling-context`](plugins/dev-utils/.apm/skills/bundling-context/SKILL.md) | Bundle code and docs for review |
| [`checking-links`](plugins/dev-utils/.apm/skills/checking-links/SKILL.md) | Find and repair broken links |
| [`enforcing-coding-conventions`](plugins/dev-utils/.apm/skills/enforcing-coding-conventions/SKILL.md) | Headers, types, docstrings and names |
| [`managing-adrs`](plugins/dev-utils/.apm/skills/managing-adrs/SKILL.md) | Architecture decision records |
| [`managing-symlinks`](plugins/dev-utils/.apm/skills/managing-symlinks/SKILL.md) | Cross-platform symlinks |
| [`managing-huggingface-assets`](plugins/dev-utils/.apm/skills/managing-huggingface-assets/SKILL.md) | Upload and download from HuggingFace |
| [`syncing-repos`](plugins/dev-utils/.apm/skills/syncing-repos/SKILL.md) | Keep local repositories and installs up to date |
| [`colab-gpu-offload`](plugins/dev-utils/.apm/skills/colab-gpu-offload/SKILL.md) | Run GPU jobs on Google Colab |
| [`fine-tuning-language-models`](plugins/dev-utils/.apm/skills/fine-tuning-language-models/SKILL.md) | Fine-tune an open model on chat JSONL, compare it with the base model, export GGUF |
| [`managing-keychain-secrets`](plugins/dev-utils/.apm/skills/managing-keychain-secrets/SKILL.md) | Keep shell API keys in macOS Keychain or Windows encrypted storage instead of plain text |

### [agent-agentic-os](plugins/agent-agentic-os/README.md)

Optional, on demand: govern a task with approvals and verification, or improve a skill.

| Skill | Use it to |
| --- | --- |
| [`running-control-plane`](plugins/agent-agentic-os/.apm/skills/running-control-plane/SKILL.md) | Gated task lifecycle with signed human approvals |
| [`setting-up-agentic-os`](plugins/agent-agentic-os/.apm/skills/setting-up-agentic-os/SKILL.md) | Set up a project and its signing keys |
| [`improving-skills-in-lab`](plugins/agent-agentic-os/.apm/skills/improving-skills-in-lab/SKILL.md) | Keep or discard skill changes against a locked score |

## Example: how does a government service really work?

Can a case close without a supervisor's approval? In the [fictional case closure pilot](plugins/agent-ontology/.apm/skills/querying-ontologies/references/closure-pilot.md), the manual tells clerks to get approval and the screen checks for it. An overnight import reaches the same database package without that check. The package also blocks cases on hold, a rule the supplied policy never mentions.

The ontology skills let analysts follow a decision from legislation, policy and staff accounts into code, interfaces and database definitions. Each gap becomes a question for the business owner and a candidate test for the replacement team. No citizen records or production connection are needed. Existing `agent-memory` projects can follow the [migration guide](plugins/agent-ontology/.apm/skills/building-ontologies/references/migrating-from-agent-memory.md).

## The optional control plane

`agent-agentic-os` adds recorded decisions, human approval, isolated worktrees and verification around
agent work. Turn it on for the work that needs it. It depends on no external workflow package; some of
its practices were shaped by [`obra/superpowers`](https://github.com/obra/superpowers)
([acknowledgments](plugins/agent-agentic-os/references/acknowledgments.md)).

### What it does

For governed work, the control plane persists task state in local SQLite and permits only valid,
evidenced transitions. It makes the important decisions visible and durable:

- **Understand first:** an interactive intake interview to establish scope, acceptance criteria,
  verification, and whether a request is trivial or standard.
- **Plan deliberately:** plan artifacts have a recorded identity; review is either performed or
  explicitly skipped with a reason.
- **Keep people in charge:** implementation requires a real human approval gate. Reset, escalation,
  and recovery paths are also governed.
- **Execute safely:** implementation normally happens in an isolated worktree, with recorded
  exceptions rather than silent bypasses.
- **Verify outcomes:** focused checks, repository-wide test receipts, policy checks, and completion
  evidence are required before a task can close.
- **Learn continuously:** retrospectives, friction records, evaluation loops, map debt, and durable
  playbooks turn failures and successful patterns into improvements.

The normal lifecycle is:

```text
Intake → Interview → Draft plan → Plan review / optional independent review
→ Human approval → Worktree implementation → Code review / recorded skip
→ Verification → Retrospective → Done
```

Tasks can return to interview, planning, review, implementation, escalation, or reset when evidence
calls for it. See the canonical [happy-path diagram](plugins/agent-agentic-os/.apm/skills/running-control-plane/references/diagrams/control-plane-pipeline-happy-path.mermaid)
and [complete state machine](plugins/agent-agentic-os/.apm/skills/running-control-plane/references/diagrams/control-plane-pipeline.mermaid).

### Production and simulation approvals

Production work and simulations use separate databases and signing identities:

| Context | Database | Approver |
| --- | --- | --- |
| Real work | `context/control_plane.db` | Your human signing key, enrolled in `context/identity/allowed_signers` |
| Simulation | `context/simulation/simulation_control_plane.db` | Agent simulation key (`test-human@local`), enrolled in `context/simulation/identity/allowed_signers` |

The first signed gate binds one key for that pipeline. The other context's key is refused;
simulation results cannot authorize a production push. The push guard verifies complete signed
gate evidence against the production human trust anchor, not merely a stored `DONE` state.
Legacy tasks without captured signature evidence fail closed; do not fabricate historical evidence.

The `setting-up-agentic-os` skill guides both identities: its `init` mode creates or reuses the agent's simulation identity additively (on by default; `--no-simulation-identity` skips it), and its `signing-setup` mode guides the human-controlled key setup.
Human enrollment is never overwritten. Simulations specify their database on each invocation;
there is no sticky `.env` approval-mode switch. This is two approval contexts, not a requirement
to spawn two agent processes.

Separate databases alone do not isolate a hostile agent running as your OS user. Protect human
keys, trust anchors, and approval tooling using a separate account/container or trusted broker.
Account existence is not proof that the agent runtime is isolated; onboarding reports that limit.
See [isolation setup](plugins/agent-agentic-os/.apm/skills/setting-up-agentic-os/references/isolation-setup.md).

### Governance around native capability

The control plane governs **before, around, and after** agent execution. It does not prescribe a
model's chain of thought or force every runtime into one implementation style. A capable native
agent may create plans, manage worktrees, delegate, review, or execute in its best available way;
the harness establishes the task boundaries, required evidence, human decisions, and exit criteria.

This separation matters: frontier capabilities can improve without weakening approvals,
deterministic verification, or the audit trail.

To use it, install `agent-agentic-os`, ask your agent to set up Agentic OS (the `init` mode of
`setting-up-agentic-os`), then run the `health` and `intake` modes of `running-control-plane`.
Approving a plan, accepting code and closing a task each need a signature from your own SSH key.

### Human approval gates: SSH signing (do this once per machine)

The pipeline's three human authorities (plan approval, code acceptance, closure) are cryptographic
gates, so an agent can never approve its own work. Only an out-of-band OpenSSH signature from *your*
key advances them. This follows the CIBA/RAR idea (approve one exact, structured request out of band),
done locally with SSH instead of an identity provider.

1. Run `python3 plugins/agent-agentic-os/.apm/skills/setting-up-agentic-os/scripts/setup_ciba_identity.py` in your own terminal (the `signing-setup` mode explains each prompt); `--check` reports readiness.
2. Your private key stays in `~/.ssh`; `allowed_signers` and `context/identity/` are per-machine and never committed.
3. When the agent stops with `HUMAN_PROOF_REQUIRED`, run its `coordinate-transition ... --interactive --key <your key>` command (with `SSH_AUTH_SOCK` unset) and enter your passphrase.

## Repository layout

```text
plugins/<plugin>/apm.yml           package manifest
plugins/<plugin>/.apm/skills/      skills, each with its own scripts and references
plugins/<plugin>/.apm/agents/      sub-agent definitions
plugins/<plugin>/.apm/hooks/       lifecycle hooks
docs/ADRs/                         architecture decisions
.agent/rules/                      repository rules
context/, temp/                    local state and scratch output
```

`plugins/` is the source of truth. APM copies it into `.claude/`, `.agents/` or your global profile;
do not edit those copies. Installed skills are self-contained: no symlinks and no dependency on a
sibling plugin.

## Further reading

- [Install plugins](INSTALL.md)
- [Contributor and session bootstrap](START_HERE.md)
- [Repository architecture](architecture.md)
- [Control-plane happy path](plugins/agent-agentic-os/.apm/skills/running-control-plane/references/diagrams/control-plane-pipeline-happy-path.mermaid)
- [Complete transition graph](plugins/agent-agentic-os/.apm/skills/running-control-plane/references/diagrams/control-plane-pipeline.mermaid)
- [Control-plane module diagram](plugins/agent-agentic-os/.apm/skills/running-control-plane/references/diagrams/control-plane-architecture.mermaid)
- [Architecture decision records](docs/ADRs/)
