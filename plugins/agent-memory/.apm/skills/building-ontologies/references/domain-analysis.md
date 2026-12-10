# Domain analysis: deciding what kind of thing each concept is

Typing and domain choice are judgements, not lookups. Scripts profile the graph and apply an approved map; an agent proposes; a person approves. Run this analysis when an area starts, after each ingest wave that adds many nodes, and before a release. Without it, every named thing drifts into `resource` and the Technologies view fills with roles, offices, documents and page titles.

## Contents

1. [Classes](#classes) and [subtypes](#subtypes-and-classes-without-a-claim-type)
2. [Classify the referent](#classify-the-referent-not-the-label)
3. [Procedure](#procedure)
4. [Domain decomposition review](#domain-decomposition-review) (any application or sector)
5. [Applying changes safely](#applying-changes-safely)

## Classes

Describe the model to business readers in the plain words below (the Palantir pattern: things, actions, rules, goals, links). Keep the architecture terms out of reports and the viewer. Claim types stay few; `kind` in `node-kinds.json` gives the plain-language split.

| What business users see | Claim type | Kind (`node-kinds.json`) | Notes |
|---|---|---|---|
| **Things: people and groups** | `organization`, `role` | | Judge, Registry Clerk, court location, team |
| **Things: court records** | `entity` | | Case or file, hearing, order, document, form, notice |
| **Things: systems** | `resource` | `application`, `platform` (tool), `interface` | CEIS, JASPER; Oracle, BCeID; the interface between two systems. A system is an ordinary thing; there is no separate technology layer |
| **Actions: workflows** | `capability` | `workflow`, `step`, `function` | A workflow runs in stages (start, check, do the work, send out the result, close) and has steps. Steps are hidden by default |
| **Rules** | `policy` | `rule`, `legal`, `access` | Business rule, legal source, who may do what |
| **Goals** | `initiative`, `domain` | | Objective; immediate, longer-term and final results. Mostly supplied by user corrections |
| **Manual topics** | `resource` or `capability` | `manual_topic` | A page or topic is evidence. Hidden by default; link it to what it describes with `documents` |

Outside the model: sources, claims and corrections (the evidence trail).

The Five Step Cycle (Initialization, Validation, Actioning, Delivery, Closure) is the usual court file lifecycle. Use it as the stage of a workflow, not as a new class.

Assign kinds with `scripts/assign_kinds.py --area-dir <area>`. It reads ids only, writes `node-kinds.json`, and never overwrites an id listed under `locked`. Check its counts, correct odd ones by hand and list them under `locked`. Re-run it after each ingest wave. The export adds `kind` to each node and the viewer picks colour, shape and the Perspective from it.

### Older class table

| Type | It is... | Test | Examples |
|---|---|---|---|
| `resource` | A system, application, interface, data store, screen or queue that is built, deployed or run | Is there evidence it is deployed software or infrastructure? | CEIS, JASPER, a work queue |
| `organization` | A court, office, branch, agency, team or program (a collective actor) | Does it have staff, a mandate and a location rather than a codebase? | Judiciary, Registry, a support team |
| `role` | A capacity a party holds in a context | Is it a title or a hat worn for a task, and does it need a context (case, office, dates)? | Judge, Registry Clerk, litigant |
| `capability` | Something the business can do: a function, process or procedure | Is it a verb phrase an organization performs, independent of the application that implements it? | Initiate a file, Seal a file |
| `entity` | An identifiable business or legal object, a kind of thing | Is it a noun that is created, stored, changed and closed, and is it a kind, not one occurrence? | Case, File, Order, Warrant, Document type |
| `domain` | A defined area of business responsibility that groups concepts and capabilities | Does it name a boundary of work and ownership, not one thing in it? | Orders and referrals |
| `policy` | A rule, standard or obligation with an attributable authority | Does it say must, may or shall, and can you name who issued it? | Retention rule, access restriction |
| `initiative` | A time-boxed project or change | Does it have a start, an owner and an end? | A replacement or rollout |

## Subtypes and classes without a claim type

Claim types stay few. Record finer distinctions as a subtype in the concept description (for example "Entity (event): a hearing") until a dedicated type is justified:

- **event**: something that occurs at a time (hearing, filing, issuance, referral). Not the same as the object it concerns.
- **location**: a physical place (courthouse, courtroom), distinct from the organization that occupies it.
- **legal instrument**: legislation, court rules, practice directions. Model the instrument as an `entity` and the obligation it imposes as a `policy`. Individual orders are entities, not policies. Keep the version and effective dates, and keep the historic name of superseded law.
- **party**: a person or organization. People are not modelled as nodes unless the question needs them; model the role.
- **state**: a controlled value or a time-qualified claim, until it needs its own relationships.
- **kind vs instance**: say which one the node is. Model individual cases or records as data, not concepts.

## Classify the referent, not the label

- A **page, chapter or manual topic** is a source. The claim's subject is the system, capability or organization it describes; the page stays as evidence. Do not drop a node only because a page mentions it, since the referent may be a real document type.
- **Mining artefacts** (`…ProcedureResultN`): quarantine uncertain ones in a list for review. Drop only what a person confirms is debris, and never one that names a real contract, interface or document.
- **Secret-like names** (`…Password`, `…Key`, `…Token`): decide whether the node is a credential value (flag to the owner, remove) or a legitimate security concept (keep).
- **Same name, two things** (an application named after its business unit, a registry office versus its database, an order versus its document): split into two nodes joined by a relationship. Never resolve by preference.
- Record for each judgement: `type`, `subtype`, `kind or instance`, `rationale`, `confidence`, with `unresolved` allowed. A cheap model should say unresolved rather than guess.

## Catches from user review (check these every pass)

Each item is a mistake a person caught after an agent pass. Treat it as a standing check. When a new catch is not covered here, add it with its cause before closing the task.

| What was caught | Cause | Standing check |
|---|---|---|
| `ScjSupremeCourt` looked like a court; the source says "SCJ Supreme Court Viewer (SCV)" | Extraction cut the name at the bracket and dropped the last word | Compare each node name with its evidence excerpt. If the excerpt has a longer name, a bracketed acronym or a "+" list, fix the name and keep the acronym as an alias |
| A court-like or office-like name typed as an application, or the reverse | Typed from the label, not the evidence | Read the excerpt before choosing between `resource` and `organization`. "Depends on", "deployed", "screen" point to a system; "staff", "registry", "office" point to an organization |
| `JAS` had no full name | Acronym left unexpanded | Expand every acronym of 2 to 5 letters from a source or the user. If unknown, list it as unresolved. Record module-of-system links with `part_of` |
| Application named by what it is for, not what it is called (`CSBEDivorceApplication` for Online Divorce Assistant) | Name coined by the extractor | Use the official product name from the source or the user. Keep the coined name as an alias |
| `BCeID` shown as "Bce ID" | Camel-case splitting broke a mixed-case acronym | Check labels for mixed-case acronyms; the viewer keeps them whole |
| Technology and business systems mixed in one "resource" group | One class for everything built or run | Give each resource a kind: application, tool or platform, interface |
| Workflows, steps and policies mixed | One `capability` class for procedures, steps and topics | Give each a kind: workflow, step, function; rule, legal source, access rule |
| Whole disconnected groups with no link to a system | Each file extracted alone, nothing says which system a manual covers | Run the graph audit; anchor each manual from what its text mentions, not its file name |
| The same thing under two ids (`entity:CEIS` and `resource:CEIS`) | Hand-written model and mined claims named it separately | Check near-duplicate ids in the audit and merge or link them |
| `CEISSupremeCourt` (246 links) looked like a system; it was the title of the "CEIS Supreme Court Data Entry" training deck | A document title was extracted as an entity | A manual's title is not an entity. When a node name matches a source title, ask what the manual is about (here, entering BC Supreme Court files) and merge into that real thing (`organization:BCSupremeCourt`) |
| Topic names like `…Topic07SlideNumber7` became concepts | Slide titles with no meaning were extracted as capabilities | Treat slide and topic headings as sources, not concepts. Drop or re-source nodes whose names end in `SlideNumberNN` |
| `CSOFilingAssistant` had no link to `CSO`; the audit passed it because its island held a system | The audit counted any system inside an island as "connected", and name overlap (`CSO` in `CSO-FA`) was not checked | A system island is still cut off. Read the audit's "Systems cut off from the main graph" list, and link each one to its parent with `part_of` |
| 34 "applications" named `…ProcedureResultN`, and a few more that were a message, a rule or a process (`SentToJASPERConfirmation`, `EOrderContingency`, `JudicialJusticeJASPERAccess`) | Outcomes and conditions in a procedure were typed `resource` because they were "shown by the system" | Read the audit's "Detached systems" list with its source mentions. A real system has a name staff use and a parent; an outcome, message, rule or process is retyped (entity, policy, capability). Link real satellites to their parent from what the source says |
| `DOR` typed as an application, and the user had to ask whether a desk order is a screen or a process | A code in a data-entry step ("Type of Order = DOR") was typed `resource`; and the question was put to the user before the sources were searched | A short capital code inside a step is usually a value of a field (an order type, result code), so an entity. Run `scripts/lookup_term.py` first ([resolving-unknowns.md](resolving-unknowns.md)) and ask only what the sources do not say |
| `CPAT` was given the alias "CEIS"; five systems had ids like `CFSWEBCFSWEB` | An acronym appearing in a full name ("CPAT-CEIS Public access Terminal") was read as an alias of the app; inventory lines "CODE - Name" were joined into one id | A client of an app is `part_of` it, not an alias. Look the acronym up first ([resolving-unknowns.md](resolving-unknowns.md)). Rename joined ids with `ingest_claims.py rename` and keep the code as an alias; `apply_corrections.py --rename-from` alone leaves the old claims |
| Systems from other ministries (`CFSWEB`, `PCNS`, `PDB`, `CSNRGTS` services: Natural Resources, Forests, Transportation) in a courts graph | The inventory's "Mentioned by other inventory records" lists every record that contains the text "CEIS", whatever its ministry; the ingest had no scope test | Check the ministry in the inventory record. Run `scripts/filter_inventory_scope.py` with the allowed ministries after each inventory ingest; keep a foreign system only when an AG or PSSG record lists it |
| 186 workflows with no system (155 from the CEIS manual) | The extraction linked each procedure to its own steps but never to the application the manual describes | Write `source-anchors.json` (manual folder to owning system) and run `audit_graph.py --apply-anchors`. Before anchoring, check each island's text for a more specific system. The extraction prompt should name the owning system for every procedure |
| `WebCATS` described only by its name; `CourtResultsInbox` a CEIS screen with no parent | Thin sources gave a name and one link | The audit's "Thin systems" section lists these; look each up (`lookup_term.py`) and record with `apply_corrections.py` |
| "Do Not Use Google Chrome as Browser in Courtroom" typed as a capability and shown as the id `CCDOperationsTopic63DoNotUseGoogleChrome…` | The manual's topic heading was turned into a capability id with the manual name and topic number glued on; a "do not" instruction is a policy, not a step | Run `suggest_titles.py`: titles come from the topic name in the description, and rule-like topics are retyped capability to policy with `retype_nodes.py`. The same rule appears under three ids (two topics and `DoNotUseGoogleChromeForCCD`); merge near-duplicates after retyping |
| `CEIS` shown both as a system and as a "court record" (same for JASPER, POR) | The hand-written schema has an entity named after each system, used as a relationship endpoint, next to the real system node | The exporter folds `entity:X` into `resource:X` when both exist, moving its links and definition; keep the entity in `ontology.yaml`, it is used by relationships |
| 52 new people and organizations arrived with one link each (Sheriff, interpreter, agent, witness, filings) | A background document gave structure (who belongs to which court) but no link to what they do in the work | `ingest_claims.py merge` now prints `next_steps`; look each one-link role up in the manuals (`lookup_term.py`) and link it to the procedures, systems and documents it appears in |

Where each fix goes is in [user-refinements.md](user-refinements.md). Before asking the user what a term means, look it up with [resolving-unknowns.md](resolving-unknowns.md).

## Procedure

1. **Profile.** Count nodes by type and list the highest-degree nodes per type. Read label and description; do not trust the stored type.
2. **Propose.** For each node that fails its type's test, write the type that passes. Collect ambiguities for a human.
3. **Write the domain model** from [domain-model-template.md](../assets/domain-model-template.md) into the area. Never record the review outcome yourself.
4. **Run the decomposition review** below and add its findings to the model.
5. **Apply** the approved map with `retype_nodes.py` (see below).
6. **Regenerate and check:** validate with `--strict-provenance`; export; compare node counts by type before and after; check neighbours of every changed node, aliases and dangling references; open the Perspective filters and confirm each type is under the filter you expect.
7. **Record what changed** in the area notes so the next ingest wave starts from the same model.

## Domain decomposition review

Domains are derived two ways and then reconciled: top-down from a reference model of the sector, and bottom-up from clusters in the graph. Run the review with a second model or a person when the area is new or after a large wave. Send the prompt in [domain-review-prompt.md](../assets/domain-review-prompt.md) with this file and the draft domain model; it asks for prioritised findings, a revised class table and domain candidates. Findings are advice for the expert, not decisions.

Lenses to apply to any ontology:

1. **Application lens.** Is the class model minimal and usable by a cheap model? What is missing (interfaces, data stores, document types, events, states, locations, screens and queues, external parties, legislation)? Is resource vs organization vs capability ambiguity handled, including a unit named after its system?
2. **Sector lens.** Name the established reference models for the sector and what to borrow, without claiming compliance. Examples: Party/Role/Capacity separation (FIBO-style), legal reference models for rules and norms (LegalRuleML, LKIF), identifiers for legislation and case law (ELI, ECLI), and justice-sector exchange standards (NIEM Justice, OASIS LegalXML court filing). For other sectors, find the equivalent (for health, HL7 FHIR resources; for finance, FIBO; for geospatial, ISO 19100).
3. **Jurisdiction lens.** What does the legal and organizational structure of this jurisdiction require you to keep apart (levels of government or court, executive versus independent bodies, staff versus officeholders, statutes versus rules versus policy, historic versus current law)? Which instruments govern access, publication, privacy and retention?
4. **Method lens.** Does the plan risk silent identity merges, lost provenance, unreviewed approvals or over-aggressive exclusion? Is every change reversible and recorded?
5. **Text lens.** Anything wrong, over-claimed or contradictory in the reference or model.

Output format of the review: (a) up to 12 findings, riskiest first, each with a concrete fix; (b) a revised class table for this sector; (c) five to ten domain candidates with one-line definitions and what each excludes. Merge the accepted findings into the area's domain model, and into this reference if they apply to any ontology.

Deriving domains: start from the sector's business distinctions, test each against bottom-up clusters of capabilities and entities, then record for each domain its boundary, overlaps, owner and exclusions. Treat process or procedure as a capability subtype first, with steps and events linked separately.

## Applying changes safely

Build a `{old_id: new_id}` map from approved rows and run:

```bash
python3 scripts/retype_nodes.py --area-dir <area> --map retype-map.json --dry-run
python3 scripts/retype_nodes.py --area-dir <area> --map retype-map.json
```

- **Separate retype from merge.** A move whose target already exists is an identity merge and is refused unless approved per id with `--allow-merge OLD_ID`.
- **Provenance:** changed claims keep their ids and gain `retyped_from` with the original subject and object; every run appends to `retype-ledger.json` in the area. Source spans are untouched.
- **Review:** the tool never sets or copies a review outcome. A claim whose subject changed needs a human re-check; do not treat an earlier approval of the old node as approval of the new one.
- **Back up** the area first even when under Git, and run the dry run to see merges and self-edges that would be dropped.
- Fill missing summaries afterwards with `scripts/suggest_descriptions.py --area-dir <area>`. It writes short, link-based summaries for nodes with no description or only a templated one, and leaves real descriptions alone.

## Keeping it from drifting

New extractions must use these classes. Point extraction subagents at [subagent-extraction-prompt.md](subagent-extraction-prompt.md). After each wave, repeat step 1 on only the new nodes and on the neighbours of any changed node.
