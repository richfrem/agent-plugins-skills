# Knowledge sources: types, how to add, web search

Facts checked on Microsoft Learn on 2026-12-07 (refresh after 2026-03-07). Standard harness, generative orchestration.
Source pages are under https://learn.microsoft.com/en-us/microsoft-copilot-studio/ ; the page name and its Last-updated date are given per group.
Limits are on their own page: [knowledge-limits.md](knowledge-limits.md).

## Where to add knowledge
- Agent > **Overview** or **Knowledge** > **Add knowledge**. In a topic: generative answers node > Properties.
- Admins can block source types; a blocked type cannot be picked. (knowledge-add-existing-copilot, 12/03/2026)

## Source types
| Source | How to add | Who can see it |
|---|---|---|
| Public website | Add knowledge > Public websites > URL > name and description | Anyone; site must be Bing-indexed and need no sign-in |
| SharePoint (live search, full option) | Add knowledge > Featured > SharePoint > site/library/folder URLs (Shift+Enter between URLs) | Signed-in user's own access (needs at least Read); live |
| SharePoint or OneDrive files (synced into Dataverse) | Add knowledge > Upload files > SharePoint or OneDrive > Browse | User sign-in; needs Dataverse search; refreshed every 4-6 hours |
| SharePoint lists | Add knowledge > SharePoint under Upload file > Browse items or paste list URL | User credentials |
| Uploaded files | Add knowledge > drag and drop or browse | Everyone with access to the agent sees the content; needs Dataverse search |
| Dataverse tables | Add knowledge > Dataverse > pick tables; add synonyms and glossary | Agent authentication must be "Authenticate with Microsoft" |
| Copilot connectors (Graph connectors) | Add knowledge > pick connector (Advanced if not listed; admin sets up) | User's Entra ID |
| Azure AI Search | Add knowledge > Featured > Azure AI Search > connection > vector index | Not trimmed per user; one vector index per connection |
| Real-time connectors (preview) | Add knowledge > connector > sign in > tables | User tokens; metadata indexed, live queries |
| Knowledge bases (Confluence cloud, Salesforce, ServiceNow, Zendesk) | Add knowledge > source > connection > choose knowledge base | End users sign in with their own credentials |
| Custom search API | Topic with the OnKnowledgeRequested trigger (YAML code view only) | Whatever your API enforces |

Not available as agent-level sources: Bing Custom Search, Azure OpenAI on your data, "Custom data" (use Classic data in a generative answers node; classic orchestration only). A Fabric knowledge source was not found in Learn: UNVERIFIED.
Pages: knowledge-copilot-studio, knowledge-add-public-website, knowledge-add-sharepoint, knowledge-add-file-upload, knowledge-add-unstructured-data, knowledge-add-dataverse, knowledge-copilot-connectors, knowledge-azure-ai-search, knowledge-real-time-connectors (dates 08/03/2026 to 12/03/2026), guidance/custom-knowledge-sources.

