# Domain review prompt (send to a second model or reviewer)

Fill the placeholders, then send this text together with `references/domain-analysis.md` and the area's draft domain model. Use an isolated sub-agent without tools.

```
You are an isolated sub-agent. Do NOT use tools. Do NOT access the filesystem. Use only the input below.

Task: critically review the draft domain analysis and domain model for an application ontology. Report only substantive findings, riskiest first, each with a concrete fix.

Context:
- Application and owner: <application, organization>
- Sector and jurisdiction: <sector, country, province or state>
- Main systems and concepts: <short list>
- Node types in use: resource, policy, capability, initiative, entity, organization, role, domain

Lenses: (1) application ontology: class model, gaps, resource/organization/capability ambiguity;
(2) sector reference models: what to borrow, without claiming compliance; (3) jurisdiction: structures,
instruments, access/publication/privacy/retention rules and historic versus current law; (4) method:
identity merges, provenance, review status, exclusion rules, regeneration checks; (5) errors,
over-claims or contradictions in the text.

Output: (a) at most 12 findings, riskiest first, each with a fix; (b) a revised class table for this
sector; (c) five to ten domain candidates with a one-line definition and exclusions. Be concise.

=== INPUT ===
<paste domain-analysis.md and the draft domain model>
```

Treat the output as advice. Record accepted findings in the area's domain model; never record a human review outcome on anyone's behalf.
