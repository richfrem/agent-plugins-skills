# M365 Copilot Chat vs. Cowork Compatibility

Use this guide when a skill may be used in **Microsoft 365 Copilot Chat** as well as **Copilot Cowork**.

## Contents

- [Runtime comparison](#runtime-comparison)
- [Designing for both](#designing-for-both)
- [Fallback pattern](#fallback-pattern)

## Runtime comparison

| Capability | Copilot Cowork | M365 Copilot Chat |
|---|---|---|
| Instruction & reference reading (`SKILL.md`, `references/*.md`) | Yes | Yes |
| Linux x86_64 command sandbox (bash, Python 3.12, `soffice`, `pandoc`) | Yes (with `/tmp` & viewer caveats) | **No** — no local Linux runtime |
| Local file output to OneDrive task folder | Yes | Limited to chat responses / connectors |
| Remote MCP connectors (declared in `manifest.json`) | Yes | Yes (user-authorized) |
| 20-companion-file & extension allowlist | Yes | Yes (same M365 app package rules) |

## Designing for both

1. **Instructional skills** work in both environments with zero changes.
2. **Scripted skills** only run their Python/shell scripts in Cowork (not Chat). If Chat compatibility is required:
   - Expose deterministic backend operations via a **remote MCP connector** declared in `manifest.json`, **or**
   - Document a clear **Chat fallback** in `SKILL.md` / `references/` explaining what the agent can still do with reasoning vs. what requires Cowork or an MCP tool.
3. **Never** ship a Chat-targeted skill that silently assumes `python3`, `pandoc`, or `soffice` is available.

## Fallback pattern

In `SKILL.md` or a reference, include a short rule:
> *If no command/sandbox tool is available (e.g., M365 Copilot Chat), do not claim a script ran. Either call the declared MCP connector or state clearly that local script execution requires Copilot Cowork.*
