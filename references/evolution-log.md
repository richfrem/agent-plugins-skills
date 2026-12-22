# Evolution log

## Windows remote-clone path length

A downstream Windows plugin install failed while recursively copying a deeply nested SPFx locale
asset. Remote clones had an unnecessary owner/repository directory beneath the temporary root,
exceeding legacy path limits. Cloning directly into the temporary root removes that path overhead.
A regression test reproduced the failing nested layout before the fix and verifies the locale file
copies after it. Focused plugin-manager suites: 18 passed.

## one-approver-per-pipeline completion review

Observed deletion of APPROVED or VERIFY_EXIT signed evidence still allowed a production push.
Two real hook regressions failed before the fix. The consumer now maps proof-bearing history
edges to exactly one consumed request and checks the exact stored signed challenge. Isolation
status also no longer claims readiness from account existence; its regression failed before the fix.
Focused isolation verification: 14 passed; dual-identity verification: 7 passed before expanded cases.
Remaining same-account exposure is OPEN in map-debt.md. Broad conventions audit findings are
not represented as a clean result. No production key was read or used by the agent.

## Plugin installer nested pointer resolution

Fixed a platform-portable install bug: textual Git symlink pointers that targeted another
pointer were copied unresolved. The installer now follows pointer chains, detects cycles, and
preserves the missing-target fallback. Added regression tests for nested pointers and cycles;
the exact downstream SharePoint chain now copies the canonical script body. Plugin-manager
tests: 61 passed.

## Windows test failures (2026-12-07)

The test-fix session identified missing prerequisites and unsafe Windows test fixtures. One test
overwrote real ~/.apm state because Windows resolves the home directory through USERPROFILE; fake
backend executables could also resolve to a real CLI. The resulting changes need individual review:
some alter production behavior, and the Windows test results included named skips. The current tree
has not been compared with the base commit in the same dependency-complete environment.
Control-plane test dependencies are listed in running-control-plane/requirements-dev.txt.
The control-plane architecture diagram now names ESCALATED rather than RECOVERING among the
two exceptional active states, matching the 10-state lifecycle and active-state constants.
Windows guard tests now use Git Bash and normalized paths, and avoid requiring POSIX execute bits
on Windows. The user-run full Windows suite reported 934 passed, 170 skipped, and 1 xfailed; the
skipped cases remain unverified, and the mode tests still describe the earlier persistent switch.

The cli-agent completion message now uses an ASCII separator so a successful backend does not
raise an encoding error on Windows consoles using code page 1252. Its six focused runtime tests
passed on native Windows with isolated home directories and the scripts directory on PYTHONPATH.

## building-ontologies wave gate and rehearsal scenarios (2026-12-17)

Added `workflow_gate.py` (receipts bound to file hashes for five wave modes) and an opt-in
`--require-wave` check on merge and final export. Offline tests drive every mode through the real
scripts. Building them exposed two defects: a new area could not accept its first merge, because
`workspace.py init` created no `sources.yaml` or `assertions.json` (fixed), and the planned order
put `audit_graph.py` before any export although it reads the exported graph (the audit step now
includes a preview export). Three rehearsal scenarios are in
`plugins/agent-memory/tests/simulations/building-ontologies/`. No dialogue rehearsal with a live
worker has been run yet, so agent behavior is untested.
An independent review then found that `ingest_claims.py verify` accepted `human_override` and
`human_authored` from an agent extraction. It now rejects both, with a test. The review also corrected
usage text, an invalid command in `managing-aliases.md` and a runbook that omitted gated steps.

## Agent placement guidance (2026-12-17)

`authoring-subagents` gained `references/agent-placement.md` (registered agent in `.apm/agents/` or role
prompt inside a skill), and `packaging-with-apm` now states how agents deploy. A fixture install with APM
0.40.1 showed that an `agents/` folder inside a skill is copied but never registered, that Antigravity
gets no agents, and that the Codex output drops `tools` and keeps `model = "inherit"` literally.
`sub-agents-spec.md` was corrected: nested spawning is allowed, the tool is named `Agent`, background
agents keep MCP tools, and `AskUserQuestion` is unavailable to every subagent.