## Uploaded files and pac (VERIFIED for classic, file-only route, 2026-12-07)
Checked 2026-12-07. What Microsoft documents:
- Uploaded files are stored in Dataverse and need Dataverse search; `.md` is a supported type; 512 MB per file; 500 files per agent (knowledge-add-file-upload, 09/29/2026).
- `pac copilot push` uploads changed files "including knowledge files"; `pull` downloads them (pac copilot reference, 10/25/2026).
- The VS Code extension doc shows `knowledge/files/` in a cloned agent and says new files placed there are uploaded when the changes are applied (visual-studio-code-extension-edit-agent-components, 01/13/2026). Remote uploaded files are not downloaded automatically.
- Microsoft's copilot-studio-plugin repo (reference/knowledge-schema.md) documents the newer `capabilities/knowledge/files/` layout: the file plus a sidecar `.mcs.yml` with only `mcs.metadata` (`componentName` = file name, `description`); sidecar stem `<slug>_<12-char id>`; pac qualifies it as `<schemaName>.file.<slug>_<id>`.
- Solution export/import may not carry knowledge sources (authoring-solutions-import-export). A community answer says no pac command or solution task migrates uploaded-file content on import (not Microsoft documentation).
**VERIFIED on a classic agent (sandbox, pac 2.16.1, 2026-12-07):** copying the `.md` files into the workspace folder `knowledge/files/` (no sidecar, no extra YAML), then `pac copilot pull` (0 changes) and `pac copilot push`, gave "Push complete. 3 change(s) pushed." The agent's Knowledge tab then listed all three files as type Files, status **Ready**. So uploaded-file knowledge CAN be deployed with pac to a classic agent; the factory's old "files cannot be automated" note was wrong.
Still UNVERIFIED: (1) the file-only route gives each source its default name (the file name) and no description; descriptions drive source selection, so find out how to set them (clone or pull after the upload and inspect `knowledge/` for any sidecar; do NOT copy the newer-layout sidecar example until a classic one is seen); (2) whether a rebuilt push replaces or duplicates a file already uploaded; (3) answer quality: run the tests after the Ready status.
Procedure: `pac copilot pull`, copy the files into `<workdir>\knowledge\files`, `pac copilot push`, then confirm each file shows Ready on the Knowledge tab before testing. A push result of "N change(s) pushed" is not proof of indexing: check the Ready status.
Live SharePoint knowledge reads DOC/DOCX, PPT/PPTX and PDF (not `.md`); it travels with a solution because only the URL is stored.

## General knowledge and web search (three separate controls)
| Control | Where | What it does |
|---|---|---|
| Use information from the web (also shown as **Web Search** on Overview > Knowledge) | Settings > Generative AI | Searches the whole public web through Bing when a question may benefit; runs beside any public sites you listed |
| Allow ungrounded responses | Settings > Generative AI > Knowledge | On: may answer from model knowledge alone. Off: a turn that used no knowledge or tool is blocked and the Fallback topic fires. Off does not guarantee zero general knowledge |
| Public website as a source | Add knowledge > Public websites | Bing, but only for the sites you list (max 25, two levels deep) |

Web search privacy (data-privacy-security-web-search, 02/01/2026): Bing gets a short query, not the whole prompt, and it is not tied to the tenant. Product Terms apply for Entra-signed-in users; the Data Protection Addendum does NOT cover data sent to Bing, and it leaves the enterprise boundary. Admins can turn Bing search off in the Power Platform admin center. No Web Search credit rate was found: UNVERIFIED (knowledge requests bill at generative answer rates).
To rely only on a filtered SharePoint source, turn off web search and ungrounded responses. (knowledge-source-settings, 2026-12-04)

## Retrieval quality
- The source **description** drives selection most, then the name. One or two sentences, plain words, keywords, and what it does NOT cover. Overlapping descriptions make routing unpredictable. (advanced-generative-actions, 11/09/2026)
- Tenant graph grounding with semantic search (Settings > Generative AI): on by default for Microsoft 365 Copilot-licensed users; extra cost to enable for unlicensed users; needs generative orchestration and "Authenticate with Microsoft". (knowledge-source-settings)
- Tell the agent to cite sources. With ungrounded responses off, an answer with no in-text citation is withheld. Custom answer messages lose automatic citations.
- Dataverse: add synonyms and glossary terms, especially for coded columns.
- A generative answers node with "Search only selected sources" limits that node to those sources.
- Content prep: clear headings, one topic per page, current content only, least-privilege sharing. A SharePoint rename can break the source link.

## Instructions that mention knowledge
- Instructions are on the agent Overview page. Only name sources that are configured. Type `/` to insert a tool, topic or variable reference. (guidance/generative-mode-guidance, 11/04/2026)
- Instructions cannot change retrieval logic or the default fallback message (edit the Fallback topic).
- Keep them short; if answers vanish, remove instructions and re-add one at a time.
