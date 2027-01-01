# Merge Plugins (`merge-plugins`)

Combines several plugins into one, or renames a plugin or its skills, without losing history, links or safety checks.

## Contents

- [Constraints](#constraints)
- [Workflow](#workflow)
- [What a path search misses](#what-a-path-search-misses)
- [Verification](#verification)
- [References](#references)

## Constraints

- **The owner approves first.** Show the plugin name, the skill names and the tradeoffs, then wait for a yes before moving anything.
- **Map before moving.** Write the JSON map first. Every move and link rewrite reads from it.
- **Never delete a skill on your own judgement.** Folding one skill into another needs the owner's yes for that skill. Its content, test questions and triggers move to the skill that takes it in.
- **History keeps its words.** In decision records, logs and past results, fix links only. Record the change as a new decision, and add a pointer from the old ones.
- **Keep the folder depth** (`plugins/<plugin>/.apm/skills/<skill>/`), so relative paths inside a skill still work.

## Workflow

1. **Should they merge?** Merge plugins that are used together, need the same project or hand over to each other. Keep apart any that are useful alone, or that are replaced as a unit, such as everything for one vendor.
2. **Analyse** what each skill does, which overlap, and which are stubs. Choose names with [the plugin name guide](../create-plugin-guide.md#choosing-the-plugin-name) and the naming reference of `authoring-skills`.
3. **Map.** One entry for each file in `git ls-files`: `old_path`, `new_path`, old and new plugin, old and new skill, `action` (`move`, `rename`, `merge` or `delete`), `reason` and `referenced_by`. Check that every tracked file appears once, and that two files share a `new_path` only when both are marked `merge`.
4. **Find what runs from the old folders:** scheduled jobs, services, open viewers and editor tasks. A running program can fail as soon as its files move, because it may read templates or modules later. Agree with the owner when to stop each one and who restarts it, before the move.
5. **Stop for approval.** Show the map's totals, the names, the tradeoffs and the programs from step 4.
6. **Move** with `git mv` on a new branch. Fold the README, `apm.yml` and `plugin.json` into one of each. Check that the `license` matches the repository's `LICENSE`, and don't copy it from one of the old plugins.
7. **Rewrite** links and paths from the map: resolve each relative link from the file's old place, then write it again from the new one. Then fix the cases in the next section by hand.
8. **Explain it where people look:** the plugin README, the root `README.md` and `AGENTS.md`, architecture pages, and any diagram that shows an old name. Re-render those diagrams.
9. **Verify**, then restart or reinstall the programs from step 4.

## What a path search misses

| Where | What goes wrong |
|---|---|
| A safety list or boundary test that names plugins or skills | It still passes, and no longer protects anything. Add the new names, and keep the old ones where they block something |
| A test that skips itself when an old folder is missing | It never runs again |
| A test runner that picks an interpreter or settings by skill name | Tests are skipped without an error |
| Skill names in descriptions, such as "Not for X (use `old-name`)" | Requests go to a skill that doesn't exist |
| Results stored under a skill's name | A renamed skill starts a new history. Say so |
| Installed copies, project and global | Old skill names stay until they are removed |

## Verification

1. No `old_path` is left on disk, and every `new_path` is tracked.
2. Search again for every old path, plugin name and skill name, with other spellings. Each hit left is history, or is explained.
3. Every relative link and heading anchor resolves, and so does every written repository path.
4. The tests pass, and the same number ran as before.
5. `audit_plugin_structure.py` and `audit.py --path` pass on the merged plugin.
6. Install it into an empty folder with `packaging-with-apm`, count the skills, and load each script from the installed copy.
7. Run the searches and link checks again after the last edit, not only after the move.

## References

- [create-plugin-guide.md](../create-plugin-guide.md) — Plugin names, manifests and layout.
- [acceptance-criteria.md](../acceptance-criteria.md) — Merge acceptance criteria.
- [fallback-tree.md](../fallback-tree.md) — What to do when a merge goes wrong.
