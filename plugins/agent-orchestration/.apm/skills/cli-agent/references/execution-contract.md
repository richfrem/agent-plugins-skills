# CLI Agents: Execution Contract

Execution rules for CLI dispatch. User authorization and task scope govern invocation.
Reuse established approval; validation guidance does not authorize an unrequested review.

---

## Contents

- [Rule 1 — One Backend Per Task](#rule-1--one-backend-per-task)
- [Rule 2 — Mandatory Validation Orchestration](#rule-2--mandatory-validation-orchestration)
- [Rule 3 — Security Contract (Isolation)](#rule-3--security-contract-isolation)
- [Rule 4 — No Workarounds](#rule-4--no-workarounds)
- [Backend Selection (non-negotiable)](#backend-selection-non-negotiable)
- [Rule 5 — User Profile Is a Preference, Not an Authority Bypass](#rule-5--user-profile-is-a-preference-not-an-authority-bypass)
- [Enforced vs instructed (launch controls)](#enforced-vs-instructed-launch-controls)

## Rule 1 — One Backend Per Task

Every task executes against **exactly one backend**. The choice is made before dispatch.

- Do NOT switch CLI automatically if a backend fails.
- Do NOT silently retry on a different backend without explicit user instruction.
- Backend failure → halt, surface the error, log to `references/map-debt.md`.

```
backend selected → task dispatched → success or halt
                                        ↓
                              log failure, surface to caller
```

## Rule 2 — Mandatory Validation Orchestration

Validation agents exist but only produce value when actually invoked. This table is
the trigger spec — skip any row and you've violated the contract.

| Situation | Required agents |
|---|---|
| Any output affecting production code | `output-validator` |
| Output quality uncertain after a single pass | `self-critic` |
| Code review task | primary reviewer → `output-validator` |
| Architecture / high-risk decision | `architect-review` → `red-team-reviewer` → `debate-synthesizer` |
| Two agents produce conflicting output | `debate-synthesizer` |
| Risk level high (security, data, infra) | `red-team-reviewer` (optionally) |

Skipping a required agent when its trigger fires is a contract violation.

## Rule 3 — Security Contract (Isolation)

Isolation policy is global — not per-adapter.

**When `--isolated` is set:**
- Dangerous permission flags are suppressed for all CLIs (`--yolo`, `--dangerously-skip-permissions`)
- A no-tools safety instruction is appended to all prompts; this is not enforced OS isolation
- Use for all analysis tasks (reviews, audits, output generation)

**When NOT isolated (task dispatch with tool access):**
- Requires explicit user instruction or approval
- Agent must verify existing authorization or obtain it before enabling tools

The default in `run_agent.py` is non-isolated for task dispatch; use `--isolated` for
analysis passes. Do not invert this default silently.

## Rule 4 — No Workarounds

If any of the following occur:

- Backend call fails
- Output is empty or clearly below quality threshold
- A workaround was attempted to bypass a constraint or failure

The agent MUST:

1. **Halt** — do not proceed as if successful
2. **Log** — add a row to `references/map-debt.md` (Tier 0 Friction)
3. **Surface** — report the failure explicitly to the caller

Workarounds = Tier 0 Friction. This is a self-evolution event, not a soft warning.

---

## Backend Selection (non-negotiable)

See `references/backend-capabilities.md` for the capability matrix. Agent MUST
select backend based on task type — do not default blindly.

## Rule 5 — User Profile Is a Preference, Not an Authority Bypass

When a validated local capability profile exists, use its provider availability
and low/medium/high model preference for default selection:

```bash
python3 scripts/run_agent.py persona.md input.md output.md "instruction" \
  --cli codex --tier medium --profile context/agent-capability-profile.json
```

An explicit `--model` always wins. Invalid, partial, stale, or unavailable
profile entries fall back to the current catalog and must not silently claim
that a provider is available. Follow `references/capability-profile-contract.md`;
never put credentials, tokens, prompts, or raw provider output in the profile.

## Enforced vs instructed (launch controls)

Enforced by `run_agent.py` when the flag is given: `--allowed-root` with `--cwd` (refuse before launch if the resolved cwd escapes), `--claim-dir --unit --owner` (second claim of a unit is refused before launch; the claim is released after the run), `--timeout` (kills the backend process group on the streaming path), `--clean-context` (claude only: neutral cwd, `--setting-sources project`, `--disable-slash-commands`, no tools; requested, not probed: verify with `dispatch_guard.py context-check`), `--result-json` (status, exit code, executable and version, checks, limitations, usage or `null`). A refused launch exits 2 and writes a result.

Instructed only: no git writes by workers, scope discipline, review independence. Direct CLI use bypasses every control. Usage is vendor-reported when the backend prints it; otherwise it is unknown, never zero.

### Hardening addendum (MISSION-055)
- **Process ownership**: every subprocess backend (streaming and `communicate()`) starts as the leader of its own session/process group. On `--timeout`, cancellation or error the executor stops that group (SIGTERM then SIGKILL; `taskkill /T` on non-POSIX, not exercised by tests), confirms it is gone, keeps partial output, and only then releases a claim it holds or starts a fallback; if cleanup cannot be confirmed it refuses to fall back. Only the group this invocation created is ever signalled. Descendants that start their own session are unreachable.
- **Claims**: `--claim-token` means the caller already holds the claim; the executor verifies the token and never releases it. Without it the executor acquires its own claim and releases it by token. A claim stops a second claimant, not an unrelated writer; a hard kill leaves a stale claim.
- **Result JSON** carries `attempts` (one per backend attempt including fallbacks, each with status and usage or null), `cleanup_confirmed`, `claim_mode`, and status `ok|failed|timeout|refused`.
- **llama (HTTP)**: the request has a bounded timeout (min(300 s, `--timeout`)); a timeout abandons that request only and never signals or restarts the shared server. Usage is taken from the response's `usage` field when present.
- **Context readiness**: `dispatch_guard.py probe-context` runs ONE stream-json probe with the clean flags and records it under the configuration fingerprint (backend, model, executable path and version, flags, cwd policy, env names); `readiness` reports whether a probe exists for the exact current configuration.
