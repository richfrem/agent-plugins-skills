---
name: authoring-skills-cowork
description: "Creates, audits, and packages Microsoft 365 Copilot Cowork skills and plugins from templates using deterministic Python scripts. Use when authoring a Cowork skill or appPackage plugin, auditing Cowork 20-file/extension limits, or checking M365 Copilot Chat compatibility. Not for Azure AI Foundry, GitHub Actions, or APM packaging."
---

# Authoring Skills for Cowork (`authoring-skills-cowork`)

Interactive, template-driven skill and plugin creator, auditor, and ZIP packager built for Copilot Cowork limits.

## Contents

- [Constraints](#constraints) • [Modes](#modes) • [Quick start](#quick-start) • [Workflow](#workflow) • [Verification](#verification) • [References](#references)

## Constraints

1. **Interview first**: Ask the [discovery questions](references/interview-protocol.md) one at a time before scaffolding.
2. **Deterministic first**: Run `scripts/scaffold_cowork.py`, `scripts/audit_cowork.py`, and `scripts/package_cowork.py` instead of hand-writing boilerplate or guessing compliance.
3. **Cowork limits**: Keep `SKILL.md` <= 60 lines, companion files <= 20, sizes <= 5 MB/file and <= 10 MB total, and use only [supported extensions](references/cowork-rules-and-limits.md).
4. **No external installs**: Scripts use Python 3.12 stdlib (plus `jinja2` if present, with built-in fallback).

## Modes

| Mode | Use when | Script | Reference |
|---|---|---|---|
| `create` | New Cowork skill or `appPackage/` plugin | `scripts/scaffold_cowork.py` | [interview-protocol.md](references/interview-protocol.md) |
| `audit` | Validate limits, YAML, links, manifest, icons | `scripts/audit_cowork.py` | [audit-checklist.md](references/audit-checklist.md) |
| `optimize` | Scan for non-deterministic prose to convert | `scripts/audit_cowork.py --optimize` | [optimize-determinism.md](references/optimize-determinism.md) |
| `package` | Build a validated upload `.zip` | `scripts/package_cowork.py` | [cowork-rules-and-limits.md](references/cowork-rules-and-limits.md) |

## Quick start

```bash
python3 scripts/scaffold_cowork.py --type skill --name my-skill --desc "Does X. Use when Y." --path .
python3 scripts/scaffold_cowork.py --type plugin --name my-skill --desc "Does X. Use when Y." --path ./appPackage
python3 scripts/audit_cowork.py ./my-skill --strict --optimize
python3 scripts/package_cowork.py --target ./appPackage --output ./my-skill.zip
```

## Workflow

1. **Create**: Run the one-question-at-a-time [interview](references/interview-protocol.md), confirm layout, run `scripts/scaffold_cowork.py`, then fill in domain logic.
2. **Audit**: Run `scripts/audit_cowork.py` and resolve all errors before delivery.
3. **Package**: Run `scripts/package_cowork.py` to produce a clean `.zip` excluding `evals/` and `tests/`.

## Verification

Run `python3 scripts/audit_cowork.py <target> --strict` and `python3 -m pytest tests` after edits.

## References

- [Interview protocol](references/interview-protocol.md) • [Cowork rules & limits](references/cowork-rules-and-limits.md) • [Audit checklist](references/audit-checklist.md)
- [Optimize determinism](references/optimize-determinism.md) • [M365 Copilot Chat vs. Cowork](references/m365-chat-vs-cowork.md) • [Platform differences](references/platform-differences.md)
