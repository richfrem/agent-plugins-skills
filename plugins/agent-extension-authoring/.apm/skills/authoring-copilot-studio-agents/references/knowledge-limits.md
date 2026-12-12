# Knowledge limits and quotas

Checked on Microsoft Learn on 2026-12-07 (refresh after 2026-03-07). Main page: requirements-quotas (10/27/2026), plus the per-source pages listed in [knowledge-sources.md](knowledge-sources.md). Where pages disagree it is flagged.

| Source | Limit | Notes |
|---|---|---|
| All knowledge per agent | 500 sources across types | |
| Searched per query (generative) | Over 25 sources, the orchestrator filters by name and description | Uploaded files do not count toward the 25. Write good descriptions |
| Public websites | 25 (generative), 4 (classic) | Max 2 path levels; sign-in sites and search-engine URLs do not work; Bing must have indexed the site; Bing request incl. query max 2,048 characters |
| SharePoint URLs (live) | 25 (generative), 4 per node (classic) | Modern pages; DOC/DOCX, PPT/PPTX, PDF; Excel not used for answers; links inside content not followed; no folder listing, file counting or metadata filtering |
| SharePoint file size (live) | 7 MB without a Microsoft 365 Copilot licence in the tenant; 200 MB with a licence and tenant graph grounding | One Learn page says 512 MB for some formats: pages disagree, plan on 7 MB / 200 MB. Split big files |
| SharePoint lists | 10 per agent recommended (max 15), 35,000 rows per list, 120,000 total | Only first 2,048 rows returned; attachments and views not indexed; lists with more than 12 lookup columns in the default view unsupported |
| Uploaded files | 500 files, 512 MB each | No image, video, audio or executables; encrypted or sensitivity-labelled files not supported; PDF images need alt text |
| Synced SharePoint/OneDrive uploads | 1,000 files, 50 folders, 10 levels per source; 512 MB per file | First 1,000 indexed, rest skipped silently; Confidential/Highly Confidential labels and password-protected files show Ready but return nothing; no document libraries; page-level citations for PDFs only |
| Sync timing | Every 4-6 hours, not manually triggerable | Live SharePoint is real time |
| Dataverse | 2 sources, 15 tables per source (classic); unlimited sources under generative | Needs Read permission; synonym names max 100 characters, descriptions 1,000; glossary updates take up to 15 minutes |
| Azure AI Search | One vector index per connection | Citations from metadata_storage_path or a full-URL field |
| Knowledge base connectors | No count or size limit stated | Published articles only |
| Teams citations | 20 per response, titles about 80 characters | |
| Classic data (classic orchestration) | 2 Bing Custom Search IDs, 5 Azure OpenAI connections, 3 custom data sources | |

Other: citations from knowledge cannot be passed as inputs to tools; hyperlinks in source content show as plain text in answers.
UNVERIFIED: whether an agent can use only 5 different source types at once (one page says so; the meaning is unclear).
