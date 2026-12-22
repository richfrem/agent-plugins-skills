# Report viewer

## Contents

- [Purpose](#purpose) • [Tabs](#tabs) • [Reviewer workflow](#reviewer-workflow) • [Design rules](#design-rules) • [Rebuild and verify](#rebuild-and-verify) • [Area settings](#area-settings)

## Purpose

`scripts/export_ontology_graph.py` writes one offline HTML report per knowledge area (`ontology.html`). The page has no network calls: BC Sans, the logo and the D3 code are embedded. Open it from disk. All viewer source, D3/Node build tooling (`package.json`, `package-lock.json`), assets (`viewer-template.html`, `elephant-analogy.jpg`, `learning-nodes.*`) and `meta-ontology.mmd` live in `publishing-ontologies/`. Shared core Python utilities (`constants.py`, `yaml_loader.py`, `validate_ontology.py`, `assertions.py`, `overrides.py`, `promotion.py`) resolve from sibling `../building-ontologies/scripts/` automatically.

## Tabs

| Tab | What it is for |
|---|---|
| Overview | What this report is, where it stands, key findings |
| Learn ontologies | Sub-menu rail, one learning topic at a time, and a clickable map of how the topics relate. Topics come from the bundled `learning-nodes.seed.json`; the Area proof topic shows this report's worked example and how it was built |
| Explore graph | Search, perspective, question, type and status filters; a list grouped by type, the graph, and an inspector. Shows the 40 most connected concepts first; "Show all" draws the rest |
| Review queue | Every reviewable item sorted by risk (disputed, blocked, stale, then unreviewed items that serve the most questions). Filters, sortable columns, CSV download |
| Concept details | The full-width inspector: tags, expert override, facts, relationships by type, evidence by source type |

The address bar keeps the state (`#view=explore&concept=...&lens=...`), so a link sent to a colleague opens the same view.

## Reviewer workflow

1. Open Overview. Read the banner: it states the blocking counts.
2. Open the Review queue and take the expert through it riskiest first. Route recorded expert decisions (`validated`, `corrected`, `rejected`) back to `building-ontologies` with the manifest, revision, IDs, evidence and classification (workflow (`building-ontologies` → SKILL.md#workflow)).
3. Use Inspect to read the claim, its source excerpt and the source summary, then record the decision in `review` through the normal route. The report never records decisions.

## Design rules

- B.C. Design System core mode (tokens v5, components v0.8.1), vendored under `scripts/viewer/vendor/bc-gov-design-system/` with a pinned `VERSION.json`. Refresh with `scripts/viewer/sync_design_system.py --from <design system assets dir>`; the build never uses the network.
- Colours come from CSS tokens only; JS reads them with `getComputedStyle`. No raw hex outside `:root` in `viewer.css`.
- Type and state use shape as well as colour (circle, square, diamond, triangle; dashed ring for disputed or blocked).
- Sentence case, plain language, no raw enum values (`humanize()` in `config.js`).
- Never remove the focus ring. Tabs follow the WAI-ARIA tabs pattern. Every graph action is reachable from the list.
- The viewer source is domain neutral. Source categories come from data (below), never from repo names in code.
- **Guide analogy:** the Learn ontologies guide's intro shows a short "blind men and the elephant" framing (each part mistaken for the whole; the ontology joins the parts, ties them to evidence and shows contradictions). Reword any field through `viewer.intro.analogy` (`title`, `lead`, `parts` as `[part, guess]` pairs, `point`), or set `viewer.intro.analogy: false` to hide it. The picture is `assets/elephant-analogy.jpg`, embedded at build time (resized JPEG, about 115 KB); `picture: false` shows the text cards and a small drawn figure instead.
- **First-page overrides & example selection (`first_page.py`):** Areas can override any `intro_text.js` string or `learn_more` list via `viewer.intro` in `ontology-area.yaml`, and pin the worked example via `overview.featured_concept`. Without a pin, `first_page.worked_example` picks the most connected concept with at least two readable quotes (40–220 chars, >= 6 words, starting with a capital, no code characters), preferring validated, then disputed, then concept-naming quotes.

## Main page content

The main page (**Overview**) is written per area in the `overview` block of `ontology-area.yaml`. Without `overview.sections` it falls back to a short page: counts, review status and findings. A page that looks bare next to another area's report usually lacks this block; the template is the same.

```yaml
overview:
  eyebrow: "ORDER FULFILMENT · KNOWLEDGE EXPLORER"   # small line above the title
  title: "Order fulfilment"
  decisions: "Which decisions this ontology supports."  # lead paragraph
  intro_note: "Where this page's summaries come from."  # replaces the default evidence note
  sections:                        # shown in order, before the review status
    - heading: "How an order is fulfilled"
      lead: "One or two plain sentences."
      steps: ["Order placed", "Payment checked", "Parcel sent"]   # optional flow
      items:                       # optional cards
        - {tag: "Policy", kind: documented, label: "Payment first", text: "Orders ship only after payment clears."}
      note: "An open gap or caution."                    # optional callout
      link: {label: "Read the questions and answers", tab: questions}
  findings:                        # cards under "Key findings"; each can open its evidence
    - {kind: unresolved, label: "Unresolved question", text: "Who approves a late refund?", target_id: "assertion:CLM-12", link_label: "Inspect conflict"}
```

- `kind` sets the badge colour: `scope`, `documented`, `configured`, `observed`, `human_reviewed` or `unresolved`.
- `tab` is one of `overview`, `learn`, `questions`, `explore`, `sources`, `review` or `details`.
- A useful order is: what the area brings together, how the main process works, the rules that shape it, who owns what, and what is still undecided.
- Write for someone new to the subject. Section text has no evidence link of its own, so take it from claims or saved answers, and say so in `intro_note`. Put facts that need a direct link in `findings`.
- Do not type counts into the text. The page already shows them, and typed ones go out of date.
- Everything in `overview` is also written to the graph JSON. Keep it within the area's classification.

## Rebuild and verify

Run from the `publishing-ontologies/` skill directory:

```bash
npm install                                  # D3/esbuild viewer toolchain, first time only
node scripts/viewer/build.mjs                # writes assets/viewer-template.html
python3 -m pytest tests -q                 # includes test_viewer_design.py
python3 scripts/export_ontology_graph.py --manifest <area>/ontology-area.yaml
```

`--html-payload slim` shrinks the HTML copy (citations are kept once, on the claim); the JSON file is unchanged. The example area ships without a generated `ontology.html`; generate it on demand.

## Learning topics

Every export includes the skill's learning resource ([schema](../assets/learning-nodes.schema.json), [seed](../assets/learning-nodes.seed.json), map in [meta-ontology.mmd](meta-ontology.mmd)) under `overview.learning`. An area may add or reword topics in `<area>/learning-nodes.override.json`, or a file named by `viewer.learning_override`: menus, nodes and `meta_edges` merge by `id`, the override wins field by field, and a changed `governance` block keeps the earlier one in `governance.history`. A broken override is reported and ignored. Check or extend the seed from `publishing-ontologies/` with `python3 scripts/generate_learning_nodes.py --input <file> [--patch node.json] --mermaid-out references/meta-ontology.mmd --check`. Keep the seed domain neutral; area wording belongs in the override. A node may list `anti_patterns` (`name`, `symptom`, `fix`), shown as cards. Give `epistemic_profile` (certainty and strictness) only to Real-World Nuance topics, where it is the subject; elsewhere it is noise for newcomers. The tab opens with a short purpose statement, three reading steps and one entry card per menu; the map is a draggable force layout seeded from the layered layout, coloured by top-level menu, with link labels shown only for the open topic and every link named in a tooltip and in the text list.

To read the learning topics without any area, write them as a page of their own (from `publishing-ontologies/`): `python3 scripts/export_ontology_graph.py --meta-only` (or `python3 scripts/export_learning_page.py`) writes `outputs/meta-ontology.html` in `publishing-ontologies/`, which is git-ignored; `--out` writes elsewhere and `--input` takes a patched copy of the seed. Never commit the page: the seed, the schema and `references/meta-ontology.mmd` are the tracked sources, and the command warns when the `.mmd` no longer matches the seed. It uses the same offline viewer, shows only the "Learn ontologies" tab, and leaves out the area-proof topic.

## Area settings

## Interactive knowledge exploration (`Ask & explore` and `Sources & evidence`)

Separate **learning** (`Overview`, `Learn ontologies`), **investigation** (`Ask & explore`, `Knowledge graph`), and **governance/audit** (`Sources & evidence`, `Review queue`). All existing `#view=...` deep links remain compatible (`tab-questions` = `Ask & explore`, `tab-explore` = `Knowledge graph`, new `tab-sources` = `Sources & evidence`).

- **Ask & explore:** prominent multiline question input, **`Generate prompt`** as the single primary action (`Copy prompt` appears after generation, with selectable `<textarea>` fallback for `file://`), unanswered-only suggested-question links, searchable **Knowledge questions** list with coverage filter chips (`All`, `Answered`, `Partial`, `Unanswered`, `Disputed`), clear separation of coverage vs human review status, readable answers with clickable claim links, and progressive disclosure of internal IDs.
- **Sources & evidence:** dedicated summary stats, source distribution bars, searchable source inventory (click any source to inspect it), concept evidence coverage matrix, and open conflicts. Missing observed evidence never proves a capability does not exist.
- **Reload report (`↻ Reload report`):** global header button that re-reads the current HTML file from disk (preserving `#view=...`, selected concept, perspective, and filters) with zero backend, polling, or new dependencies. Reloading the HTML does **not** refresh the underlying ontology knowledge; an external agent must run `building-ontologies` / `publishing-ontologies` first. Header metadata displays ontology version, source count, and existing `export_fingerprint` / `graph_mtime_utc` metadata when present.
- **Cached summaries (`answers.json`):** optional companion file matching [answers.schema.json](../assets/answers.schema.json), embedded into `ontology.html` only (leaving `ontology.graph.json` byte-identical). New summaries are flagged `llm_generated` until a human sets `validated`, and badge `Current` vs `Stale` against `export_fingerprint`.
- **Readable knowledge articles:** Keep `summary` concise and readable at full comfortable width, placing status, date, and review metadata beneath the question header rather than competing beside it. Optional structured fields (`table: {headers, rows}`, `bullets: [...]`, `sections: [{heading, text, paragraphs, bullets, table}]`, `improvements: [...]`) are rendered safely via DOM helpers only—never raw HTML or `innerHTML`. Explicitly separate **what is implemented today** (naming actual skills, scripts, and references), **general industry context**, **plain-language terms**, **current gaps or manual steps**, and **suggested future improvements** to the plugin.
- **Progressive disclosure & coverage semantics:** Lead supporting evidence with human-readable claim labels or concept names; keep raw assertion IDs, source revisions, and locators inside a collapsible details block. Distinguish four dimensions inside each expanded answer: **Answer availability**, **Canonical model coverage** (CQ vs ad-hoc), **Evidence completeness**, and **Human review status**. When `gap_note` is present, show a clearly identifiable **Remaining knowledge gaps** section with an **Investigate knowledge gaps** action routing to `building-ontologies`—an answered ad-hoc question does not mean the canonical ontology has been extended.

Optional, in `ontology-area.yaml`:

```yaml
viewer:
  source_categories:
    - {id: ms_learn, label: Microsoft Learn, match: {kind: [microsoft_learn]}}
    - {id: platform, label: Platform guidance, match: {locator_contains: [platform-docs]}}
  expected_categories: [ms_learn, platform]   # missing ones show as one "Evidence gaps" line
```

A source may also carry `category: <slug>` in `sources.yaml`. Without either, the source kind is used.

`query_ontology.py` follows the same settings, so Q&A and the report name the same categories and gaps.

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
    area: "Subject areas"
```

- `families` must be type families the viewer knows (`resource`, `application`, `platform`, `interface`, `capability`, `workflow`, `step`, `function`, `topic`, `policy`, `rule`, `legal`, `access`, `actor`, `schema`, `initiative`, `area`). Unknown families are ignored; a perspective with none left is dropped; `concepts` and `provenance` are reserved keys.
- Do not write these by hand from memory of another area. Find them with the discovery procedure in domain-analysis.md (`building-ontologies` → references/domain-analysis.md#discover-perspectives-and-domains-for-this-area) (`../building-ontologies/scripts/suggest_perspectives.py`), then confirm them with the area's owner.

## Local learning records

On an authorized canonical export, add `--learning-records` to `export_ontology_graph.py --manifest "$manifest"`. This writes a separate local UTF-8 JSONL collection at `outputs/search/learning/records.jsonl`. Exclude the search folder from Git and distribution before enabling. Only the bundled learning cards contribute menu labels, titles, questions, definitions, analogies and key terms. Area overrides disable the projection. No answer bodies, source files or HTML are ingested.

Existing projections refresh on subsequent canonical exports. If `learning_records` is `sync_required`, use managing-vector-db by name after verifying it is installed. Give it the learning directory as consumer root, records.jsonl as input, profile learning and a new learning.npz or learning.sqlite as output. Preview changes and synchronize through that skill. Never repurpose claims.npz or questions.npz. If disabled or unavailable, stop using previous learning hits. This handoff does not invoke another plugin's scripts.
