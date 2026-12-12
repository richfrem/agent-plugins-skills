# Experiences (classic vs new), billing and cost [check]

Split out of platform.md (was §8) so cost questions load only this file.

Checked 2026-12-03 against the Microsoft Learn pages listed at the end of this section. Billing changes
often: refresh this section if it is older than 90 days, and never quote a rate that isn't here or on Learn.

## Harnesses: the "classic" and "new" Copilot Studio experiences
Every Copilot Studio agent runs on a **harness**, and the harness decides billing, features and channels.

| | Standard harness (**classic experience**) | Microsoft Copilot harness (**new experience**, formerly "GitHub Copilot harness") |
|---|---|---|
| How you reach it | Copilot Studio home → *Open classic experience* (per session; no tenant default) | Default for new agents in the current experience |
| Authoring | Topics, triggers, nodes; YAML via `pac copilot init --authoring-mode classic` / clone / push | Skills (folder with SKILL.md), workflows, components on the Build tab; CLI mode `cli-copilot` (link to this harness inferred, not stated by Learn) |
| Orchestration | Classic or generative (generative is the default) | Reasoning loop |
| Multi-agent | Child agents and connected agents | Connected agents only, and only to other new-harness agents |
| Channels | Full established set (Teams incl. group chats, SharePoint, web, …) | Smaller set: Teams personal chat only; no SharePoint channel |
| Billing | Pre-existing Copilot Studio model: per-feature Copilot Credit rates (table below) | Usage-based: credits for model tokens, tools/knowledge/MCP and the harness; **no published per-feature rate table** |
| M365 Copilot licensed users | Answers and tenant grounding **not charged** in Microsoft 365 channels (see below) | **Not covered** by the licence |
| Building and testing | Billing starts after publish; test-chat use of the agent isn't billed | **Billed from the moment you start building**: preview, evaluations and upgrades consume credits |
| Status | Fully supported; no forced switch | Generally available (Sept 2026); upgrade-from-classic tool in preview |

Microsoft's guidance is to move an agent to the new harness only when a demonstrated improvement justifies
the extra credit consumption, testing and governance. A Customer Conversation harness (preview, voice/chat
for customers) and a "Copilot chat" harness value in the admin center also exist; no designer-relevant
billing detail was found for the latter.

**This factory (v1) builds standard-harness (classic) agents only.** `apply_to_workspace.py` refuses a
`cliagent-` workspace; `build_agent.py` refuses `agent.harness` values other than `standard`.

## Copilot Credits
* Credits replaced "messages" on 1 Sept 2025 (same pack size and pay-as-you-go rate).
* Ways to pay: prepaid tenant packs (25,000 credits, US$200/pack/month list price; unused credits don't
  carry over), pay-as-you-go (US$0.01/credit list price, billed monthly via an Azure subscription linked to an
  environment by a billing policy), and prepurchase plans. BC Government agreement pricing may differ:
  ask the licensing admin.
* One turn can bill several features (e.g. tenant graph grounding 10 + generative answer 2 = 12 credits).

## Standard-harness rates (Learn "Billing rates and management", updated 2026-11-24)

| Feature | Credits | User with a Microsoft 365 Copilot licence (in M365 channels, authenticated) |
|---|---|---|
| Classic answer | 1 | No charge |
| Generative answer | 2 | No charge |
| Agent action (tool call, topic transition under generative orchestration, trigger, deep reasoning) | 5 | No charge (computer use excluded) |
| Tenant graph grounding (semantic search) | 10 | No charge |
| Agent flow actions | 13 per 100 actions | No charge only when started by "When an agent calls the flow" with a licensed user in the conversation |
| AI tools / prompts: basic · standard · premium (reasoning) | see Learn (token-based tiers; premium 10 per 1,000 tokens) | No charge |
| Content processing | 8 per page | No charge |

Check the Learn page for the exact AI-tool tier layout before quoting it. Reasoning models add token
charges on top of feature rates.

