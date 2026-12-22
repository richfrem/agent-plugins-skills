# Resolving unknowns before asking the user

When a name, acronym, type or link is unclear ("is a desk order a screen or a process?", "what is DOR?"), look it up in the area's own knowledge first. Ask the user only for what the sources do not say.

## Steps

1. **Run the lookup.** One command shows what the ontology says and what the documents say:

   ```bash
   python3 scripts/lookup_term.py --area-dir <area> --repo-root . --term "desk order" --docs inputs/manuals
   ```

   Search the plain term, then its acronym, then a longer form ("DOR", "desk order referral").
2. **Read all three layers.** Matching nodes (their ids show the type the extractor chose), descriptions and aliases, and claim excerpts. Then the document snippets, which are the primary evidence.
3. **Decide from the text, not the name.** Look for how the document uses the word:
   - "click the X button", "on the X screen", "tab" point to a screen or a function;
   - "how to X", "steps to X", "X procedure" point to a workflow;
   - "X is a type of order/document/form" or a code list (`DOR = Desk order`) points to an entity or document type;
   - "staff", "office", "department" point to an organization; "must", "only when" point to a rule.
4. **Give the answer with evidence.** Quote the file and the sentence. State what is certain and what is inferred.
5. **Record it.** A name, type or link that the sources settle goes in with `scripts/apply_corrections.py add` (or `retype_nodes.py` for a type change), citing the document. If the sources are silent or disagree, list it as unresolved and ask the user one short question.
6. **Add a catch** to [domain-analysis.md](domain-analysis.md) when the same kind of mistake could recur.

## Q&A pass after each ingest

Run `scripts/audit_graph.py --manifest <area>/ontology-area.yaml`. Its "Thin systems" section lists three things; work through each one with the steps above, not by guessing:

- **Screens and tabs with no `part_of` parent** (names ending Screen, Tab, Button, Inbox, Toolbar, Window, Menu, Page, Form, Dialog, Panel): find the sentence that says which application the screen sits in, and link it.
- **Descriptions that only repeat the name**: look the term up and write what it is, who runs it and how it connects.
- **Systems with one link**: usually fine; check each one whose parent is unclear, and any shared tool (Outlook, SharePoint, the sign-in service) linked to only one app.

Also check ownership. A system in the inventory that belongs to an owner outside the ones allowed for this area stays only if an allowed owner's record lists it; run `scripts/filter_inventory_scope.py --area-dir <area> --inventory <app-inventory.json> --source-prefix <inventory-source-id-prefix> --allow-owner <CODE>` after every inventory ingest (`--dry-run` first; it writes `history/scope-filter.json`, and also keeps a system that a manual supports). If a kept system still looks foreign (listed by an in-scope system but owned by someone else), ask the user.

## Rules

- Search before asking. A question the sources answer wastes the user's time.
- The model's own knowledge is background only. Never record it as a source fact; see [guided-ingestion.md](guided-ingestion.md) for adding unverified background as a labelled source.
- A hit in a generated page that repeats the whole manual (for example a navigation list) proves nothing; read the topic page itself.
- `query_ontology.py --query "<term>" --json` gives the full ranked candidate list when `lookup_term.py` shows too little.
