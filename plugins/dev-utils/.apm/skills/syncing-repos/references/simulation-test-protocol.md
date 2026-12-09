# Two-Layer Simulation Test Protocol (LLM + Code)

Use both layers after editing `syncing-repos` (or any interactive/multi-reference skill):
1. **Cheap-subagent dry-run (`flash_lite`)** — catches ambiguous prose, interview flow friction, and contradictory numbering that stronger models silently paper over.
2. **Code-based path simulation (`scripts/test_sync_paths_simulation.py`)** — deterministically verifies git, filesystem, non-APM, and advisor paths on real temporary repos.

## Layer 1: Cheap-Subagent Dry-Run (`flash_lite`)

1. **Dispatch a read-only `research` subagent (`Model: "flash_lite"`)** with instructions to read:
   - `SKILL.md`
   - `references/sync-interview.md`
   - `references/apm-install-guide.md`
   - `references/cleanup-guide.md`
   - `references/git-sync-best-practices.md`
   - `references/syncing-repos-workflow.mmd`

2. **Simulate at least these 7 dry-run scenarios** (no writes, no destructive commands):
   - **S1 (Default intake):** User says `"sync"` with no arguments → verify menu numbering matches `syncing-repos-workflow.mmd` and recommends a default.
   - **S2 (Targeted repo/plugin):** User picks Option `3a` (1 repo) or `3b` (1 plugin) on a multi-plugin vs. single-package repo → verify exact `apm install` syntax and `last_apm_installed_commit` rule.
   - **S3 (Explicit intent + dirty tree):** User says `"sync only <repo>"` while the repo has uncommitted changes → verify it skips the interview but still pauses for stash/compare rather than silently skipping or overwriting.
   - **S4 (Restructured `origin/main`):** User picks Option `4` → dry-run `reconcile_tree.py` → verify the repository, branch and policy flags and that the live workflow stops after preview, even if the user offers confirmation.
   - **S5 (Cross-platform advisor scan):** User picks Option `5` on Windows or macOS without passing `--projects-root` (or with a missing manifest) → verify OS-neutral discovery and graceful fallback.
   - **S6 (Full harness reset):** User picks Option `6` → verify Type 6 Recap Confirmation template, SYSTEM skill/hook preservation (`.system`), git-tracked preservation, and exact `apm prune`/`uninstall` commands.
   - **S7 (Non-APM user / repo):** `apm` is not installed or all manifest repos have `"apm_install": false` → verify interview recommends Option 2 (git pull only) and skips APM commands cleanly.

## Layer 2: Fix Across Scripts, References, and `SKILL.md` + Code Simulation
When the `flash_lite` subagent struggles or hesitates on any scenario, do **not** only tweak prose—fix the root cause across all three layers as needed:
- **Scripts (`scripts/`):** Add missing CLI defaults, flags, safety guards, or structured outputs (e.g., `reconcile_tree.py`, `scan_installed_assets.py`) and add a regression case to `scripts/test_sync_paths_simulation.py`.
- **References (`references/`):** Align numbered options, exact commands, and Windows/macOS edge cases across `sync-interview.md`, `cleanup-guide.md`, `apm-install-guide.md`, `architecture.md`, and `syncing-repos-workflow.mmd`.
- **`SKILL.md`:** Keep YAML `description`, `Modes`, `Workflow`, and `References` in sync with any new or changed capabilities.

Then re-run the `flash_lite` simulation on the affected scenarios and run both the deterministic path tests and skill audit:
```bash
PYTHONPATH=plugins/dev-utils/.apm/skills/syncing-repos/scripts pytest plugins/dev-utils/.apm/skills/syncing-repos/scripts/
python3 plugins/agent-extension-authoring/.apm/skills/authoring-skills/scripts/audit_skill.py plugins/dev-utils/.apm/skills/syncing-repos --mode source
python3 plugins/agent-extension-authoring/.apm/skills/authoring-skills/scripts/audit_skill.py plugins/dev-utils/.apm/skills/syncing-repos --mode installed
```
