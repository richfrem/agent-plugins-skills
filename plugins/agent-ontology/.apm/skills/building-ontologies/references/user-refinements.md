# User refinements: where each correction goes

A person knows things the sources do not say. Record each edit in one place with one command, so a rebuild keeps it.

| The user says | Do this | Stored in |
|---|---|---|
| "X is really called Y", "X is part of Z", "X means ..." | `python3 scripts/apply_corrections.py add --area-dir <area> --node ID --statement "..." --full-name ... --alias ... --rel part_of:resource:Z --by NAME --date YYYY-MM-DD` | `corrections.json`, `aliases.json`, `concept_descriptions.json`, human-override claims |
| "That node is the wrong type" or "wrong name" | `scripts/retype_nodes.py` (add `--allow-merge OLD_ID` to join an existing node) | `history/retype-ledger.json`; the old name becomes an alias |
| "That is a workflow, not an application" | Edit `node-kinds.json`, add the id to `locked` | `node-kinds.json` |
| "That claim is wrong" | `overrides.json` (targets claim ids) | `overrides.json` |
| "Add a group or change how things are grouped" | Update the area's domain model, then retype or set kinds | `domain-model.md` |

Corrections win over mined claims. Never set `review.outcome`; that is the expert's decision. After any edit, validate with `--strict-provenance`, re-export, and run the graph audit if the edit adds links.

**Every catch is also a lesson.** When a user spots a mistake, fix it with the command above, then decide whether it is a one-off or a gap. If it could happen again on another node or area, add a row to "Catches from user review" in [domain-analysis.md](domain-analysis.md) with its cause and a standing check, and say so in your reply. Write the row with invented names; the real ones stay in the area.
