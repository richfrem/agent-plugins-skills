---
trigger: glob
description: Universal dependency management rules for Python and agent services.
globs: "requirements*.txt, requirements*.in, Dockerfile, pyproject.toml, apm.yml, apm.lock.yaml"
---

## The Law

All dependencies MUST be declared in tiered requirements and compiled/locked deterministically; NEVER install unpinned packages ad hoc.

## 🐍 Python Dependency Rules (Summary)

### Non-Negotiables
1. **No manual `pip install`** — all changes go through `.in` → `pip-compile` → `.txt`.
2. **Commit `.in` + `.txt` together** — the `.in` is intent, the `.txt` is the lockfile.
3. **Service sovereignty** — every agent service owns its own `requirements.txt`.
4. **Tiered hierarchy** — Core (`requirements-core.in`) → Service-specific → Dev-only.
5. **Declarative Dockerfiles** — only `COPY requirements.txt` + `RUN pip install -r`. No ad-hoc installs.
6. **Security floors use `>=`** — pin advisory floors in `.in` files as `pkg>=X.Y.Z`, never `==`.
7. **CVE response** — raise the floor in the owning `.in` file, run `pip-compile` (core first, then services that `-r` it), rebuild and verify the affected container.
8. **Self-contained skills** — each script lives once, inside the skill that uses it; no plugin-root shared scripts, no copy manifest, no symlinks.
9. **Agent Orchestration** — cross-plugin coordination uses skill delegation via the prompt loop, not direct script execution.

## 📦 Agent Package Dependencies (APM)

10. **`apm.yml` + `apm.lock.yaml` are a pair** — `apm.yml` is intent, `apm.lock.yaml` is the lockfile; commit them together, like `.in` + `.txt`. Never edit the lockfile by hand.
11. **Pinned refs only** — every APM dependency pins `#<tag>` or `#<commit-sha>`; update deliberately with `apm outdated` / `apm update`, never floating refs.
12. **Reproducible CI** — CI installs with `apm install --frozen`, which refuses when the lockfile and `apm.yml` disagree.
13. **The APM CLI is a pinned dev dependency** — `apm-cli==<version>` in the `packaging-with-apm` skill's `requirements-dev.in` (the skill documents the install step), compiled with `pip-compile`; upgrade it only after re-verifying APM behaviour.
14. **Skill Python dependencies are not installed by APM** — a skill with third-party imports keeps its own requirements file inside the skill (or documents the install step); plugin-root `requirements.txt` files are not deployed with skills.
    - **Runtime vs test tiers:** runtime imports go in the skill's `requirements.in` (compiled to `requirements.txt`); test-only tooling such as `pytest` goes in `requirements-dev.in` with `-c requirements.txt` so dev tools never move a runtime pin, compiled to `requirements-dev.txt`. Commit each `.in` with its `.txt`.
    - **Run with the declared environment:** run a skill's scripts and tests with an interpreter that has its requirements installed; a bare system `python3` may lack `PyYAML` or `pytest` (exit `2` "PyYAML is required" is an environment problem, not a skill defect).
    - **Compiler:** `pip-compile` is preferred; if it fails on the local `pip` version, `uv pip compile --output-file <txt> <in>` is an accepted equivalent, and the generated header records which tool was used.

## 🔍 Vulnerability Scanning Tools (Third-Party, Pinned)

Scanners that check dependencies, images and platform components for known vulnerabilities are **dev/audit tools**, not runtime dependencies. They are installed from official releases (not ad-hoc `pip install` into a shared environment) and every use is recorded.

15. **Record tool and database** — for each scan record the tool version, the vulnerability-database date, the target and the exit code in the run's evidence file. A failed or empty scan is not a clean result.
16. **Candidates, not proof** — scanner and CVE output are candidates. Platform patch state (Oracle CPU/PSU, WebLogic/Forms, JRE builds) needs owner-supplied evidence such as `opatch lsinventory`; without it report `POTENTIAL - VERSION UNVERIFIED`.
17. **Offline and local first** — scan authorized inputs locally; only the public vulnerability database is downloaded. Do not send restricted source or images to hosted services (for example CodeRabbit) without written owner approval.
18. **Register the tools** — add each scanner to the project's tool table below, with the exact version and how it is run.

| Tool | Scope | Notes |
|---|---|---|
| OSV-Scanner | manifests, lockfiles, SBOMs | open source |
| Trivy | container images, filesystems, IaC | OS and language packages; does not know Oracle middleware patch sets |
| Syft + Grype | SBOM and match | JAR names may hide patched builds |
| OWASP Dependency-Check | Java JARs by CPE | noisy; confirm manually |
| Dependabot | GitHub-hosted manifests | alerts only; needs a manifest |
| CodeQL, Semgrep | code-level defects | not a CVE feed |

Method: the `forensic-code-auditor` skill, `references/known-vulnerability-scanning.md`.

## Invariants & Forbidden Actions

- NEVER add unpinned or untracked dependencies.
- ALWAYS regenerate lockfiles when dependency manifests change.

## Evaluation Checklist

- [ ] Dependencies pinned in manifest
- [ ] Lockfile updated and verified
- [ ] Scanner tool version and database date recorded for each scan
