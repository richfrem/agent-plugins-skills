# Can a case close without supervisor approval?

**In fictional release R1, yes, conditionally.** A partner CLOSE event reaching the nightly handler could close an unheld case without recorded approval. A clerk using the screen would be stopped. This is a static comparison. No production use or upstream screening was observed.

![Screen and nightly paths differ before the shared hold check](closure.svg)

[Editable diagram](closure.mmd) · [Generated review](../assets/examples/closure/report.md) · [Machine-readable report](../assets/examples/closure/report.json) · [Method](operational-discovery.md)

## Evidence for the answer

| Evidence | Verified location and interpretation |
|---|---|
| [P1](../assets/examples/closure/evidence/policy.pdf) | 2025 edition, printed and PDF page 1, section 4 requires recorded supervisor approval for all closures including imports. |
| [M1](../assets/examples/closure/evidence/manual.docx) | Table 2, row 2, cell 2 tells clerks to obtain approval and click Close. |
| [T1](../assets/examples/closure/evidence/slide.md) and [S1](../assets/examples/closure/evidence/interview.txt) | Slide 1 and interview line 1 overstate enforcement. The inspected local routes do not share an approval check. |
| [F1](../assets/examples/closure/evidence/form.plsql) | Line 1 rejects missing approval before calling close_case. |
| [I1](../assets/examples/closure/evidence/interface.json), [C1](../assets/examples/closure/evidence/batch.conf) and [B1](../assets/examples/closure/evidence/nightly.java) | Line 1 of each identifies the nightly partner file, configured entry point and direct CLOSE call. Upstream validation is unknown. |
| [D1](../assets/examples/closure/evidence/package.plsql) and [D2](../assets/examples/closure/evidence/schema.sql) | Line 1 of each shows the active hold check, CLOSED write, nullable approval and scoped absence of further triggers or constraints. |

The local result rests on positive evidence of the call, write and supplied constraint inventory. Ask the integration owner whether an upstream validator screens every event. Ask the policy owner who may release a hold, whether exceptions exist and whether the replacement should retain that undocumented check. The hold test characterizes R1 only.

## Reproduce offline

Run from the `querying-ontologies/` skill directory with `requirements.txt` (`PyYAML`) installed and `pdftotext` on `PATH` for the policy check. Use an isolated copy because `finalize` generates the graph and HTML.

```sh
work=$(mktemp -d)
cp -R assets/examples/closure "$work/area"
python3 ../building-ontologies/scripts/workflow_gate.py finalize --manifest "$work/area/ontology-area.yaml" --no-wave
python3 scripts/query_ontology.py --manifest "$work/area/ontology-area.yaml" --query Closure --json
python3 scripts/modernization.py "$work/area" --trace P1 > "$work/R1.json"
python3 scripts/modernization.py "$work/area" --trace D1 --markdown
```

Expect 36 nodes, 55 edges and ten assertions. Open the generated outputs/ontology.html in Explore graph, search Closure, choose Sources and claims, filter by Claim and select a supporting source. The separate report includes the decision matrix, diagrams and pending tests. P1 identifies M1, T1, F1, B1, D1 and I1 among review targets. No automatic edits follow.

Run `python3 -m pytest scripts/test_modernization.py -q -rs` with requirements-dev.txt installed. The R2 test adds an approval check to D1 in a temporary copy and updates its source revision, citation and scoped interpretation. Batch approval changes from contradicted to supported. R1 remains intact and observation stays unknown. Optional browser tests use DISCOVERY_BROWSER=1 with Playwright and Chrome. Remove only the disposable copy after review.