## Who pays: the experiences that matter for design
| Scenario | Billing |
|---|---|
| Staff **with** a Microsoft 365 Copilot licence, agent in Teams / Microsoft 365 Copilot / SharePoint, signed in | Standard harness: answers, generative answers and tenant grounding not charged (fair-use limits apply) |
| Staff **without** that licence (Microsoft 365 Copilot Chat only) | Billed at the rates above (shown separately as "Microsoft 365 Copilot Chat" in the admin center) |
| Any channel outside Microsoft 365 (public website, custom web), or anonymous users | Billed |
| Autonomous / event-triggered runs, and agent flows started by other triggers | **Always billed**, even for licensed users |
| Agent Builder (declarative) agents in Microsoft 365 Copilot | Generative answers not charged unless they use tenant graph grounding (different product from Copilot Studio agents) |
| New-harness agents | Billed for everyone, including during build and test |
| **Copilot Cowork** | Usage-based; admins must enable usage billing and a spending policy. Cowork and Copilot Studio **share the tenant's prepaid credit pool**: capacity used by agents reduces what's left for Cowork and Work IQ. No per-activity Cowork rates published |

## Design choices that change cost
1. Harness: classic keeps licensed staff free; new bills every user, and bills during build.
2. Audience licence mix: how many users have Microsoft 365 Copilot vs Copilot Chat only.
3. Channel and sign-in: Teams/M365 Copilot with Entra ID sign-in vs web/anonymous (always billed).
4. Autonomous triggers and non-agent flow triggers: always billed. Avoid unless needed.
5. Tenant graph grounding: +10 per answer for unlicensed users; optional per agent.
6. Generative orchestration: every tool call and topic hop is an agent action (5). Keep flows tight.
7. Model: prefer a standard model over a reasoning model; keep instructions and knowledge focused.
8. Sandbox controls: ask the admin for an environment credit allocation, an overage behaviour that stops
   (not "draw from tenant pool") and a per-agent monthly limit. At 125% of prepaid capacity agents are
   blocked tenant-wide unless on pay-as-you-go.
9. Consumption is visible in Power Platform admin center → Licensing → Copilot Studio (per environment,
   agent, user, channel) and on each agent's Monitor page.

## Sources (billing and harnesses)
| Page | URL | Updated |
|---|---|---|
| Billing rates and management | https://learn.microsoft.com/en-us/microsoft-copilot-studio/requirements-messages-management | 2026-11-24 |
| Standard harness licensing | https://learn.microsoft.com/en-us/microsoft-copilot-studio/billing-licensing | 2026-11-16 |
| Billing FAQ | https://learn.microsoft.com/en-us/microsoft-copilot-studio/faq-billing-licensing | 2026-10-20 |
| Usage-based billing overview (new harness) | https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/billing-credit-overview | 2026-11-12 |
| Manage costs (new harness) | https://learn.microsoft.com/en-us/power-platform/admin/manage-usage-microsoft-copilot-harness | 2026-11-12 |
| Manage Copilot Credits and capacity | https://learn.microsoft.com/en-us/power-platform/admin/manage-copilot-studio-copilot-credits-capacity | 2026-10-15 |
| Harnesses overview | https://learn.microsoft.com/en-us/microsoft-copilot-studio/harnesses-overview | 2026-11-13 |
| Compare harnesses | https://learn.microsoft.com/en-us/microsoft-copilot-studio/guidance/choose-harness | 2026-11-24 |
| Microsoft Copilot harness FAQ | https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/faqs-copilot-harness | 2026-11-12 |
| Access standard harness (classic) | https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/switch-experiences | 2026-11-12 |
| New-harness channels | https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/publication-channels-overview | 2026-12-02 |
| Manage Copilot Cowork | https://learn.microsoft.com/en-us/copilot/cowork/cowork-admin-governance | 2026-12-01 |
| Copilot pay-as-you-go overview | https://learn.microsoft.com/en-us/copilot/plan/pay-as-you-go-overview | 2026-11-03 |

Open questions to confirm in the BC Gov tenant: the admin center may still label the new harness
"GitHub Copilot"; whether developer/trial environments moved to usage-based billing (1 Sept 2026) affects
a standard-harness sandbox; whether standard-harness evaluation runs are billed; reasoning-model
availability on the standard harness (Learn pages disagree).
