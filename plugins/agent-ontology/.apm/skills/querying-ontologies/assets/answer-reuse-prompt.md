# Prompt: may this saved answer be reused?

Use this for each candidate from `query_ontology.py --op ask` marked `same_question: confirm`. A score is not enough: in testing, questions that asked something different scored as high as true rewordings.

```text
New question: {question}
Saved question: {candidate.question}
Saved summary: {candidate.summary}
Known gap: {candidate.gap_note}
Automatic checks: {candidate.automatic_checks} {candidate.review_reasons}

1. In one sentence each, say what the new and the saved question want to know.
2. Compare them on: subject, what is asked (what, why, how, who, when), scope,
   environment or version, time, and any "not", "only", "except" or limit.
3. Would a complete answer to one fully answer the other, in both directions?
   Any doubt means "different".
4. If they are the same, open every cited claim. Does it support the summary today?
   Resolve each review reason. Show both sides of a dispute. Lead with a human override.

Reply with one of:
- REUSE: same question, and its claims support it.
- UPDATE: same question, but the answer needs current evidence.
- NEW: a different question. Answer from claims. Do not borrow facts from the saved answer.
```
