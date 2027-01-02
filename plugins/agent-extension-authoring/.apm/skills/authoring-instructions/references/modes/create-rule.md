# Create Rule

Scaffolds lean, invariant-driven agent rules (`plugins/<plugin>/rules/<name>.md`) adhering to repository standards.

## Contents

- [Constraints](#constraints)
- [Quick start](#quick-start)
- [Workflow](#workflow)
- [Verification](#verification)
- [References](#references)

## Constraints

Rules define passive constraints and policy invariants; skills define active multi-step procedures.
State hard invariants (`MUST`, `NEVER`, `ALWAYS`), forbidden actions, and deterministic verifiers.
Enforce zero historical fluff: no session dates, incident post-mortems, commit hashes, or absolute machine paths (`/Users/...`).
Target high information density (30–70 lines; hard ceiling <= 80 lines). Strip speculative rationale and background exposition.
**Frontmatter schema**: use `trigger: glob` (or `always_on`, `model_decision`, `manual`) and a **comma-separated string** for `globs` (e.g., `globs: "*.py, *.ts"` or `globs: "**/*"`). **NEVER** use a YAML list (`["**/*"]` / `!!seq`) — Antigravity fails to unmarshal list values.
**Global vs. project scoping**: Shared master rules reside in `plugins/<plugin>/rules/<name>.md` and deploy **once** to the workspace root (`<workspace>/.agent/rules/`) or globally (`~/.gemini/config/rules/`). Child/project repos keep **only repo-specific rules** in `<repo>/.agent/rules/`; never duplicate shared master rules into child repos (they drift into stale schemas and cause duplicate load errors). Installed rules must be self-contained; never invoke cross-plugin scripts directly.

## Quick start

Author the rule file at the designated target path using the canonical structure:

```markdown
---
trigger: glob
description: Concise summary of the constraint and why it exists.
globs: "**/*"
---

# Rule: [Rule Title]

## 1. The Iron Law
> **Core invariant stated in 1-2 sentences.** Every action MUST comply.

## 2. Invariants & Forbidden Actions
1. **[Invariant 1]**: Concrete MUST / NEVER constraint.
2. **[Invariant 2]**: Specific forbidden action.

## 3. Evaluation Checklist
- [Deterministic verification question 1]
- [Deterministic verification question 2]
```

## Workflow

1. **Rule vs Skill Boundary**: Confirm the requirement is a passive constraint or guardrail, not an active procedure.
2. **Scaffold & Author**: Write the rule to `plugins/<plugin>/rules/<name>.md` with frontmatter `description` and `globs`.
3. **Draft The Iron Law**: Place the non-negotiable core constraint prominently in the first 20 lines.
4. **Enumerate Invariants**: Add concrete MUST/NEVER operational bounds without historical narratives.
5. **No registration step**: rules are plain source files. APM does not deploy a plugin's `rules/` folder (instructions deploy only from `.apm/instructions/`), so there is nothing to link or register.
6. **Verify Invariants**: Run regex checks and line count validation to guarantee zero fluff and budget compliance.

## Verification

```bash
# 1. Verify rule contains zero calendar dates, commit SHAs, or absolute machine paths
grep -E "202[0-9]-[0-9]{2}-[0-9]{2}|/Users/|/home/" /path/to/rule.md && echo "FAIL" || echo "PASS"

# 2. Verify rule line budget (must be <= 80 lines)
wc -l /path/to/rule.md
```

Review [acceptance criteria](../acceptance-criteria.md) and [fallback tree](../fallback-tree.md) before publishing.

## References

- [Acceptance criteria](../acceptance-criteria.md): structural gates and formatting requirements for rules.
- [Fallback protocol](../fallback-tree.md): procedural fallback and escalation for rule authoring.
