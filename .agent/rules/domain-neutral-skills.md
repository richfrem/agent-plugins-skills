---
trigger: glob
description: >
  Keep generic skills, their tests, templates and logs free of details from the
  projects they were used on. A project is only a use of a skill; its names and
  settings belong in that project.
globs: "plugins/**/*, references/**/*"
---

# Rule: Domain-Neutral Skills and Logs

## The Law

> **A skill MUST contain only what is true for every user of it.** NEVER write a detail of a project, client or system the skill was used on into the skill or its logs.

## Invariants & Forbidden Actions

1. **No real names.** NEVER put a real project, client, system, repository, person or area name in a skill, its references, scripts, defaults, tests, fixtures, templates, evals, failure logs, evolution log or map-debt entries.
2. **No project-shaped defaults.** Categories, hints, paths and code lists that suit one project MUST be read from that project's own configuration, NEVER built into a script.
3. **Invented examples only.** Examples and fixtures MUST use invented names from an everyday domain, such as order fulfilment or returns.
4. **Generalize the lesson before logging it.** A log entry MUST state the general cause and the fix, for example "a graph built from procedure manuals", not which project it happened in.
5. **Project facts stay in the project.** Real names, settings and results belong in the consuming repository.

## What Is Allowed

- A skill whose stated purpose is a specific domain, platform or vendor MAY name that domain and its public standards, products and documentation. It still MUST NOT name the projects it was used on.
- Public product names MAY appear where the skill supports that product.
- Names of this repository's own plugins, skills and files, and of consumers declared in `AGENTS.md`, are allowed.
- An old name kept for compatibility, such as a renamed flag, MAY stay if it is marked as the old name.

## Evaluation Checklist

- [ ] The diff, including new log rows, was re-read for real names before committing
- [ ] Every example and fixture uses invented names
- [ ] No default or keyword list fits only one project
- [ ] Each new log entry would make sense to someone who has never seen the project
