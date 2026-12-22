# Correcting Knowledge & Continuous Source Maintenance

Use this workflow when ad hoc Q&A, review, or onboarding uncovers a **stale claim**, **contradictory guidance**, **outdated skill/guardrail assumption**, or **evidence gap** — and the user asks to fix, reconcile, or update the knowledge.

Ordinary Q&A stays **read-only** (see [querying-ontologies/references/answering-knowledge-questions.md](../../querying-ontologies/references/answering-knowledge-questions.md)). Enter this workflow only when the user asks to investigate, reconcile, or correct a finding.

---

## 1. Capture the Finding

Before editing any file, record the exact scope of the issue:
- **Affected concept & assertion IDs** (from `../querying-ontologies/scripts/query_ontology.py --json`)
- **Exact source locators and revisions** (`source_id`, file path / URL, line numbers, revision)
- **Root layer of the error:** Is the defect in:
  1. An **ontology claim** (misstated assertion, stale revision, missing scope)?
  2. An **owned source document or skill reference** (conflicting runbook or outdated table)?
  3. An **executable guardrail, validator, or template** (missing or inverted rule)?
  4. An **inference in a generated answer** (over-claiming from a skill or inventory)?

---

## 2. Verify Against the Right Authority

Check each distinct claim type against its primary authority — never collapse them into one assertion:

| Claim Type | Primary Authority | What It Does **Not** Prove |
|---|---|---|
| **Vendor / product behavior** | Current official vendor docs (e.g. Microsoft Learn) with effective date and scope | That the platform or workload uses that mode |
| **Platform policy / guardrail** | Authoritative policy definitions, assignments, or platform docs (for example the platform team's published guardrails) | That a local skill pattern is platform-mandated |
| **Skill / module pattern** | Owned skill references, templates, and static guardrail scripts | That the platform requires it or the workload deployed it |
| **Workload configuration** | Committed Terraform / IaC / app config | That the live subscription matches |
| **Observed deployment** | Live subscription/subnet/resource exports or `az` inspection receipts | Uninspected properties (e.g., a resource list showing an AppGW + WAF policy does **not** prove subnet delegation, private-only frontend, or WAF association) |

If primary evidence resolves only part of a conflict, fix that part and explicitly leave the remaining question open.

---

## 3. Fix Authoritative Sources Where Authorized

Respect repository ownership, branch, and worktree conventions:
- **Owned repositories / skills:** Work on a feature branch or isolated worktree (never commit directly to `main`). Update the stale reference so it states the exact rule and applicability scope, then **grep related templates, scripts, guardrails, and examples** for the same assumption.
- **Guardrail / template / validator changes:** Add a focused regression test covering both the failing assumption and the compliant configuration.
- **External or unauthorized sources:** Do not edit files outside authorized scope. Record the exact proposed edit and handoff target instead.

---

## 4. Update the Knowledge Area (Preserve History)

Reuse existing workspace, assertion, provenance, and review tooling (`scripts/workspace.py`, `scripts/assertions.py`, `../publishing-ontologies/scripts/export_ontology_graph.py`):
- **Register any newly verified primary sources** in `sources.yaml` with exact `locator`, `revision`, `kind`, and `export_classification`.
- **Record separate, scoped assertions** in `assertions.json` — keep vendor requirements, platform policy, local skill guidance, and observed deployment in distinct assertions with exact `evidence_refs` and excerpts.
- **Preserve history:** Never silently delete prior assertions or conflict history. Use `supersedes` (or keep the original conflict assertion linked) to show what changed and why.
- **Human review boundary:** Agents may record `agent_proposed` or `parser` evidence supporting a correction and mark changed claims for re-review (`review: null` / unreviewed). **Never** fabricate `review.outcome: validated` or BAE/SME override records — those require an actual human decision.

---

## 5. Regenerate, Re-Query, and Verify Before/After

1. Validate the ontology and assertions, then regenerate `outputs/ontology.graph.json` and `outputs/ontology.html` via:
   ```bash
   python3 ../publishing-ontologies/scripts/export_ontology_graph.py --manifest <path/to/ontology-area.yaml>
   ```
2. Re-run the exact ad hoc question through `../querying-ontologies/scripts/query_ontology.py --manifest <path/to/ontology-area.yaml> --query "<term>" --json`.
3. Synthesize the updated answer and verify it:
   - Uses the corrected primary authority and reconciled local references,
   - Preserves the history of the prior disagreement,
   - Explicitly lists what remains unverified and which claims still await human review.
4. Report changes **by repository** (skill repo, source repo, knowledge-area artifacts) so every edit remains traceable.

---

## 6. Continuous Improvement Loop (Turning Conflicts into Permanent Safeguards)

Every conflict, stale claim, or evidence gap encountered during Q&A is a compounding signal, not a one-off annoyance:
1. **Check for sibling drift:** When one reference has a stale assumption (e.g., subnet delegation = `none`), scan sibling skills, templates, and static checkers in the same plugin for the same assumption.
2. **Promote recurring rules to deterministic checks:** If a verified requirement can be checked statically (for example, in `check_guardrails.py` or `validate_ontology.py`), add a deterministic rule + regression test so future edits cannot reintroduce the mistake.
3. **Log the friction & fix:** Record the conflict, root cause, and fix in the skill's source repository: its `evolution-log.md` (and `map-debt.md` if any part is deferred or requires external platform confirmation). Describe the general cause; never name the project, its systems or its area.
4. **Tighten evidence discipline:** If a gap stemmed from over-broad claims (e.g., treating a resource inventory as proof of subnet delegation), split the assertion into finer verifiable claims so future Q&A surfaces the exact gap immediately.
