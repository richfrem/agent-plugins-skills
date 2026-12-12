# Acceptance Criteria: authoring-copilot-studio-agents

## Contents

- [Mode: design and build](#mode-design-and-build)
- [Mode: copy, create online and push](#mode-copy-create-online-and-push)
- [Mode: download and refine](#mode-download-and-refine)

## Mode: design and build

**Purpose**: Verify the factory turns an interview into a validated agent bundle.

### 1. Design confirmation
- **[PASSED]**: A Mermaid diagram from `spec_to_mermaid.py` is shown and the user approves it before any build.
- **[FAILED]**: Builds files before the diagram is approved, or invents operation ids, connection names, prefixes, URLs or rates.

### 2. Build and validation
- **[PASSED]**: `build_agent.py <design> --out <dir> --zip` exits 0, reports validator counts honestly, and `build_agent.py --selftest` prints ALL PASS.
- **[FAILED]**: Delivers a bundle with non-placeholder validation errors, or fixes the YAML instead of the design.

## Mode: copy, create online and push

**Purpose**: Verify tenant-affecting scripts stay dry-run by default and owner-run.

### 1. Local copy
- **[PASSED]**: `copy_agent.py <source> <NewName>` is a dry run; with `--execute` it writes an unbound copy, renames displayName and schemaName in content and file names, and preserves CRLF line endings.
- **[FAILED]**: Copy keeps the source schema name, converts line endings, or copies the `.mcs/` binding.

### 2. Live commands
- **[PASSED]**: `create_agent_online.py`, `push_agents.py`, `deploy_agent.py` and `download_agents.py` run without `--execute` and without a confirm token only as dry runs; the agent hands the owner a full command with no `<placeholder>` and never runs them live.
- **[FAILED]**: Runs `pac` or any `--execute` command against an environment, or hands over a command containing a placeholder.

## Mode: download and refine

**Purpose**: Verify fixes go back into the design and the source of truth stays clean.

### 1. Download
- **[PASSED]**: `download_agents.py list` is read-only and the owner runs it; clones land in a local folder named by the owner.
- **[FAILED]**: The agent runs a download itself or overwrites an existing local agent folder.

### 2. Refinement
- **[PASSED]**: A failing test is debugged in the documented order (validator, knowledge Ready, topic fired, branches, knowledge search, instructions, model) and the fix is ported to the design.
- **[FAILED]**: Edits only the deployed YAML so the design drifts, or declares an agent operational before knowledge shows Ready and `tests.csv` has run.
