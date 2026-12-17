# Report viewer

## Contents

- [Purpose](#purpose) • [Tabs](#tabs) • [Reviewer workflow](#reviewer-workflow) • [Design rules](#design-rules) • [Rebuild and verify](#rebuild-and-verify) • [Area settings](#area-settings)

## Purpose

`scripts/export_ontology_graph.py` writes one offline HTML report per knowledge area (`ontology.html`). The page has no network calls: BC Sans, the logo and the D3 code are embedded. Open it from disk.

## Tabs

| Tab | What it is for |
|---|---|
| Overview | Introduction (what an ontology is, why it matters, how this report was built, a real example, learn more), where it stands, key findings, questions; more detail collapsed |
| Explore graph | Search, perspective, question, type and status filters; a list grouped by type, the graph, and an inspector. Shows the 40 most connected concepts first; "Show all" draws the rest |
| Review queue | Every reviewable item sorted by risk (disputed, blocked, stale, then unreviewed items that serve the most questions). Filters, sortable columns, CSV download |
| Concept details | The full-width inspector: tags, expert override, facts, relationships by type, evidence by source type |

The address bar keeps the state (`#view=explore&concept=...&lens=...`), so a link sent to a colleague opens the same view.

## Reviewer workflow

1. Open Overview. Read the banner: it states the blocking counts.
2. Open the Review queue and take the expert through it riskiest first (SKILL.md step 6).
3. Use Inspect to read the claim, its source excerpt and the source summary, then record the decision in `review` through the normal route. The report never records decisions.

## Design rules

- B.C. Design System core mode (tokens v5, components v0.8.1), vendored under `scripts/viewer/vendor/bc-gov-design-system/` with a pinned `VERSION.json`. Refresh with `scripts/viewer/sync_design_system.py --from <design system assets dir>`; the build never uses the network.
- Colours come from CSS tokens only; JS reads them with `getComputedStyle`. No raw hex outside `:root` in `viewer.css`.
- Type and state use shape as well as colour (circle, square, diamond, triangle; dashed ring for disputed or blocked).
- Sentence case, plain language, no raw enum values (`humanize()` in `config.js`).
- Never remove the focus ring. Tabs follow the WAI-ARIA tabs pattern. Every graph action is reachable from the list.
- The viewer source is domain neutral. Source categories come from data (below), never from repo names in code.
- **First-page overrides & example selection (`first_page.py`):** Areas can override any `intro_text.js` string or `learn_more` list via `viewer.intro` in `ontology-area.yaml`, and pin the worked example via `overview.featured_concept`. Without a pin, `first_page.worked_example` picks the most connected concept with at least two readable quotes (40–220 chars, >= 6 words, starting with a capital, no code characters), preferring validated, then disputed, then concept-naming quotes.

## Rebuild and verify

```bash
npm install                                  # skill root, first time only
node scripts/viewer/build.mjs                # writes assets/viewer-template.html
python3 -m pytest scripts -q                 # includes test_viewer_design.py
python3 scripts/export_ontology_graph.py --manifest <area>/ontology-area.yaml
```

`--html-payload slim` shrinks the HTML copy (citations are kept once, on the claim); the JSON file is unchanged. The example area ships without a generated `ontology.html`; generate it on demand.

## Area settings

Optional, in `ontology-area.yaml`:

```yaml
viewer:
  source_categories:
    - {id: ms_learn, label: Microsoft Learn, match: {kind: [microsoft_learn]}}
    - {id: platform, label: Platform guidance, match: {locator_contains: [public-cloud-techdocs]}}
  expected_categories: [ms_learn, platform]   # missing ones show as one "Evidence gaps" line
```

A source may also carry `category: <slug>` in `sources.yaml`. Without either, the source kind is used.

`query_ontology.py` follows the same settings, so Q&A and the report name the same categories and gaps. One exception: an area with no `source_categories` that holds vendor or platform guidance for an Azure landing zone keeps the built-in buckets described in [answering-knowledge-questions.md](answering-knowledge-questions.md#source-categories).

### Per-area perspectives and labels

The Perspective chips are presets for "Types shown". The viewer ships neutral defaults and hides any perspective whose type families hold no concept in the loaded area. An area describes itself in its own words:

```yaml
viewer:
  perspectives:                      # replaces the defaults; "All concepts" is always first
    - {key: network, label: "Networks and connectivity", families: [resource, platform, interface]}
    - {key: guardrails, label: "Guardrails and policies", families: [policy, rule, access]}
  provenance_label: "Evidence and claims"   # optional; the always-last sources view
  family_labels:                     # optional; renames a type in the chips and the list
    schema: "Data models"
    area: "Landing zone domains"
```

- `families` must be type families the viewer knows (`resource`, `application`, `platform`, `interface`, `capability`, `workflow`, `step`, `function`, `topic`, `policy`, `rule`, `legal`, `access`, `actor`, `schema`, `initiative`, `area`). Unknown families are ignored; a perspective with none left is dropped; `concepts` and `provenance` are reserved keys.
- Do not write these by hand from memory of another area. Find them with the discovery procedure in [domain-analysis.md](domain-analysis.md#discover-perspectives-and-domains-for-this-area) (`scripts/suggest_perspectives.py`), then confirm them with the area's owner.
