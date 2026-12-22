# Agentic OS Control Plane

Agentic OS is a governed execution control plane for long-horizon AI agent workflows. It records
task state, human decisions, transition evidence, verification receipts, worktree status, and
retrospective learning in a local, portable runtime.

It works around the host agent rather than replacing it: native planning, coding, delegation, and
test capabilities remain available while Agentic OS supplies the boundaries and evidence needed
for reliable execution.

> **Scope:** Designed and tested primarily with Claude Code on macOS/Linux, but the
> delegation layer works with any CLI-accessible AI. File-system only, no external services.
> See [summary.md](./references/summary.md) for architecture and limits. See the
> [Acknowledgments](./references/acknowledgments.md) for the projects whose ideas shaped it.

---

## Is This For You?

**Good fit:**
- Multi-session projects running across days or weeks with any primary AI environment
- Workflows with multiple agents or AI tools that need to share context and build on each other's outputs
- Developers who want objective eval-gated skill improvement — measurable, repeatable, traceable
- Users who have access to more than one AI environment and want to minimize premium token spend

**Not a fit:**
- Single-session tasks (your primary AI's native auto-memory is sufficient)
- Enterprise multi-machine deployments (see [vision.md](./.apm/skills/running-control-plane/references/architecture/vision.md))
- Framework-agnostic portability requirements

---

## Three Skills

Each skill is a router: a mode's full workflow is a reference loaded when that mode starts.
[`setting-up-agentic-os`](.apm/skills/setting-up-agentic-os/SKILL.md) needs `running-control-plane` installed beside it. See [the skill map](./.apm/skills/running-control-plane/references/agentic-os-skill-map.md)
and, for the comparison of the two improvement paths, `two-improvement-paths` in the lab skill.

| | [`running-control-plane`](.apm/skills/running-control-plane/SKILL.md) | [`setting-up-agentic-os`](.apm/skills/setting-up-agentic-os/SKILL.md) | [`improving-skills-in-lab`](.apm/skills/improving-skills-in-lab/SKILL.md) |
|---|---|---|---|
| Use it to | Deliver engineering work under signed approval gates | Set up a project and the approval signing key | Measure and improve one skill or agent against evals |
| Modes | `intake`, `mode`, `health`, `simulator`, `worktree` | `init`, `signing-setup` | `plan`, `setup`, `loop`, `score`, `log`, `backport`, `memory` |
| Start with | `intake` per task | `init` once per project | the interview in `SKILL.md`, then `plan` |

`context/control_plane.db` holds task state. The lab records results in `evals/results.tsv`. Turn gating on or off per clone with `control_plane_mode.py enable` or `disable`.

> **Skills are installed per client or globally.** Before relying on a skill, confirm it is installed:
> check `apm list` or your active client harness.

**First-time setup (run once):**

| Step | Do this |
|------|---------|
| 1. Install & scaffold | `"Set up an agentic OS for this project"`: runs the `init` mode of [`running-control-plane`](.apm/skills/running-control-plane/SKILL.md) |
| 2. Human signing key | `signing-setup` mode: human only; creates the key behind the approval gates |
| 3. Probe your environment (lab) | [`cli-agent`](../agent-orchestration/.apm/skills/cli-agent/SKILL.md) project setup (in `agent-orchestration`): builds the provider capability profile |

**After each lab session:** the `loop` mode does the retrospective, then the `memory` mode promotes learnings.

→ Full day-to-day workflow: **[usage.md](./references/usage.md)**

---

## Day-to-Day Usage

| I want to... | Use this |
|-------------|---------|
| Start any non-trivial engineering task | [`running-control-plane`](.apm/skills/running-control-plane/SKILL.md) (intake) |
| Turn commit/push gating on or off, or check its mode | [`running-control-plane`](.apm/skills/running-control-plane/SKILL.md) (mode): `control_plane_mode.py` |
| Check health, test a transition, pick a worktree | [`running-control-plane`](.apm/skills/running-control-plane/SKILL.md) (health, simulator, worktree) |
| Improve a skill or agent with evals | [`improving-skills-in-lab`](.apm/skills/improving-skills-in-lab/SKILL.md) (interview, then plan, setup, loop) |
| Score a change, see trends, backport a run, promote memory | [`improving-skills-in-lab`](.apm/skills/improving-skills-in-lab/SKILL.md) (score, log, backport, memory) |

Full workflows: [references/usage.md](./references/usage.md).

## What's in the Box

```text
agent-agentic-os/
├── .apm/skills/
│   ├── running-control-plane/    intake, mode, health, simulator, worktree
│   ├── setting-up-agentic-os/    init, signing-setup
│   └── improving-skills-in-lab/  plan, setup, loop, score, log, backport, memory
├── .apm/hooks/                   hooks.json, session_start.py, update_memory.py, scripts/ (Stop hooks)
├── rules/                        11 governance rules (copied into .agent/rules/ by init)
├── references/                   plugin governance and architecture (below)
├── apm.yml                       package manifest
└── .claude-plugin/plugin.json
```

Each skill is a router whose modes were separate skills before version 2.0.0; a mode's workflow is a
reference loaded when it starts. No agents ship with this plugin: the two former agents became
interactive flows inside their skills. Invoke a skill by name or describe the goal and let routing pick it.

### Automatic hooks (no action needed)

| Event | Script | Effect |
|-------|--------|--------|
| `SessionStart` | `session_start.py` | Surfaces memory context at the start of each session |
| `PostToolUse` | `update_memory.py` | Triggers memory promotion after significant tool use |
| `Stop` | `turn_evolution_guard.py` | Enforces map-debt and wiki updates at turn end |
| `Stop` | `post_run_metrics.py` | Captures session errors and friction events to `context/events.jsonl` |

Hook interpreter: hooks run `$APM_HOOK_PYTHON` when it is set, otherwise the first of `python3` or `python` on PATH. Each hook runs once, and a failing script is not re-run under a second interpreter. To pin an interpreter (for example a venv that has the dependencies installed), set `APM_HOOK_PYTHON` in the agent's settings `env` block, not in a shell profile.

## References

| Document | Contents |
|---------|---------|
| [usage.md](./references/usage.md) | Day-to-day workflow, experiment log close steps, append commands |
| [summary.md](./references/summary.md) | Architecture, OS analogy, three-tier lazy loading, scope and limitations |
| [how-it-works.md](./references/how-it-works.md) | Learning loop, memory, agent coordination, research, governed task lifecycle |
| [agentic-os-skill-map.md](./.apm/skills/running-control-plane/references/agentic-os-skill-map.md) | The three skills, their modes, and how they relate |
| [acknowledgments.md](./references/acknowledgments.md) | Projects whose ideas shaped Agentic OS (Superpowers, research) |

## Part of the Plugin Triad

| Plugin | Role |
|--------|------|
| `agent-extension-authoring` | Spec and factory: what ecosystem artifacts are and how to create them |
| **`agent-agentic-os`** | **Operations: gated task pipeline, eval-gated improvement loop, memory** |
| `agent-orchestration` | Execution patterns: the loop substrate used by the lab's `loop` mode |
