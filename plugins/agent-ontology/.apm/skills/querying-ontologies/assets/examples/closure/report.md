# Can a case close without approval?

Fictional registry · Example · 2025-06-01 · R1 · public

## Contents

[Rules](#rule-by-path) · [Discrepancies](#discrepancies-and-unknowns) · [Workflow](#workflow) · [Information flow](#information-flow) · [Evidence](#evidence-by-layer) · [Coverage](#source-coverage) · [Replacement review](#replacement-review)

## Rule by path

|Path|Condition|Policy|Local check|Assessment|Overstatements|Observed|
|---|---|---|---|---|---|---|
|Screen|No recorded approval and no hold|A-P1|blocks|supported|—|unknown|
|Screen|Recorded approval and active hold|unknown|blocks|undocumented candidate|—|unknown|
|Batch|No recorded approval and no hold|A-P1|passes|contradicted|A-T1, A-S1|unknown|
|Batch|Recorded approval and active hold|unknown|blocks|undocumented candidate|—|unknown|

## Discrepancies and unknowns

- **Screen / Hold** undocumented candidate. Inspect A-F1, A-D1, A-D2. Deployment unknown. Unresolved calls —. Contrary authority —.
- **Batch / Approval** contradicted. Inspect A-C1, A-B1, A-D1, A-D2. I1 upstream screening and deployment unknown. Unresolved calls —. Contrary authority —.
- **Batch / Hold** undocumented candidate. Inspect A-C1, A-B1, A-D1, A-D2. I1 upstream screening and deployment unknown. Unresolved calls —. Contrary authority —.

## Workflow

```mermaid
flowchart LR
    A-F1 -->|A-F1 Approval| Rejected
    A-F1 -->|A-F1| A-D1
    A-D1 -->|A-D1 Hold| Rejected
    A-D1 -->|A-D1| A-D2
    A-D2 -->|A-D2| Closed
    A-C1 -->|A-C1| A-B1
    A-B1 -->|A-B1| A-D1
```

## Information flow

```mermaid
flowchart LR
    Partner -->|A-I1| Registry
```
- A-I1 · Nightly file · reference, event · upstream validation unknown

## Evidence by layer

### Normative

- **A-P1** (P1) Recorded supervisor approval is required before every closure, including imports. — EXTRACTED · Direct passage at P1 within the supplied edition · unreviewed

### Procedural

- **A-M1** (M1) Obtain supervisor approval and click Close. — EXTRACTED · Direct passage at M1 within the supplied edition · unreviewed
- **A-T1** (T1) Slide 1. The system always blocks unapproved closure. — EXTRACTED · Direct passage at T1 within the supplied edition · unreviewed

### Reported

- **A-S1** (S1) Every route uses the same approval check. — EXTRACTED · Direct passage at S1 within the supplied edition · unreviewed

### Implemented

- **A-F1** (F1) IF approval IS NULL THEN reject_request; ELSE close_case(); END IF; — EXTRACTED · Static reading of F1 only. Reachability and deployment require separate verification · unreviewed
- **A-B1** (B1) void nightly(Event e) { if ("CLOSE".equals(e.type)) close_case(); } — EXTRACTED · Static reading of B1 only. Reachability and deployment require separate verification · unreviewed
- **A-I1** (I1) {"producer": "Partner", "consumer": "Registry", "purpose": "Status update", "trigger": "Nightly file", "fields": ["reference", "event"], "validation": "unknown", "transformations": "unknown", "owner": "unknown", "retries": "unknown", "errors": "unknown"} — EXTRACTED · Direct passage at I1 within the supplied edition · unreviewed
- **A-D1** (D1) PROCEDURE close_case IS BEGIN IF active_hold THEN reject_request; ELSE set_state('CLOSED'); END IF; END; — EXTRACTED · Static reading of D1 only. Reachability and deployment require separate verification · unreviewed
- **A-D2** (D2) CREATE TABLE cases (approval VARCHAR(20) NULL, state VARCHAR(20)); -- Scoped inventory: no triggers or additional constraints. — EXTRACTED · Static reading of D2 only. Reachability and deployment require separate verification · unreviewed
- **A-C1** (C1) nightly.entry=nightly — EXTRACTED · Static reading of C1 only. Reachability and deployment require separate verification · unreviewed

### Observed

Unknown

## Source coverage

|ID|Revision|Locator|Quality|
|---|---|---|---|
|B1|R1|evidence/nightly.java#L1|located|
|C1|R1|evidence/batch.conf#L1|located|
|D1|R1|evidence/package.plsql#L1|located|
|D2|R1|evidence/schema.sql#L1|located|
|F1|R1|evidence/form.plsql#L1|located|
|I1|R1|evidence/interface.json#L1|located|
|M1|R1|evidence/manual.docx#table=2/row=2/cell=2|located|
|P1|R1|evidence/policy.pdf#page=1/section=4|located|
|S1|R1|evidence/interview.txt#L1|located|
|T1|R1|evidence/slide.md#L1|located|

## Replacement review

All decisions are pending. No requirement IDs have been assigned.

### Review1 · proposed target · preserve

Policy owner — Confirm the rejection message. Risk — Unapproved closure.

Current checks — Screen (blocks). Evidence A-D1, A-D2, A-F1, A-P1.

**Given** No recorded approval and no hold

**When** Clerk clicks Close

**Then** Reject closure.

### Review2 · proposed target · correct

Policy owner — How should the partner receive a rejection and retry? Risk — Unapproved closure.

Current checks — Batch (passes). Evidence A-B1, A-C1, A-D1, A-D2, A-P1.

**Given** No recorded approval and no hold

**When** Partner CLOSE reaches handler

**Then** Reject closure.

### Review3 · characterization · investigate

Policy owner — Should holds block closure, what exceptions exist and who may release a hold? Risk — Loss of an undocumented safeguard.

Current checks — Screen (blocks), Batch (blocks). Evidence A-B1, A-C1, A-D1, A-D2, A-F1.

**Given** Recorded approval and active hold

**When** Either route requests closure

**Then** R1 rejects closure.

Review for impact only — B1, C1, D1, D2, F1, I1, M1, P1, S1, T1