## building-ontologies independent claim review (2026-12-17)

`ingest_claims.py verify` proves a quote exists, not that it supports the claim. Added
`references/claim-review-prompt.md` and `ingest_claims.py render-prompt --review`, run by a fresh worker
between `verify` and `merge`. It is a prompt bundled in the skill, not a registered agent, because one
skill uses it and Antigravity receives no agents. It is recommended, not gated.

First live trials (Haiku): on a real rule file with five planted faults, all five were caught, plus a
dropped exception nobody had planted. Contradictions were labelled `wrong_relationship`, so a
`contradicted` verdict was added; a second run then labelled all five correctly. The trial became a
repeatable drill, `tests/simulations/building-ontologies/claim-review-planted-faults/`, with a scorer.
Three fresh Haiku trials of the drill each caught 6 of 6 faults with no false alarms; one label was wrong.

## Plugin and skill authoring guidance realigned (2026-12-17)

`authoring-plugins` and `authoring-skills` were checked against current Claude Code, Agent Skills and APM
documentation. Corrected: Claude Code does not discover components in `.apm/`; commands are the older
format; `plugin.json` component keys are paths and `dependencies` exists; `disallowed-tools` exists;
an `agents/` folder inside a skill registers nothing; `dependencies` is not a skill frontmatter field.
Marked the retired `agent-bridge` prompt export as historical and fixed paths left from before `.apm/`.

## APM installs batched, clean install added, backups dropped (2026-12-17)

One global `apm install` of a single plugin took 120 s on a long-used `~/.apm`, and 18 s with the same 15
packages in an empty home; files were deployed in the first seconds and the rest was end-of-run processing.
`packaging-with-apm` and `syncing-repos` ran one command per plugin, paying that cost each time. Both now pass
all plugins to one command. `syncing-repos` gained `install_pending.py --clean`, which rebuilds the state and
removes unmodified files the old lockfile recorded, and it flags skills still on an old version after an install.
Automatic backups and rollback were removed: the state can be rebuilt from source. First real clean install:
2 min 25 s, 527 old files removed. Which part of the old state causes the slowness is not known.

## Upgrading older ontology areas and saving answers (2026-12-22)

Regenerating an area built with an earlier skill version gave a report that mixed old and new styles. The template
was current; the area still had the legacy saved-questions file, no `answers.json`, and labels for the old type names
only. The migration guide covered skill paths, not area content. Added `upgrading-older-areas.md` to
`building-ontologies`. Saving answers also exposed gaps in `querying-ontologies`: its read-only rule contradicted the
viewer's "Answer and cache" prompt, and nothing said that the export fingerprint ignores claim text, evidence and
overrides, or that the exporter neither validates nor classification-filters `answers.json`. Added
`caching-answers.md` with a check to run by hand. The exporter behaviour itself is unchanged and still needs a fix. Also repaired the
`learning-nodes.seed.json` link in `acceptance-criteria.md`, which had failed the building-ontologies audit since the split.

## Main page of an area report looked bare (2026-12-22)

An upgraded area's Overview looked unfinished beside the self-model's. Both used the same template: the narrative comes
from `overview.sections` in the area manifest, which the skills never documented, so nobody knew to write it. Documented
the block in `report-viewer.md`, added it to the manifest template and made it a step in `upgrading-older-areas.md`.
Also fixed long identifiers spilling out of Overview cards. Comparing the rendered page with a known good report would
have caught this during the upgrade.

## Repository docs presented one plugin as the whole repository (2026-12-22)

README led with the control plane, so ontology, discovery and orchestration work was easy to miss. Rewrote it to list
every plugin and skill, with the control plane as an optional section. Also fixed control-plane links missing `.apm/`,
stale counts and layout in `architecture.md`, and the skill count in the dev-utils manifest.
